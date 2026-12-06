#!/usr/bin/env python3
"""仅本机访问的药明康德研究台。python3 scripts/dashboard_server.py --port 8780"""

from pathlib import Path
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlsplit
import argparse

ROOT = Path(__file__).resolve().parents[1]


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT / "dashboard"), **kwargs)

    def do_GET(self):
        path = unquote(urlsplit(self.path).path)
        if path.startswith("/evidence/") or path == "/Home.md":
            relative = "Home.md" if path == "/Home.md" else path[len("/evidence/"):]
            target = (ROOT / relative).resolve()
            allowed = {".json", ".md", ".txt", ".csv", ".pdf"}
            if not target.is_relative_to(ROOT.resolve()) or not target.is_file() or target.suffix.lower() not in allowed:
                self.send_error(404)
                return
            content = target.read_bytes()
            kind = "application/json; charset=utf-8"
            if target.suffix.lower() in {".md", ".txt", ".csv"}:
                kind = "text/plain; charset=utf-8"
            if target.suffix.lower() == ".pdf":
                kind = "application/pdf"
            self.send_response(200)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)
        else:
            super().do_GET()

    def end_headers(self):
        self.send_header("Cache-Control", "no-store, max-age=0")
        self.send_header("X-Content-Type-Options", "nosniff")
        super().end_headers()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8780)
    args = parser.parse_args()
    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
        print(f"药明康德研究台：http://127.0.0.1:{server.server_port}/", flush=True)
        server.serve_forever()
