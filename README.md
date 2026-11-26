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

## Docker

Requires Docker Compose; the backend also needs an NVIDIA GPU with the
[NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/) installed.

```bash
docker compose up --build          # backend + frontend on this machine
docker compose up --build back     # only the backend (GPU machine)
docker compose up --build front    # only the frontend
```

Compose takes settings from the shell and from the `.env` next to
`docker-compose.yml`, which is optional. `back/.env` and `front/.env` are only read
when running without Docker; to use one with compose, pass it explicitly:

```bash
docker compose --env-file back/.env up --build back
API_URL=http://backend-host:8000 docker compose up front   # shell values win
```

Besides the variables above:

| Variable | Default | Description |
|---|---|---|
| `BACK_PORT` | `8000` | Host port published for the backend |
| `FRONT_PORT` | `5500` | Host port published for the frontend |
| `API_URL` | `http://localhost:8000` | Backend URL as seen from the browser; must match the backend host and `BACK_PORT` |
| `PROMPT_FILE` | `./back/prompt.txt` | Host prompt file mounted into the backend (`PROMPT` is set by compose) |

Model weights are cached in the `hf-cache` volume, so only the first start downloads them.
