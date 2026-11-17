FROM python:3.13-alpine

ENV PYTHONUNBUFFERED=1 \
    FRONT_HOST=0.0.0.0 \
    FRONT_PORT=5500

WORKDIR /app
COPY index.html app.js style.css config.js serve.py ./
# Only the assets the page uses (the rest of assets/ are brand source files).
COPY ["assets/prhlt_logo.png", "assets/"]
COPY ["assets/valgrai/Logos/SVG/Marca valgrAI+claim horizontal_Positivo.svg", "assets/valgrai/Logos/SVG/Icono valgrAi_Positivo_cuadrado.svg", "assets/valgrai/Logos/SVG/"]
COPY ["assets/valgrai/Tipografía/SpaceGrotesk-VariableFont_wght.ttf", "assets/valgrai/Tipografía/"]

EXPOSE 5500
# API_URL (backend URL as seen from the user's browser) is read at runtime.
CMD ["python", "serve.py"]
