import os
from abc import ABC, abstractmethod
from pathlib import Path

# Hub kernels (e.g. kernels-community/fla for Qwen3.5's linear attention) are Triton
# builds that fail on older GPUs/drivers ("device kernel image is invalid" on Turing
# with CUDA 11.8): use the PyTorch implementations instead. Set USE_HUB_KERNELS=YES
# to re-enable them on newer hardware. Must be set before transformers is imported.
os.environ.setdefault("USE_HUB_KERNELS", "NO")

from transformers import AutoProcessor, AutoModelForMultimodalLM, M2M100ForConditionalGeneration, M2M100Tokenizer, BitsAndBytesConfig
from PIL import Image
import torch

LANG2CODE = {
    "English": "en",
    "Spanish": "es",
    "French": "fr",
    "German": "de",
    "Italian": "it",
    "Portuguese": "pt",
    "Catalan": "ca",
    "Valencian": "ca",
    "Chinese": "zh",
    "Japanese": "ja",
}

def quantization_config(quantization, skip_modules=None):
    """
    bitsandbytes config for "4bit" (NF4), "8bit" (LLM.int8) or None/"none" (no quantization).

    :param skip_modules: Modules left in full precision (e.g. the vision tower).
    """
    if not quantization or quantization == "none":
        return None
    if quantization == "4bit":
        return BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_use_double_quant=True,
            bnb_4bit_compute_dtype=torch.bfloat16,
            llm_int8_skip_modules=skip_modules,
        )
    if quantization == "8bit":
        return BitsAndBytesConfig(load_in_8bit=True, llm_int8_skip_modules=skip_modules)
    raise ValueError(f"Unknown quantization '{quantization}', expected '4bit', '8bit' or 'none'.")


def load_model(cls, model_name, device, quantization=None, skip_modules=None, token=None):
    """
    Load a model on a single device, quantized if asked for.
    Quantized models are placed while loading (they cannot be moved with .to()).
    """
    device = torch.device(device or ("cuda" if torch.cuda.is_available() else "cpu"))
    q_config = quantization_config(quantization, skip_modules)
    if q_config is not None and device.type != "cuda":
        raise ValueError("bitsandbytes quantization needs a CUDA device.")
    model = cls.from_pretrained(
        model_name,
        dtype=torch.bfloat16,
        quantization_config=q_config,
        device_map={"": device} if q_config is not None else None,
        token=token,
    )
    if q_config is None:
        model.to(device)
    model.eval()
    return model, device


class Prompter(ABC):
    def __init__(self):
        super().__init__()

    @abstractmethod
    def format(self, text, **kwargs):
        pass

    @abstractmethod
    def clean(self, src, hyp):
        pass

class SimplePrompter(Prompter):
    def __init__(self, prompt):
        super().__init__()
        self.prompt = prompt

    def format(self, text, src_lang, tgt_lang, **kwargs):
        return self.prompt.format(
            source_lang=src_lang,
            target_lang=tgt_lang,
            text=text
        )

    def clean(self, src, hyp):
        return hyp[len(src):]

    def clean_toks(self, src_tok, hyp_tok):
        '''
        Faster variant of clean in which both the source and hypotheses are tokenized.
        Can be used for batches
        '''
        return hyp_tok[:, src_tok.shape[1]:]
        
    def prompt_len(self, text, src_lang, tgt_lang):
        return len(self.format(text, src_lang, tgt_lang))

class QwenPrompter(SimplePrompter):
    def format(self, src_lang, tgt_lang, **kwargs):
        return self.prompt.format(
                    source_lang=src_lang,
                    target_lang=tgt_lang
                )
    
