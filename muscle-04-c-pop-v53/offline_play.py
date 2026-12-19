"""Launch only the delivery's loopback server, in a fresh private unpacked folder."""
from contextlib import contextmanager
from http.client import HTTPConnection
from pathlib import Path
import os
import re
import subprocess
import sys
import tempfile
from playwright.sync_api import sync_playwright

from pop53_pins import archive, private, require, sha


@contextmanager
def browser():
    with sync_playwright() as pw:
        b = pw.chromium.launch(headless=True, executable_path=os.environ.get("CHROMIUM", "/usr/bin/chromium"),
            args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
        try:
            yield b
        finally:
            b.close()


@contextmanager
def launch(b, path, digest, size=(1280,820)):
    files = archive(path, digest)
    with tempfile.TemporaryDirectory(dir=private()) as folder:
        root = Path(folder)
        for name, data in files.items():
            (root/name).write_bytes(data)
        server = subprocess.Popen([sys.executable, "-I", "-B", "serve.py", "--no-browser"], cwd=root,
                                  stdout=subprocess.PIPE, text=True)
        ctx = b.new_context(viewport=dict(zip(("width","height"), size)), service_workers="block",
                            device_scale_factor=1, accept_downloads=False)
        try:
            url = server.stdout.readline().strip()
            require(re.fullmatch(r"http://127\.0\.0\.1:[0-9]+/index\.html",url), "start local server")
            check = HTTPConnection("127.0.0.1", int(url.split(":")[-1].split("/")[0]), timeout=30)
            check.request("GET", "/index.html")
            witness = check.getresponse()
            require(witness.status == 200 and witness.read() == files["index.html"], "served bytes")
            check.close()
            pg = ctx.new_page()
            errors, requests, warnings = [], [], []
            pg.on("pageerror", lambda e: errors.append(str(e)[:400]))
            pg.on("console", lambda m:(errors if m.type == "error" else warnings).append(m.text[:300])
                  if m.type in ("error","warning") else None)
            pg.on("request", lambda req: requests.append(req.url))
            pg.on("requestfailed", lambda req: errors.append("failed request"))
            def route(r):
                if r.request.url == url:
                    r.continue_()
                else:
                    errors.append("unexpected request")
                    r.abort()
            ctx.route("**/*",route)
            response = pg.goto(url, wait_until="load",timeout=120000)
            require(response.status == 200 and response.url == url and
                    int(response.headers["content-length"]) == len(files["index.html"]), "page size")
            pg.wait_for_function("""()=>!!window.getMuscle04State || document.querySelector('#loading')
                .textContent.includes('не открылась')""", timeout=90000)
            require(pg.evaluate("!!window.getMuscle04State"), (errors,pg.locator("#loading").text_content()))
            ctx.set_offline(True)
            details = pg.evaluate("""() => {
                const gl=document.querySelector('#stage canvas').getContext('webgl2');
                const debug=gl.getExtension('WEBGL_debug_renderer_info');
                return {version:gl.getParameter(gl.VERSION),renderer:gl.getParameter(
                    debug?debug.UNMASKED_RENDERER_WEBGL:gl.RENDERER), contextLost:gl.isContextLost()};
            }""")
            require(not details["contextLost"],"lost context")
            yield pg, dict(chromium=b.version,webgl=details,consoleErrors=errors,warnings=warnings)
            require(requests == [url] and not errors, ("requests/errors", len(requests), errors))
            require(not pg.evaluate("document.querySelector('#stage canvas').getContext('webgl2').isContextLost()"),
                    "context lost")
        finally:
            ctx.close()
            server.terminate()
            server.wait(timeout=10)


if __name__ == "__main__":
    from pop53_pins import POP_ZIP
    with browser() as b, launch(b, os.environ['POP'],POP_ZIP) as (page, info):
        print(info)
        page.locator("#all").click()
        page.screenshot(path=private()/"baseline.png")
        print(page.evaluate("""()=>{const s=getMuscle04State();return [s.version,s.layers.length,s.triangles]}"""))
