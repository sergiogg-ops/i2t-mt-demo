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
| `IMG_MODEL_NAME` | `Qwen/Qwen3.5-4B` | Image model (reads the image, translates into the pivot language) |
| `TEXT_MODEL_NAME` | `facebook/m2m100_1.2B` | Text MT model (pivot language → target language) |
| `PIVOT_LANGUAGE` | `English` | Intermediate language between the two models |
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
docker compose up --build front proxy    # only the frontend (+ HTTPS proxy)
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
| `HTTPS_PORT` / `HTTP_PORT` | `8443` / `8080` | Host ports of the proxy, the entry point for users (the frontend itself is not published) |
| `API_URL` | `http://localhost:8000` | Backend URL as seen from the browser; must match the backend host and `BACK_PORT` |
| `PROMPT_FILE` | `./back/prompt.txt` | Host prompt file mounted into the backend (`PROMPT` is set by compose) |
| `MODELS_DIR` | `./back/checkpoints` | Host folder with local models, mounted at `/app/checkpoints` |

Model names are Hugging Face Hub ids or local directories. Keep local models in
`back/checkpoints/` (or point `MODELS_DIR` at another folder) and refer to them as
`checkpoints/<dir>`, e.g. `TEXT_MODEL_NAME=checkpoints/m2m_exp1/merged`; that path
works both with and without Docker. A LoRA adapter must be merged first:
`python back/merge_lora.py back/checkpoints/<exp>/final`.

Model weights are cached in the `hf-cache` volume, so only the first start downloads them.

## HTTPS (internal network)

The `proxy` service (Caddy, config in `proxy/Caddyfile`) is the single entry point:
it serves the frontend at `/` and the backend at `/api/`, over HTTPS and plain HTTP.
The page and the API share one address, so there is no mixed-content blocking and no CORS.

```bash
SITE_HOSTS="optimus.prhlt.upv.es, localhost" docker compose up --build
# open https://optimus.prhlt.upv.es:8443   (or http://...:8080)
```

| Variable | Default | Description |
|---|---|---|
| `SITE_HOSTS` | `localhost` | Hostnames the certificate is issued for (comma-separated) |
| `HTTPS_PORT` / `HTTP_PORT` | `8443` / `8080` | Host ports of the proxy |
| `TLS` | `internal` | `internal` (Caddy's local CA) or `"/certs/<cert> /certs/<key>"` for a real certificate |
| `CERTS_DIR` | `./proxy/certs` | Host folder mounted at `/certs` in the proxy |
| `BACKEND_UPSTREAM` | `back:8000` | Backend as seen from the proxy: `back:8000`, `http://gpu-host:8001` (another machine), or `host.docker.internal:8001` (this machine, outside Docker) |

Leave `API_URL` unset (it defaults to `/api` under compose); a full `http://` URL would be
blocked by browsers on the HTTPS page.

Frontend and proxy on one machine, backend on another:

```bash
BACKEND_UPSTREAM=http://mtgpu2.prhlt.upv.es:8001 SITE_HOSTS=optimus.prhlt.upv.es docker compose up --build front proxy
```

The certificate comes from Caddy's own local CA, so browsers show a warning until its root
certificate is trusted. To remove the warning, export the root and install it in the browser
or OS trust store (it stays valid across restarts, kept in the `caddy-data` volume):

```bash
docker compose cp proxy:/data/caddy/pki/authorities/local/root.crt caddy-root.crt
# docker-compose v1 has no cp: docker cp $(docker-compose ps -q proxy):/data/caddy/pki/authorities/local/root.crt caddy-root.crt
```

In Firefox: Settings → Privacy & Security → Certificates → View Certificates → Authorities →
Import, and tick "Trust this CA to identify websites". This is the only way past the warning
for hosts with HSTS, where the browser offers no "accept the risk" button.

For a certificate every browser trusts without setup, get one for the hostname (e.g. from
the university's certificate service), copy the full chain and the key into `proxy/certs/`
and set:

```bash
TLS="/certs/fullchain.pem /certs/privkey.pem" SITE_HOSTS=demosmt.prhlt.upv.es docker compose up --build front proxy
```
