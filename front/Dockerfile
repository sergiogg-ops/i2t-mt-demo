FROM python:3.13-alpine

ENV PYTHONUNBUFFERED=1 \
    FRONT_HOST=0.0.0.0 \
    FRONT_PORT=5500

WORKDIR /app
COPY index.html app.js style.css config.js serve.py ./

EXPOSE 5500
# API_URL (backend URL as seen from the user's browser) is read at runtime.
CMD ["python", "serve.py"]
