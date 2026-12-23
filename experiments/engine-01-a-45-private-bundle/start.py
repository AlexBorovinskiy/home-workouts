"""Private 45/160 viewer. One local document, no file server and no alternate source."""
import base64
import hashlib
import io
import os
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import secrets
import stat
import sys
import time
import webbrowser
import zipfile

ROOT = Path(__file__).resolve().parent
PLAYER = (1067535, "6657a65e1bfafce65083b62981683027cacdfb35fb63bf2a5dca75f9f63ba3b8")
SEEK2 = (56131164, "989b902c38ae54068daf6f3a9fe6e9b2b6b770f5a2c3c47391a8ef7b12086222")
HTML = (1501338, "f218bedb687b26c19e0a97f74a60a37980ff129389b61444d2f29366035abae7")
DRIVE = (946256, "b42471e606dcbcd92d4ad8ba3df2599700cdd6b7d96a7eb0760ed7c9fecda4de")
MEMBERS = {"preview.html", "start.py", "legs45.profile", "START-RU.txt", "qa.mjs",
           "browser_test.py", "THREE-MIT-LICENSE.txt", "SHA256SUMS"}
PLAYER_FILE = "inputs/player45.zip"
SEEK2_FILE = "inputs/seek2.zip"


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


def player(raw):
    with zipfile.ZipFile(io.BytesIO(verified(raw, PLAYER, "player"))) as src:
        require(len(src.infolist()) == len(MEMBERS) and set(src.namelist()) == MEMBERS, "player-members")
        require(src.testzip() is None, "player-crc")
        manifest = src.read("SHA256SUMS").decode("ascii").splitlines()
        pins = {row[66:]: row[:64] for row in manifest}
        require(len(manifest) == 7 and pins.keys() == MEMBERS - {"SHA256SUMS"}, "player-manifest")
        for key, value in pins.items():
            require(sha(src.read(key)) == value, "player-member")
        return (verified(src.read("preview.html"), HTML, "html"),
                verified(src.read("legs45.profile"), DRIVE, "profile"))


def once(src, before, after):
    require(src.count(before) == 1, "page-template")
    return src.replace(before, after)


def between(src, start, end, value):
    require(src.count(start) == 1 and src.count(end) == 1, "page-template")
    i, j = src.index(start), src.index(end)
    require(i < j, "page-template")
    return src[:i]+value+src[j:]


def csp(source):
    return "'sha256-"+base64.b64encode(hashlib.sha256(source.encode()).digest()).decode()+"'"


# The original chooseProfile and chooseArchive callbacks still validate a file-like
# input. Only openRecording's gated read callback can decode the B payload.
BOOT = """
function embedded(name,length) {
  return Object.freeze({size:length, async arrayBuffer() {
    const parent=el(name);
    need(parent && parent.content,'missing-payload');
    const bytes=new Uint8Array(length);
    let offset=0;
    // Split at base64 block boundaries, so no full-size binary string is needed.
    for (const item of parent.content.children) {
      const block=atob(item.textContent);
      need(offset+block.length<=length,'payload-length');
      for(let i=0;i<block.length;i++) bytes[offset++]=block.charCodeAt(i);
    }
    parent.remove();
    need(offset===length,'payload-length');
    return bytes.buffer;
  }});
}
async function startLocal() {
  await chooseProfile(embedded('legBytes',946256));
  if (failure || !profile) return;
  // All 45 are solved and the pinned forecast hashes checked by projectProfile.
  await chooseArchive(embedded('motionBytes',56131164));
}
"""

STATUS = """
function message(title,hint) {
  label('status',title);
  label('hint',hint);
  el('spinner').hidden=!busy;
  controls();
}
function fail(code,err) {
  drop();
  busy=false;
  failure=code;
  reason=/^[a-z0-9-]{1,48}$/.test(err?.message||'')?err.message:code;
  profile=null;
  for (const id of ['legBytes','motionBytes']) el(id)?.remove();
  message(code==='webgl'?'Нужен WebGL 2':'Сравнение остановлено',
    'Закройте вкладку и повторите запуск из проверенной папки в Chrome или Edge с WebGL 2. Код '+reason+'.');
}
"""


