import io
import os
import threading
from contextlib import asynccontextmanager
from pathlib import Path

import fastapi
from fastapi import File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv
from PIL import Image, UnidentifiedImageError

import core
import torch

load_dotenv()


def env(name: str, default: str | None = None) -> str | None:
    """Environment variable, treating empty values as unset (docker compose
    passes unset variables through as empty strings)."""
    return os.environ.get(name) or default


APP_DIR = Path(__file__).resolve().parent


def resolve_model(name: str) -> str:
    """Model to load: a local directory or a Hugging Face Hub id.

    Relative paths are tried against the working directory and then against
    this file's directory, so "checkpoints/..." works however the app is
    started (and in Docker, where back/checkpoints is mounted at
    /app/checkpoints). Anything that looks like a path but does not exist
    fails here with a clear message instead of a confusing Hub error.
    """
    for candidate in (Path(name).expanduser(), APP_DIR / name):
        if candidate.is_dir():
            return str(candidate.resolve())
    looks_local = name.startswith(("/", ".", "~")) or name.count("/") > 1
    if looks_local:
        raise FileNotFoundError(
            f"Model directory '{name}' not found. Local models must be under "
            f"{APP_DIR / 'checkpoints'} and referenced as 'checkpoints/<dir>'; "
            "with Docker, that folder (or MODELS_DIR) is mounted at /app/checkpoints."
        )
    return name  # Hugging Face Hub id, e.g. "facebook/m2m100_1.2B"


PORT = int(env("PORT", 8000))
TOKEN = env("HF_TOKEN")
IMG_MODEL_NAME = resolve_model(env("IMG_MODEL_NAME", "Qwen/Qwen3.5-4B"))
TEXT_MODEL_NAME = resolve_model(env("TEXT_MODEL_NAME", "facebook/m2m100_1.2B"))
PIVOT_LANGUAGE = env("PIVOT_LANGUAGE", "English")
DEVICE = env("DEVICE") or ("cuda" if torch.cuda.is_available() else "cpu")
# Each model can go on its own GPU (e.g. two 8GB cards); both default to DEVICE.
IMG_DEVICE = env("IMG_DEVICE", "cuda:0" if torch.cuda.device_count() > 1 else DEVICE)
TEXT_DEVICE = env("TEXT_DEVICE", "cuda:1" if torch.cuda.device_count() > 1 else DEVICE)
# bitsandbytes quantization: "4bit", "8bit" or "none".
IMG_QUANTIZATION = env("IMG_QUANTIZATION", "4bit")
TEXT_QUANTIZATION = env("TEXT_QUANTIZATION", "none")
MAX_PIXELS = int(env("MAX_PIXELS", 1024 * 1024))  # PIL.Image.MAX_IMAGE_PIXELS
MAX_LENGTH = int(env("MAX_LENGTH", 512))
PROMPT = env("PROMPT")
if not PROMPT:
    raise ValueError("Environment variable 'PROMPT' is not set, please specify a prompt for the model.")
with open(PROMPT, "r", encoding="utf-8") as f:
    PROMPT = f.read().strip()

# Allowed languages, as names passed verbatim to the prompt.
LANGUAGES = [
    lang.strip()
    for lang in env(
        "LANGUAGES",
        "English,Spanish,French,German,Italian,Portuguese,Catalan,Chinese,Japanese",
    ).split(",")
    if lang.strip()
]
DEFAULT_SRC_LANG = env("DEFAULT_SRC_LANG", "Chinese")
DEFAULT_TGT_LANG = env("DEFAULT_TGT_LANG", "English")

# Origins (scheme://host:port) allowed to call the API from a browser, comma-separated.
# "*" allows any origin; restrict it to the frontend's URL in deployment.
CORS_ORIGINS = [o.strip() for o in env("CORS_ORIGINS", "*").split(",") if o.strip()]

model: core.QwenVL | None = None
# The model is shared GPU state: serialize generation across requests.
model_lock = threading.Lock()

@asynccontextmanager
async def lifespan(app: fastapi.FastAPI):
    global model
    model = core.CoreModel(
        img_model_name=IMG_MODEL_NAME,
        text_model_name=TEXT_MODEL_NAME,
        prompt=PROMPT,
        pivot_lang=PIVOT_LANGUAGE,
        img_device=IMG_DEVICE,
        text_device=TEXT_DEVICE,
        img_quantization=IMG_QUANTIZATION,
        text_quantization=TEXT_QUANTIZATION,
        max_length=MAX_LENGTH,
        max_pixels=MAX_PIXELS,
        token=TOKEN,
    )
    yield


app = fastapi.FastAPI(lifespan=lifespan)

# The frontend is served separately (possibly from another machine).
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/languages")
def languages():
    return {
        "languages": LANGUAGES,
        "default_src": DEFAULT_SRC_LANG if DEFAULT_SRC_LANG in LANGUAGES else LANGUAGES[0],
        "default_tgt": DEFAULT_TGT_LANG if DEFAULT_TGT_LANG in LANGUAGES else LANGUAGES[-1],
    }


# Sync endpoint: FastAPI runs it in a worker thread, so the blocking
# generation call does not stall the event loop.
@app.post("/translate")
def translate(
    image: UploadFile = File(...),
    src_lang: str = Form(...),
    tgt_lang: str = Form(...),
):
    for name, value in (("src_lang", src_lang), ("tgt_lang", tgt_lang)):
        if value not in LANGUAGES:
            raise HTTPException(
                status_code=400,
                detail=f"Unsupported {name} '{value}'. Allowed: {', '.join(LANGUAGES)}.",
            )

    try:
        img = Image.open(io.BytesIO(image.file.read())).convert("RGB")
    except UnidentifiedImageError:
        raise HTTPException(status_code=400, detail="Uploaded file is not a valid image.")

    with model_lock:
        text = model.generate([img], src_lang, tgt_lang)[0]

    return {"text": text.strip()}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host=env("HOST", "0.0.0.0"), port=PORT)
