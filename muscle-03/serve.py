"""Local-only fallback for browsers which disallow opening a standalone HTML."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import hashlib
import json
import sys
import webbrowser


class LocalPage(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.headers.get("Host") != self.server.local_host or self.path not in ("/", "/index.html"):
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(self.server.body)))
        self.send_header("Cache-Control", "private, no-store")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.end_headers()
        self.wfile.write(self.server.body)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    home = Path(__file__).resolve().parent
    body = (home/"index.html").read_bytes()
    proof = json.loads((home/"manifest.json").read_bytes())
    if hashlib.sha256(body).hexdigest() != proof["htmlSha256"]:
        sys.exit("index.html: SHA-256 mismatch")
    with ThreadingHTTPServer(("127.0.0.1", 0), LocalPage) as server:
        server.body = body
        server.local_host = "127.0.0.1:" + str(server.server_port)
        url = "http://" + server.local_host + "/index.html"
        print(url, flush=True)
        if "--no-browser" not in sys.argv:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