def shell(html):
    """Bind only startup and instructions. Keep source modules, audit and Play intact."""
    header, scripts = verified(html, HTML, "html").decode().split('<script type="importmap">')
    imports, scripts = scripts.split('</script>\n<script type="module">')
    original, tail = scripts.split("</script>")
    header = between(header, '    <nav aria-label="Локальные файлы">', "  </header>",
                     '    <nav aria-label="Справка"><button id="help" class="icon" aria-label="Справка" '
                     'title="Справка"><svg><use href="#info"/></svg></button></nav>\n')
    header = once(header, 'Готовим демонстрацию…', 'Проверяем комплект…')
    header = once(header, "Если сцена не появилась, откройте распакованный HTML в Chrome или Edge с WebGL 2.",
                  "Файлы остаются на этом компьютере. Дождитесь проверки обеих сцен.")
    header = between(header, "  <h2>Как открыть запись B</h2>", '  <p id="details">',
                     '  <h2>Приседание · 45 из 160</h2>\n'
                     '  <p>Автономное сравнение. Для повторного открытия запустите комплект заново.</p>\n')
    header = once(header, " В демонстрации у робота свои движения.", "")
    # The user has already consented at the launcher. Remove all file pickers,
    # retry actions and the demo button. Never fall back after a blocked input.
    main = between(original, "  el('demo').hidden=", "  el('mode').classList.toggle", "")
    main = between(main, "function message(", "function begin(", STATUS)
    main = between(main, "async function demo()", "async function chooseProfile(", BOOT)
    main = between(main, "for (const [key,field,handler]", "el('help').onclick=", "")
    main = once(main, "el('demo').onclick=demo;", "")
    main = once(main, "Теперь выберите свой исходный ZIP seek2 B.", "Проверяем встроенную запись B.")
    main = once(main, "Выберите локальный профиль этого комплекта.", "Идёт проверка входов.")
    main = once(main, "  await demo();", "  await startLocal();")
    main = once(main, "import {openDemo,openRecording}", "import {openRecording}")
    require("connect-src 'none'" in header and csp(imports) in header, "page-policy")
    return header, imports, original, main, tail


def encoded(name, data):
    # Inert HTML template. No executable input, external resource or data URL.
    yield ('<template id="'+name+'">').encode()
    step = 3*65536
    for i in range(0, len(data), step):
        yield b"<span>"+base64.b64encode(data[i:i+step])+b"</span>"
    yield b"</template>"


def document(parts, payloads):
    header, imports, original, main, tail = parts
    header = once(header, csp(original), csp(main))
    yield header.encode()
    for name, data in payloads:
        yield from encoded(name, data)
    yield ('<script type="importmap">'+imports+'</script>\n<script type="module">'+main+
           '</script>'+tail).encode()


def preflight(folder):
    require(not (folder/"inputs").is_symlink(), "input-directory")
    html, drive = player(read(folder/PLAYER_FILE, PLAYER, "player"))
    parts = shell(html)
    # Opaque SHA-256 check only. Do not open the inner B ZIP in Python.
    archive = read(folder/SEEK2_FILE, SEEK2, "seek2")
    return parts, [("legBytes", drive), ("motionBytes", archive)]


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
        print("ENGINE-01 A   /   Приседание   /   Предпросмотр 45 из 160")
        print("Открыть личное сравнение на этом компьютере? Файлы остаются здесь.")
        if input("Введите 1 и нажмите Enter для запуска. Enter без цифры отменит запуск. ").strip() != "1":
            print("Запуск отменён.")
            return
    parts, payloads = preflight(ROOT)
    if argv == ["--check"]:
        print("OK · player45.zip + seek2.zip · SHA-256 · без запуска браузера")
        return
    serve(tuple(document(parts, payloads)), argv == ["--manual"])


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except (KeyboardInterrupt, EOFError):
        sys.exit(1)
    except (OSError, ValueError, zipfile.BadZipFile) as exc:
        reason = str(exc) if isinstance(exc, ValueError) and str(exc).isascii() and len(str(exc)) < 32 else "input"
        print("Запуск остановлен. Распакуйте проверенный комплект в новую папку. Код "+reason+".", file=sys.stderr)
        sys.exit(1)
