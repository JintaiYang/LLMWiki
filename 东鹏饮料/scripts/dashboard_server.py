#!/usr/bin/env python3
"""本地东鹏饮料研究台。python3 scripts/dashboard_server.py --port 8770"""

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
            if not str(target).startswith(str(ROOT.resolve())) or not target.is_file():
                self.send_error(404)
                return
            if target.suffix.lower() not in {".json", ".htm", ".html", ".md", ".txt", ".pdf", ".csv"}:
                self.send_error(404)
                return
            content = target.read_bytes()
            kind = "application/octet-stream"
            if target.suffix.lower() in {".htm", ".html"}:
                kind = "text/html; charset=utf-8"
            elif target.suffix.lower() == ".json":
                kind = "application/json; charset=utf-8"
            elif target.suffix.lower() in {".md", ".txt", ".csv"}:
                kind = "text/plain; charset=utf-8"
            elif target.suffix.lower() == ".pdf":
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
    parser.add_argument("--port", type=int, default=8770)
    args = parser.parse_args()
    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
        print(f"东鹏饮料研究台：http://127.0.0.1:{server.server_port}/", flush=True)
        server.serve_forever()
