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
    key=[101,102,103,104,131,132,133,195,196,197,224,225,226,227]
    probes={times[i] for i in key}
    for i in key:
        if i+1 in key: probes.add((times[i]+times[i+1])/2)
    trace=[]
    for t in sorted(probes|{i/20 for i in range(91)}):
        state=page.evaluate("t=>sample(t)",t)
        trace.append(dict(t=t,probe=t in probes,**state))
    (output/"trace.json").write_text(json.dumps(trace))
    browser.close()
    server.shutdown()
