from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path


class Viewer(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path not in ('/', '/index.html'):
            return self.send_error(404)
        data = Path(__file__).with_name('index.html').read_bytes()
        self.send_response(200)
        self.send_header('Content-Type','text/html; charset=utf-8')
        self.send_header('Content-Length',str(len(data)))
        self.end_headers()
        self.wfile.write(data)


if __name__=='__main__':
    print('http://127.0.0.1:8061/index.html')
    HTTPServer(('127.0.0.1',8061),Viewer).serve_forever()
