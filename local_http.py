"""Small same-origin local static/JSON transport. No directory listing, upload path or shell."""
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote,urlsplit
import argparse
import base64
import binascii
import json
import re
MAX_BODY=24*1024*1024
def read_b64(text,limit=12*1024*1024):
    if not isinstance(text,str) or len(text)>((limit+2)//3)*4:raise ValueError("Missing or oversized file")
    try:data=base64.b64decode(text,validate=True)
    except (ValueError,binascii.Error):raise ValueError("Invalid file encoding") from None
    if not data or len(data)>limit:raise ValueError("Missing or oversized file")
    return data
def b64(data):return base64.b64encode(data).decode("ascii")
def serve(root, dispatch, title, default_port):
    p=argparse.ArgumentParser(description=title);p.add_argument("--port",type=int,default=default_port);a=p.parse_args()
    if not 0<=a.port<=65535:raise SystemExit("Port out of range")
    root=Path(root).resolve()
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*_):pass
        def reply(self,status,ct,data):
            self.send_response(status);self.send_header("Content-Type",ct);self.send_header("Content-Length",str(len(data)))
            self.send_header("X-Content-Type-Options","nosniff");self.send_header("Cache-Control","no-store");self.send_header("Referrer-Policy","no-referrer");self.send_header("Cross-Origin-Resource-Policy","same-origin")
            self.send_header("Content-Security-Policy","default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' blob: data:; font-src 'self' blob: data:; media-src 'self' blob: data:; connect-src 'self' blob:; frame-ancestors 'none'; base-uri 'none'");self.end_headers()
            if self.command!="HEAD":self.wfile.write(data)
        def guard(self,write=False):
            h=self.headers.get("Host","");port=self.server.server_port
            if h not in (f"localhost:{port}",f"127.0.0.1:{port}") or self.headers.get("Sec-Fetch-Site")=="cross-site" or (write and self.headers.get("Origin")!="http://"+h):
                self.reply(403,"text/plain",b"Local same-origin requests only");return False
            return True
        def do_GET(self):
            if not self.guard():return
            n=unquote(urlsplit(self.path).path).lstrip("/")
            if not n or n in ("studio","studio/"):n="studio/index.html"
            if (not re.fullmatch(r"(?:studio|examples)/[A-Za-z0-9_ ./-]+",n) or any(x in (".","..","") or x.startswith(".") for x in n.split("/"))):
                return self.reply(404,"text/plain",b"Not found")
            f=(root/n).resolve()
            if not f.is_relative_to(root) or not f.is_file() or f.stat().st_size>20*1024*1024:return self.reply(404,"text/plain",b"Not found")
            ct={".html":"text/html; charset=utf-8",".css":"text/css",".js":"application/javascript",".mjs":"application/javascript",".json":"application/json",".png":"image/png",".jpg":"image/jpeg",".ttf":"font/ttf",".txt":"text/plain",".cube":"text/plain",".zip":"application/zip"}.get(f.suffix.lower())
            if ct is None:return self.reply(404,"text/plain",b"Not found")
            self.reply(200,ct,f.read_bytes())
        do_HEAD=do_GET
        def do_POST(self):
            if not self.guard(True):return
            route=urlsplit(self.path).path
            if not re.fullmatch(r"/api/[a-z][a-z0-9-]*",route):return self.reply(404,"text/plain",b"Unknown endpoint")
            try:
                size=int(self.headers.get("Content-Length","-1"))
                if not 1<=size<=MAX_BODY:return self.reply(413,"text/plain",b"Payload exceeds local preview limit")
                if self.headers.get("Content-Type","").split(";")[0]!="application/json":return self.reply(415,"text/plain",b"Expected JSON")
                body=json.loads(self.rfile.read(size))
                if not isinstance(body,dict):raise ValueError("Expected object")
                value=dispatch(route[5:],body)
                data=json.dumps(value,ensure_ascii=True,allow_nan=False).encode()
                self.reply(200,"application/json",data)
            except (BrokenPipeError,ConnectionResetError):pass
            except Exception as ex:self.reply(422,"application/json",json.dumps({"error":str(ex)[:420]}).encode())
    with ThreadingHTTPServer(("127.0.0.1",a.port),Handler) as server:
        print(f"{title}: http://127.0.0.1:{server.server_port}/studio/",flush=True)
        try:server.serve_forever()
        except KeyboardInterrupt:pass
