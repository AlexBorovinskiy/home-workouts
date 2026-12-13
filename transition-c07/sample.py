"""Run from an empty extraction using Chromium and the archive's own index.html."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
import json
from pathlib import Path
import sys
import tempfile
import zipfile
from playwright.sync_api import sync_playwright

archive, output = map(Path, sys.argv[1:])
import hashlib
assert hashlib.sha256(archive.read_bytes()).hexdigest()=="b274da33a9a152c428e96026855df1bcf52172b8d04d547f4e100a14a96cc47b"
with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
    root = Path(tmp)
    with zipfile.ZipFile(archive) as z:
        z.extractall(root)
    server = ThreadingHTTPServer(("127.0.0.1",0),partial(SimpleHTTPRequestHandler,directory=root))
    Thread(target=server.serve_forever,daemon=True).start()
    origin = f"http://127.0.0.1:{server.server_port}/"
    browser = pw.chromium.launch(executable_path="/usr/bin/chromium",args=["--no-sandbox","--use-angle=swiftshader","--enable-unsafe-swiftshader"])
    # Temporary trace only. Skip rasterization, retain viewer tick, decompose/compose and world transforms.
    js=root/"viewer.js"
    js.write_text(js.read_text().replace("renderer.render(scene, camera)", "scene.updateMatrixWorld(true)"))
    page=browser.new_page()
    page.goto(origin+"index.html")
    page.wait_for_function("typeof getCtReplayState==='function'")
    page.evaluate("""() => {
      window.realRAF=window.requestAnimationFrame; window.realCancel=window.cancelAnimationFrame; window.testTime=0; window.callbacks=new Map(); let id=0;
      performance.now=()=>testTime*1000;
      window.requestAnimationFrame=f=>{callbacks.set(++id,f);return id};
      window.cancelAnimationFrame=id=>callbacks.delete(id);
      window.sample=t=>{testTime=t; const c=[...callbacks.values()]; callbacks.clear();
        for(const f of c) f(t*1000);return getCtReplayState()};
    }""")
    page.locator("#play").evaluate("b=>b.click()")
    times=page.evaluate("CT_REPLAY.frames.map(f=>f.t)")
    trace=[]
    for phase,k in [('down',132),('up',196)]:
        center=times[k]
        keys={t:i for i,t in enumerate(times) if abs(t-center)<=.060}
        grid={center+i*.005 for i in range(-12,13)}
        for j,t in enumerate(sorted(grid|keys.keys())):
            state=page.evaluate("t=>sample(t)",t)
            assert abs(state["playbackTime"]-t)<1e-14
            trace.append(dict(phase=phase,seq=j,key=keys.get(t),target=t,center=center,**state))
    (output/"dense.json").write_text(json.dumps(trace))
    browser.close()
    server.shutdown()
