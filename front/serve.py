"""Static server for the frontend (standard library only).

Usage:
    API_URL=http://backend-host:8000 python serve.py [--host 0.0.0.0] [--port 5500]

Settings are read from the environment or from a .env file (front/.env, then
the repository root .env); real environment variables take precedence:
    API_URL      backend URL as seen from the user's browser
    FRONT_HOST   listen address (default 0.0.0.0)
    FRONT_PORT   listen port (default 5500)

If API_URL is set, /config.js is generated from it; otherwise the config.js
file in this directory is served as is. Any other static web server
(nginx, Apache, ...) also works: just edit config.js.
"""
import argparse
import json
import os
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

FRONT_DIR = Path(__file__).resolve().parent


def load_env_files():
    """Minimal .env loader (KEY=VALUE lines) so this script needs no dependencies."""
    for env_file in (FRONT_DIR / ".env", FRONT_DIR.parent / ".env"):
        if not env_file.is_file():
            continue
        for line in env_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.removeprefix("export ").split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip("'\""))


class Handler(SimpleHTTPRequestHandler):
    def end_headers(self):
        # Make browsers revalidate on every load so rebuilt files show up
        # immediately (cheap: unchanged files answer 304 Not Modified).
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def do_GET(self):
        api_url = os.environ.get("API_URL")
        if api_url and self.path.split("?", 1)[0] == "/config.js":
            body = f"window.APP_CONFIG = {{ apiUrl: {json.dumps(api_url)} }};\n".encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/javascript; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        super().do_GET()


def main():
    load_env_files()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--host", default=os.environ.get("FRONT_HOST", "0.0.0.0"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("FRONT_PORT", 5500)))
    args = parser.parse_args()

    server = ThreadingHTTPServer((args.host, args.port), partial(Handler, directory=str(FRONT_DIR)))
    api = os.environ.get("API_URL") or "(from config.js)"
    print(f"Serving frontend on http://{args.host}:{args.port}  ->  backend {api}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
