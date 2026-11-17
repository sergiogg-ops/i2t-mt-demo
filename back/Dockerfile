FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    HF_HOME=/cache/huggingface

WORKDIR /app

# Dependencies first so code changes don't reinstall torch.
# The default torch wheel on Linux x86_64 bundles CUDA; the host needs the
# NVIDIA driver and the NVIDIA Container Toolkit.
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY app.py core.py ./
COPY prompt.txt prompt.txt

ENV HOST=0.0.0.0 \
    PORT=8000 \
    PROMPT=/app/prompt.txt

EXPOSE 8000
CMD ["python", "app.py"]
