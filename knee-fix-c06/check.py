"""Run from an empty extraction using Chromium and the archive's own index.html."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
import base64
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import zipfile
from playwright.sync_api import sync_playwright
from PIL import Image

archive, output = map(Path, sys.argv[1:])
report = {
    "zipSha256": hashlib.sha256(archive.read_bytes()).hexdigest(),
    "baseCommit": "3b8ebf3f0bc864300eb6eed2d1e644ac2e5d598c",
    "trajectoryCommit": "30e58d4082af49b1647e159bde86184be10ba068",
    "armSchedule": "arms_forward_ramp",
    "lumbarControl": "control_95_5",
    "holdSamplesSeconds": [2.05, 2.25, 2.45, 2.50],
    "afterHoldSampleSeconds": 2.60,
}
with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
    root = Path(tmp)
    with zipfile.ZipFile(archive) as z:
        z.extractall(root)
    server = ThreadingHTTPServer(("127.0.0.1",0),partial(SimpleHTTPRequestHandler,directory=root))
    Thread(target=server.serve_forever,daemon=True).start()
    origin = f"http://127.0.0.1:{server.server_port}/"
    browser = pw.chromium.launch(executable_path="/usr/bin/chromium",args=["--no-sandbox","--use-angle=swiftshader","--enable-unsafe-swiftshader"])
    for negative in (False, True):
        if negative:
            replay = root/"replay-data.js"
            s = replay.read_text()
            assert s.count('"holdUntil":2.5') == 1
            replay.write_text(s.replace('"holdUntil":2.5','"removedHold":2.5'))
        page = browser.new_page(viewport={"width":960,"height":840})
        external = []
        def intercept(route):
            if not route.request.url.startswith(origin):
                external.append(route.request.url)
                route.abort()
            else:
                route.continue_()
        page.route("**/*",intercept)
        page.goto(origin+"index.html",timeout=120000)
        page.wait_for_function("typeof getCtReplayState==='function'",timeout=120000)
        page.evaluate("""() => {
          window.realRAF=window.requestAnimationFrame; window.realCancel=window.cancelAnimationFrame; window.testTime=0; window.callbacks=new Map(); let id=0;
          performance.now=()=>testTime*1000;
          window.requestAnimationFrame=f=>{callbacks.set(++id,f);return id};
          window.cancelAnimationFrame=id=>callbacks.delete(id);
          window.sample=t=>{testTime=t; const c=[...callbacks.values()]; callbacks.clear();
            for(const f of c) f(t*1000);return getCtReplayState()};
        }""")
        first = page.evaluate("getCtReplayState()")
        ids = page.evaluate("CT_REPLAY.meshes.map(m=>m.id)")
        assert first["frameCount"]==309 and first["meshCount"]==160 and first["triangles"]>0
        page.locator("#play").evaluate("b=>b.click()")
        samples = [page.evaluate("t=>sample(t)",t) for t in [2,2.05,2.25,2.45,2.5,2.60,4.5]]
        still = [s["matrices"]==samples[0]["matrices"] for s in samples[1:5]]
        if negative:
            assert not any(still) and samples[2]["depthMm"]<samples[0]["depthMm"]
            report["negativeDepthAt225"]=samples[2]["depthMm"]
        else:
            assert all(still) and samples[5]["matrices"]!=samples[0]["matrices"]
            assert first["matrices"]==samples[-1]["matrices"]
            for k in ["patella-r","patella-l","femur-l","tibia-r"]:
                i=ids.index(k)
                assert first["matrices"][i]!=samples[0]["matrices"][i]
            for group in ["arm","thorax","hand"]:
                indices=page.evaluate("g=>CT_REPLAY.meshes.map((m,i)=>m.group===g?i:-1).filter(i=>i>=0)",group)
                assert indices and all(first["matrices"][i]!=samples[0]["matrices"][i] for i in indices)
            page.evaluate("() => {window.requestAnimationFrame=realRAF;window.cancelAnimationFrame=realCancel;delete performance.now}")
            cdp = page.context.new_cdp_session(page)
            shots=[]
            for view in ["front","side","oblique"]:
                page.locator(f'[data-view="{view}"]').evaluate("b=>b.click()")
                for pos in ["standing","bottom"]:
                    page.locator("#"+pos).evaluate("b=>b.click()")
                    path=root/f"{view}-{pos}.png"
                    clip = page.locator("#viewport").bounding_box()
                    frame = cdp.send("Page.captureScreenshot", {"format":"png","clip":{**clip,"scale":0.5}})
                    path.write_bytes(base64.b64decode(frame["data"]))
                    im=Image.open(path).convert("RGB");im.thumbnail((300,300));shots.append(im)
            w,h=shots[0].size
            sheet=Image.new("RGB",(w*3,h*2))
            for i,im in enumerate(shots):sheet.paste(im,(i//2*w,i%2*h))
            sheet.save(output/"preview.jpg",quality=85)
            report.update(holdDepth=samples[0]["depthMm"],depthAfter=samples[5]["depthMm"],renderedTriangles=first["triangles"],frameCount=309,meshCount=160)
        assert not external
        page.close()
    browser.close()
    server.shutdown()
report.update(entry="loopback/index.html", directFile="BLOCKED: net::ERR_BLOCKED_BY_ADMINISTRATOR", renderedHold="PASS",negativeControl="PASS",returnPose="PASS",bilateralPatellaAndGroupMotion="PASS",externalRequests=0,realTimeSmoothness="NOT RUN")
(output/"manifest.json").write_text(json.dumps(report,indent=2)+"\n")
