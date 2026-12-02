from abc import ABC, abstractmethod
from pathlib import Path
from transformers import AutoProcessor, AutoModelForMultimodalLM, M2M100ForConditionalGeneration, M2M100Tokenizer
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
    def __init__(self, model_name, prompt, device=None, max_length=512, token=None, **kargs):
        self.model = AutoModelForMultimodalLM.from_pretrained(
            model_name,
            dtype=torch.bfloat16,
            token=token,
        )
        self.processor = AutoProcessor.from_pretrained(
            model_name,
            token=token
        )
        # batched generation with decoder-only models needs left padding
        self.processor.tokenizer.padding_side = 'left'
        self.device = torch.device(device or ("cuda" if torch.cuda.is_available() else "cpu"))
        self.model.to(self.device)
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
    def __init__(self, model_name, device=None, max_length=512, token=None, **kargs):
        self.model = M2M100ForConditionalGeneration.from_pretrained(model_name, token=token)
        self.tokenizer = M2M100Tokenizer.from_pretrained(model_name, token=token)

        self.device = torch.device(device or ("cuda" if torch.cuda.is_available() else "cpu"))
        self.model.to(self.device)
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
    def __init__(self, img_model_name, text_model_name, prompt, pivot_lang="English", device=None, max_length=512, token=None):
        self.img_model = QwenVL(img_model_name, prompt, device=device, max_length=max_length, token=token)
        self.text_model = M2M100Model(text_model_name, device=device, max_length=max_length, token=token)
        self.pivot_lang = pivot_lang

    def generate(self, batch, src_lang, tgt_lang, **kwargs):
        # First, use the image model to generate text
        img_generated = self.img_model.generate(batch, src_lang, self.pivot_lang, **kwargs)

        # Then, use the text model to translate the generated text
        translated = self.text_model.generate(img_generated, LANG2CODE.get(self.pivot_lang), LANG2CODE.get(tgt_lang))
        return translated