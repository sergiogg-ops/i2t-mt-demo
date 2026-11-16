# i2t-mt-demo
Image to text machine translation demo

The backend (model + API) and the frontend (static web page) run independently
and can live on different machines.

## Backend (`back/`, GPU machine)

```bash
cd back
pip install -r requirements.txt
python app.py
```

Configured through environment variables / `back/.env`:

| Variable | Default | Description |
|---|---|---|
| `PROMPT` | *(required)* | Path to the prompt file (uses `{source_lang}` / `{target_lang}`) |
| `MODEL_NAME` | `Qwen/Qwen3.5-4B` | Hugging Face model |
| `HF_TOKEN` | – | Hugging Face token |
| `DEVICE` | `cuda` if available | Torch device |
| `MAX_LENGTH` | `512` | Max new tokens |
| `HOST` / `PORT` | `0.0.0.0` / `8000` | Listen address |
| `LANGUAGES` | `English,Spanish,...` | Comma-separated allowed languages |
| `DEFAULT_SRC_LANG` / `DEFAULT_TGT_LANG` | `Chinese` / `English` | Preselected languages |
| `CORS_ORIGINS` | `*` | Comma-separated frontend origins allowed to call the API, e.g. `http://front-host:5500` |

API: `GET /languages`, `POST /translate` (multipart: `image`, `src_lang`, `tgt_lang`) → `{"text": ...}`.

## Frontend (`front/`, any machine)

```bash
cd front
API_URL=http://backend-host:8000 python serve.py --port 5500
```

`API_URL`, `FRONT_HOST` and `FRONT_PORT` (default `5500`) can also be put in
`front/.env` or the root `.env`; real environment variables take precedence.

Then open `http://<front-host>:5500`. Alternatives:

- Set `apiUrl` in `front/config.js` and serve the folder with any static server (nginx, `python -m http.server`, ...).
- Override per visit with `?api=http://backend-host:8000` in the page URL.

The backend URL must be reachable **from the user's browser**, not just from the frontend machine.
