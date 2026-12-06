# -*- coding: utf-8 -*-
"""仅本机访问的宁德时代研究台。python3 scripts/dashboard_server.py --port 8768"""
from pathlib import Path
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlsplit
import argparse
ROOT=Path(__file__).resolve().parents[1]

class Handler(SimpleHTTPRequestHandler):
    def __init__(self,*args,**kwargs): super().__init__(*args,directory=str(ROOT/'dashboard'),**kwargs)
    def do_GET(self):
        path=unquote(urlsplit(self.path).path)
        if path.startswith('/evidence/') or path.startswith('/checks/') or path=='/Home.md':
            if path.startswith('/evidence/'):
                base=ROOT;relative=path[len('/evidence/'):]
            elif path.startswith('/checks/'):
                base=ROOT/'14_质量检查/dashboard';relative=path[len('/checks/'):]
            else:base=ROOT;relative='Home.md'
            target=(base/relative).resolve()
            if not target.is_relative_to(base.resolve()) or not target.is_file() or target.suffix.lower() not in {'.json','.pdf','.md','.txt','.csv','.png'}:
                self.send_error(404);return
            content=target.read_bytes();typ=self.guess_type(str(target))
            if target.suffix.lower() in {'.md','.txt'}:typ='text/plain; charset=utf-8'
            self.send_response(200);self.send_header('Content-Type',typ);self.send_header('Content-Length',str(len(content)));self.end_headers();self.wfile.write(content)
        else:super().do_GET()
    def end_headers(self):
        self.send_header('Cache-Control','no-store, max-age=0');self.send_header('X-Content-Type-Options','nosniff');super().end_headers()

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--port',type=int,default=8768);args=parser.parse_args()
    with ThreadingHTTPServer(('127.0.0.1',args.port),Handler) as server:
        print(f'宁德时代研究台：http://127.0.0.1:{server.server_port}/',flush=True);server.serve_forever()
