import io
import os
import threading
from contextlib import asynccontextmanager
from pathlib import Path

import fastapi
from fastapi import File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from dotenv import load_dotenv
from PIL import Image, UnidentifiedImageError

import core
import torch

load_dotenv()

PORT = int(os.environ.get("PORT", 8000))
TOKEN = os.environ.get("HF_TOKEN")
MODEL_NAME = os.environ.get("MODEL_NAME", "Qwen/Qwen3.5-4B")
DEVICE = os.environ.get("DEVICE") or torch.device("cuda" if torch.cuda.is_available() else "cpu")
MAX_LENGTH = int(os.environ.get("MAX_LENGTH", 512))
PROMPT = os.environ.get("PROMPT")
if not PROMPT:
    raise ValueError("Environment variable 'PROMPT' is not set, please specify a prompt for the model.")
with open(PROMPT, "r", encoding="utf-8") as f:
    PROMPT = f.read().strip()

FRONT_DIR = Path(__file__).resolve().parent.parent / "front"

model: core.QwenVL | None = None
# The model is shared GPU state: serialize generation across requests.
model_lock = threading.Lock()

@asynccontextmanager
async def lifespan(app: fastapi.FastAPI):
    global model
    model = core.QwenVL(
        model_name=MODEL_NAME,
        prompt=PROMPT,
        device=DEVICE,
        max_length=MAX_LENGTH,
        token=TOKEN,
    )
    yield


app = fastapi.FastAPI(lifespan=lifespan)

# Allows the frontend to be served from a different origin (e.g. another port).
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# Sync endpoint: FastAPI runs it in a worker thread, so the blocking
# generation call does not stall the event loop.
@app.post("/translate")
def translate(
    image: UploadFile = File(...),
    src_lang: str | None = Form(None),
    tgt_lang: str | None = Form(None),
):
    try:
        img = Image.open(io.BytesIO(image.file.read())).convert("RGB")
    except UnidentifiedImageError:
        raise HTTPException(status_code=400, detail="Uploaded file is not a valid image.")

    with model_lock:
        text = model.generate([img], src_lang, tgt_lang)[0]

    return {"text": text.strip()}


# Serve the frontend at / (registered last so it doesn't shadow /translate).
if FRONT_DIR.is_dir():
    app.mount("/", StaticFiles(directory=FRONT_DIR, html=True), name="front")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host=os.environ.get("HOST", "0.0.0.0"), port=PORT)
