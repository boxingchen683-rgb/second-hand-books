"""Local static frontend plus same-origin API proxy; no server HTML rendering."""
import os
from pathlib import Path
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
from dotenv import load_dotenv

ROOT=Path(__file__).resolve().parent
load_dotenv(ROOT/'.env')
API_PORT=int(os.getenv('PORT','8000'))


class Handler(SimpleHTTPRequestHandler):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,directory=str(ROOT/'frontend'),**kwargs)

    def handle(self):
        try:
            super().handle()
        except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError):
            # A browser can leave the page while a response is being written.
            self.close_connection = True

    def end_headers(self):
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('X-Frame-Options','DENY')
        self.send_header('Referrer-Policy','same-origin')
        self.send_header('Content-Security-Policy',"default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'")
        super().end_headers()

    def do_GET(self):
        if self.path.startswith('/api/'):
            return self.proxy()
        return super().do_GET()

    def do_POST(self):self.proxy()
    def do_PATCH(self):self.proxy()
    def do_PUT(self):self.proxy()
    def do_DELETE(self):self.proxy()
    def do_OPTIONS(self):self.proxy()

    def proxy(self):
        if not self.path.startswith('/api/'):
            self.send_error(404);return
        length=int(self.headers.get('Content-Length',0))
        if length>8*1024*1024:
            self.send_error(413);return
        payload=self.rfile.read(length) if length else None
        headers={k:v for k,v in self.headers.items() if k.lower() in ('content-type','cookie','x-csrf-token','idempotency-key','origin')}
        req=Request(f'http://127.0.0.1:{API_PORT}'+self.path,data=payload,headers=headers,method=self.command)
        try:
            try:response=urlopen(req,timeout=45)
            except HTTPError as error:response=error
            with response:
                content=response.read()
                self.send_response(response.status)
                for key,value in response.headers.items():
                    if key.lower() not in ('connection','transfer-encoding','server','date','content-length'):
                        self.send_header(key,value)
                self.send_header('Content-Length',str(len(content)));self.end_headers();self.wfile.write(content)
        except URLError:
            content='{"error":{"message":"后端服务未启动，请先启动后端。"}}'.encode()
            self.send_response(502);self.send_header('Content-Type','application/json; charset=utf-8')
            self.send_header('Content-Length',str(len(content)));self.end_headers();self.wfile.write(content)

    def log_message(self,format,*args):
        # Never log query strings, request headers or bodies.
        pass


if __name__=='__main__':
    port=int(os.getenv('FRONTEND_PORT','5173'))
    print(f'校园闲置前端：http://127.0.0.1:{port}；按Ctrl+C停止。',flush=True)
    ThreadingHTTPServer(('127.0.0.1',port),Handler).serve_forever()
