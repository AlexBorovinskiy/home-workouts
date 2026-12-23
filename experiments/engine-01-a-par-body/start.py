"""Private par A control. One local document, no file server and no alternate source."""
import base64
import hashlib
import os
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import secrets
import stat
import sys
import time
import webbrowser

ROOT = Path(__file__).resolve().parent
SHELL = (0, "SHELL_SHA256")  # filled once by the offline builder
BANK = (11766093, "629e1c097bd065b8ecfa5cab23543ee6d0ea6961877e8fc9c398db02b6666917")
RECORD = (22173151, "d7bbda7e7f5c13cee52cf670ec9ba0e657feba956e6c377d794a8bc01c08d662")
C05 = (50581610, "c9816dfa919a3dffd022f50e900dceaae0d17e3b44b516fa79b94fb80781cea6")


def require(ok, code):
    if not ok:
        raise ValueError(code)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def verified(raw, pin, name):
    require(len(raw) == pin[0], name+"-size")
    require(sha(raw) == pin[1], name+"-sha256")
    return raw


def read(path, pin, name):
    try:
        info = path.lstat()
        require(stat.S_ISREG(info.st_mode), name+"-file")
        require(info.st_size == pin[0], name+"-size")
        with path.open("rb") as stream:
            require(stat.S_ISREG(os.fstat(stream.fileno()).st_mode), name+"-file")
            raw = stream.read(pin[0]+1)
    except OSError:
        raise ValueError(name+"-file") from None
    # All later operations consume these bytes, never a second file lookup.
    return verified(raw, pin, name)


def encoded(name, data):
    # Inert HTML template. No executable input, external resource or data URL.
    yield ('<template id="'+name+'">').encode()
    step = 3*65536
    for i in range(0, len(data), step):
        yield b"<span>"+base64.b64encode(data[i:i+step])+b"</span>"
    yield b"</template>"


def document(parts, payloads):
    yield parts[0]
    for name, data in payloads:
        yield from encoded(name, data)
    yield parts[1]


def preflight(folder):
    require(not (folder/"inputs").is_symlink(), "input-directory")
    bank = read(folder/"inputs/par-a.bank", BANK, "forecast")
    app = read(folder/"inputs/view.shell", SHELL, "app")
    parts = app.split(b"<!--PAYLOAD-->")
    require(len(parts) == 2, "app-layout")
    par = read(folder/"inputs/par-a.record", RECORD, "par-a")
    c05 = read(folder/"inputs/c05.zip", C05, "c05")
    return parts, [("keysData", bank), ("parData", par), ("meshData", c05)]


def serve(chunks, manual):
    """One authorized top-level navigation. No URL for a file, no filesystem handlers."""
    ticket = "/"+secrets.token_urlsafe(32)
    size = sum(len(b) for b in chunks)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def setup(self):
            super().setup()
            self.connection.settimeout(10)

        def do_GET(self):
            h = self.headers
            if (self.path != ticket or self.server.sent or self.client_address[0] != "127.0.0.1"
                    or h.get_all("Host") != [self.server.authority]
                    or h.get("Sec-Fetch-Site", "none") != "none"
                    or h.get("Sec-Fetch-Mode", "navigate") != "navigate"
                    or h.get("Sec-Fetch-Dest", "document") != "document"
                    or "Origin" in h or "Referer" in h or "Range" in h):
                self.send_error(404)
                return
            self.server.sent = True
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(size))
            self.send_header("Cache-Control", "no-store, private")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Cross-Origin-Resource-Policy", "same-origin")
            self.send_header("Content-Security-Policy", "frame-ancestors 'none'; connect-src 'none'")
            self.end_headers()
            for chunk in chunks:
                self.wfile.write(chunk)
            self.server.complete = True

    class Local(HTTPServer):
        allow_reuse_address = False
        sent = complete = False

        def handle_error(self, request, client_address):
            pass

    with Local(("127.0.0.1", 0), Handler) as server:
        server.authority = "127.0.0.1:"+str(server.server_port)
        url = "http://"+server.authority+ticket
        print("Проверка завершена. Откройте этот одноразовый адрес только на своём компьютере.", flush=True)
        print(url, flush=True)
        if not manual:
            try:
                webbrowser.open_new_tab(url)
            except (OSError, webbrowser.Error):
                pass  # The same URL is available for manual local navigation.
        deadline = time.monotonic()+120
        server.timeout = 1
        while not server.sent and time.monotonic() < deadline:
            server.handle_request()
        require(server.complete, "local-page")


def main(argv):
    require(argv in ([], ["--manual"], ["--check"]), "arguments")
    if argv != ["--check"]:
        print("ENGINE-01 A   /   Приседание   /   par A, контроль, не B, не физическая симуляция")
        print("Открыть личное сравнение на этом компьютере? Файлы остаются здесь.")
        if input("Введите 1 и нажмите Enter для запуска. Enter без цифры отменит запуск. ").strip() != "1":
            print("Запуск отменён.")
            return
    parts, payloads = preflight(ROOT)
    if argv == ["--check"]:
        print("OK · par A · 160/160 · только контроль · SHA-256 · без запуска браузера")
        return
    serve(tuple(document(parts, payloads)), argv == ["--manual"])


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except (KeyboardInterrupt, EOFError):
        sys.exit(1)
    except (OSError, ValueError) as exc:
        reason = str(exc) if isinstance(exc, ValueError) and str(exc).isascii() and len(str(exc)) < 32 else "input"
        print("Запуск остановлен. Распакуйте проверенный комплект в новую папку. Код "+reason+".", file=sys.stderr)
        sys.exit(1)
