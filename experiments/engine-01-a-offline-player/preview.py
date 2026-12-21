"""Assemble the local player without reading any archive or making network requests."""
import argparse
import base64
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
VENDOR = HERE.parents[1] / "opensim-lab/vendor"


def verified(name, expected):
    data = (VENDOR / name).read_bytes()
    if sha256(data).hexdigest() != expected:
        raise ValueError("unexpected vendor digest")
    return data


def inline(module):
    # Use bare specifiers for the import map. data: URLs have no relative base.
    code = (HERE / module).read_text(encoding="utf-8")
    code = code.replace("from '../../motion-core/kinematics.mjs'", "from 'kinematics.mjs'")
    code = code.replace("from '../../opensim-lab/vendor/three-anatomy.mjs'", "from 'three'")
    return re.sub(r"from '\./([a-z]+\.mjs)'", r"from '\1'", code)


def data_url(data):
    return "data:text/javascript;base64," + base64.b64encode(data).decode("ascii")


def build():
    vendor = verified("three-anatomy.mjs", "100a695a1f790c119eb782ba37f86ff3fa5aefedda4dfec4b601973b14ba5f66")
    license_txt = verified("THREE-MIT-LICENSE.txt", "8b378ebe60e2fe500158cb0ac71cb5e8b7d92953c2abcc63a0eb90499653b5bc")
    modules = {name: data_url(inline(name).encode()) for name in (
        "archive.mjs", "importer.mjs", "demo.mjs", "knee.mjs", "sync.mjs")}
    modules["three"] = data_url(vendor)
    # Pinned 63a1954. The two imports are the only browser adaptations.
    core = (HERE.parents[1] / "motion-core/kinematics.mjs").read_bytes()
    if sha256(core).hexdigest() != "a5f3b7394efb4d3a91ca58b4060ab7b768ec623483bf53b103f3715d6759442b":
        raise ValueError("unexpected ENGINE-01 digest")
    core = core.replace(b"'node:assert/strict'", b"'assert-true'")
    core = core.replace(b"'../opensim-lab/vendor/three-anatomy.mjs'", b"'three'")
    modules["kinematics.mjs"] = data_url(core)
    # bindRig and composeMatrixPose use only the assertion predicate.
    modules["assert-true"] = data_url(b"export default function assert(ok,msg){if(!ok)throw new Error(msg)}")
    import_map = json.dumps({"imports": modules}, separators=(",", ":"))
    script = "/*\n" + license_txt.decode() + "*/\n" + inline("player.mjs")
    html = (HERE / "shell.html").read_text(encoding="utf-8")
    marker = '<script type="module">/* MODULE */</script>'
    if html.count(marker) != 1 or html.count("/* STYLE */") != 1 or "</script" in script.lower():
        raise ValueError("unexpected HTML template")
    html = html.replace("/* STYLE */", (HERE / "style.css").read_text(encoding="utf-8"))
    html = html.replace(marker, f'<script type="importmap">{import_map}</script>\n'
                               f'<script type="module">{script}</script>')
    hashes = " ".join("'sha256-" + base64.b64encode(sha256(s.encode()).digest()).decode() + "'"
                      for s in (import_map, script))
    return html.replace("APP_HASHES", hashes).encode("utf-8")


def serve(app, port):
    class Page(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            if self.path != "/" or self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}":
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(app)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.end_headers()
            self.wfile.write(app)

    with ThreadingHTTPServer(("127.0.0.1", port), Page) as server:
        print(f"http://127.0.0.1:{server.server_port}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--html", type=Path, help="write a new, standalone demo HTML")
    target.add_argument("--serve", action="store_true", help="serve the app on loopback only")
    parser.add_argument("--port", type=int, default=0, help="loopback port, default automatic")
    args = parser.parse_args()
    app = build()
    if args.serve:
        serve(app, args.port)
    else:
        with args.html.open("xb") as f:
            f.write(app)
        print("HTML SHA256", sha256(app).hexdigest())
