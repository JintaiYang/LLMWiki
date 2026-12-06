"""仅本机访问的蒙牛乳业研究台。python3 scripts/dashboard_server.py --port 8775"""
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit
import argparse

ROOT = Path(__file__).resolve().parents[1]


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT / "dashboard"), **kwargs)

    def do_GET(self):
        path = unquote(urlsplit(self.path).path)
        if path.startswith("/evidence/"):
            target = (ROOT / path[len("/evidence/"):]).resolve()
            base = ROOT.resolve()
            if (not target.is_relative_to(base)) or (not target.is_file()) or target.suffix.lower() not in {".json", ".pdf", ".md", ".txt", ".csv"}:
                self.send_error(404)
                return
            content = target.read_bytes()
            kind = "application/json; charset=utf-8"
            if target.suffix.lower() == ".pdf":
                kind = "application/pdf"
            elif target.suffix.lower() in {".md", ".txt", ".csv"}:
                kind = "text/plain; charset=utf-8"
            self.send_response(200)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)
            return
        super().do_GET()

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8775)
    args = parser.parse_args()
    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
        print(f"蒙牛乳业研究台：http://127.0.0.1:{server.server_port}/", flush=True)
        server.serve_forever()
