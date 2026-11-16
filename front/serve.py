"""Static server for the frontend (standard library only).

Usage:
    API_URL=http://backend-host:8000 python serve.py [--host 0.0.0.0] [--port 5500]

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


class Handler(SimpleHTTPRequestHandler):
    def do_GET(self):
        api_url = os.environ.get("API_URL")
        if api_url and self.path.split("?", 1)[0] == "/config.js":
            body = f"window.APP_CONFIG = {{ apiUrl: {json.dumps(api_url)} }};\n".encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/javascript; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
            return
        super().do_GET()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--host", default=os.environ.get("HOST", "0.0.0.0"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", 5500)))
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