class QwenVL:
    def __init__(self, model_name, prompt, device="cuda:0", max_length=512, max_pixels=1024 * 1024, token=None, quantization="4bit", **kargs):
        # The vision tower is small and sensitive to quantization: keep it in bf16.
        self.model, self.device = load_model(
            AutoModelForMultimodalLM, model_name, device, quantization,
            skip_modules=["visual", "lm_head"], token=token,
        )
        self.processor = AutoProcessor.from_pretrained(
            model_name,
            token=token,
            max_pixels=max_pixels,
        )
        # batched generation with decoder-only models needs left padding
        self.processor.tokenizer.padding_side = 'left'
        self.prompter = QwenPrompter(prompt)
        self.max_length = max_length

    def tokenize(self, batch, mid_sentence=False, **kwargs):
        """
        Token ids of each text of the batch, without special tokens unless asked for.

        :param mid_sentence: The texts follow other words. The byte-level BPE only marks the
            word start (Ġ) if the text begins with a space.
        """
        kwargs.setdefault('add_special_tokens', False)
        if mid_sentence:
            batch = [' ' + text.lstrip() if text else text for text in batch]
        return [self.processor.tokenizer.encode(text, **kwargs) for text in batch]

    def load_images(self, batch):
        return [Image.open(route).convert("RGB") for route in batch]

    def get_tokenizer(self):
        return self.processor.tokenizer

    def encode_chat_template(self, prompt, img):
        user_msg = [
            {
                "role": "system",
                "content": [
                    {"type": "text", "text": prompt}
                ]
            },
            {
                "role": "user",
                "content": [
                    {"type": "image", "image": img}
                ],
            }
        ]
        p_text = self.processor.apply_chat_template(
            user_msg,
            add_generation_prompt=True,
            tokenize=False,
            return_dict=True,
            enable_thinking=False
        )
        return p_text

    def generate(self, batch, src_lang, tgt_lang,**kwargs):
        prompt = self.prompter.format(src_lang, tgt_lang)
        chat_sources = [self.encode_chat_template(prompt, x) for x in batch]
        tok_inputs = self.processor(
            text=chat_sources, 
            images=batch,
            return_tensors="pt", 
            padding="longest"
        ).to(self.device)
        generated = self.model.generate(
            input_ids=tok_inputs["input_ids"],
            attention_mask=tok_inputs["attention_mask"],
            mm_token_type_ids=tok_inputs.get("mm_token_type_ids"),
            image_grid_thw= tok_inputs.get("image_grid_thw"),
            pixel_values=tok_inputs.get("pixel_values"),
            max_new_tokens=self.max_length,
            do_sample=False,
        )
        new_tokens = self.prompter.clean_toks(tok_inputs["input_ids"], generated)
        gen_txt = self.processor.tokenizer.batch_decode(new_tokens, skip_special_tokens=True)
        return gen_txt

class M2M100Model:
    def __init__(self, model_name, device="cuda:1", max_length=512, token=None, quantization=None, **kargs):
        self.model, self.device = load_model(
            M2M100ForConditionalGeneration, model_name, device, quantization,
            skip_modules=["lm_head"], token=token,
        )
        self.tokenizer = M2M100Tokenizer.from_pretrained(model_name, token=token)
        self.max_length = max_length

    def generate(self, batch, src_lang, tgt_lang, **kwargs):
        self.tokenizer.src_lang = src_lang
        encoded = self.tokenizer(batch, return_tensors="pt", padding=True).to(self.device)
        generated_tokens = self.model.generate(
            **encoded,
            forced_bos_token_id=self.tokenizer.get_lang_id(tgt_lang),
            max_new_tokens=self.max_length,
        )
        gen_txt = self.tokenizer.batch_decode(generated_tokens, skip_special_tokens=True)
        return gen_txt

class CoreModel:
    def __init__(self, img_model_name, text_model_name, prompt, pivot_lang="English",
                 img_device="cuda:0", text_device="cuda:1", img_quantization="4bit", text_quantization=None,
                 max_length=512, max_pixels=1024 * 1024, token=None):
        self.img_model = QwenVL(img_model_name, prompt, device=img_device, max_length=max_length,
                                max_pixels=max_pixels, token=token, quantization=img_quantization)
        self.text_model = M2M100Model(text_model_name, device=text_device, max_length=max_length,
                                      token=token, quantization=text_quantization)
        self.pivot_lang = pivot_lang

    def generate(self, batch, src_lang, tgt_lang, **kwargs):
        # First, use the image model to generate text
        img_generated = self.img_model.generate(batch, src_lang, self.pivot_lang, **kwargs)

        # Then, use the text model to translate the generated text
        translated = self.text_model.generate(img_generated, LANG2CODE.get(self.pivot_lang), LANG2CODE.get(tgt_lang))
        return translated
