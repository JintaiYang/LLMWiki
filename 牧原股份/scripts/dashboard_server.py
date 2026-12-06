#!/usr/bin/env python3
"""本地牧原研究台。python3 scripts/dashboard_server.py --port 8788"""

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
            if target.suffix.lower() not in {".json", ".html", ".htm", ".md", ".txt", ".pdf", ".csv"}:
                self.send_error(404)
                return
            content = target.read_bytes()
            kind = {
                ".html": "text/html; charset=utf-8",
                ".htm": "text/html; charset=utf-8",
                ".json": "application/json; charset=utf-8",
                ".md": "text/plain; charset=utf-8",
                ".txt": "text/plain; charset=utf-8",
                ".csv": "text/csv; charset=utf-8",
                ".pdf": "application/pdf",
            }.get(target.suffix.lower(), "application/octet-stream")
            self.send_response(200)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)
            return
        super().do_GET()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8788)
    args = parser.parse_args()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"http://127.0.0.1:{args.port}/", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
