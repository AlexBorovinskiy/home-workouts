"""Run from an empty extraction using Chromium and the archive's own index.html."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import zipfile
from playwright.sync_api import sync_playwright

full = sys.argv[3:] == ["--rotation-all"]
rigidity = full or sys.argv[3:] == ["--rotation-probes"]
exact_only = rigidity or sys.argv[3:] == ["--exact-only"]
if sys.argv[3:] and not exact_only:
    raise SystemExit("Unexpected arguments")
archive, output = map(Path, sys.argv[1:3])
if rigidity:
    from repro import ZIP, MANIFEST, HERE, pinned
    pinned(HERE / "manifest.json", MANIFEST)
    raw = pinned(archive, ZIP)
    import io
    archive = io.BytesIO(raw)
report = {
    "zipSha256": hashlib.sha256(raw if rigidity else archive.read_bytes()).hexdigest(),
    "baseCommit": "3b8ebf3f0bc864300eb6eed2d1e644ac2e5d598c",
    "trajectoryCommit": "37f43f8822f8504c379a03f24c4a7acb0d34f2b9",
    "armSchedule": "arms_forward_ramp",
    "lumbarControl": "candidate",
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
    for negative in ((False,) if exact_only else (False, True)):
        browser = pw.chromium.launch(executable_path="/usr/bin/chromium",args=["--no-sandbox","--use-angle=swiftshader","--enable-unsafe-swiftshader"])
        if negative:
            replay = root/"replay-data.js"
            s = replay.read_text()
            assert s.count('"holdUntil":2.5') == 1
            replay.write_text(s.replace('"holdUntil":2.5','"removedHold":2.5'))
        page = browser.new_page(viewport={"width":480,"height":480})
        external = []
        def intercept(route):
            if not route.request.url.startswith((origin,root.as_uri())):
                external.append(route.request.url)
                route.abort()
            else:
                route.continue_()
        page.route("**/*",intercept)
        try:
            page.goto((root/"index.html").as_uri(),timeout=240000)
            report["directFile"]="loaded"
        except Exception as e:
            report["directFile"]=str(e).splitlines()[0].split(" at ")[0]
            page.close()
            page = browser.new_page(viewport={"width":480,"height":480})
            page.route("**/*",intercept)
            page.goto(origin+"index.html",timeout=240000)
        page.wait_for_function("typeof getCtReplayState==='function'",timeout=240000)
        if not negative:
            page.locator("#play").evaluate("b=>b.click()")
            page.wait_for_function("!getCtReplayState().playing",timeout=240000)
            report["wallClockEnd"]=page.evaluate("getCtReplayState().playbackTime")
            assert report["wallClockEnd"]==4.5
            page.locator("#standing").evaluate("b=>b.click()")
        page.evaluate("""() => {
          window.realRAF=window.requestAnimationFrame; window.realCancel=window.cancelAnimationFrame; window.testTime=0; window.callbacks=new Map(); let id=0;
          performance.now=()=>testTime*1000;
          window.requestAnimationFrame=f=>{callbacks.set(++id,f);return id};
          window.cancelAnimationFrame=id=>callbacks.delete(id);
          window.sample=t=>{testTime=t; const c=[...callbacks.values()]; callbacks.clear();
            for(const f of c) f(t*1000);return getCtReplayState()};
        }""")
        print("clock",negative,report,flush=True)
        first = page.evaluate("getCtReplayState()")
        ids = page.evaluate("CT_REPLAY.meshes.map(m=>m.id)")
        assert first["frameCount"]==481 and first["meshCount"]==160 and first["triangles"]>0
        page.locator("#play").evaluate("b=>b.click()")
        print("sampling",flush=True)
        report['browser']=browser.version
        report['renderer']=page.evaluate("""()=>{let gl=document.querySelector('canvas').getContext('webgl2');return gl.getParameter(gl.getExtension('WEBGL_debug_renderer_info').UNMASKED_RENDERER_WEBGL)}""")
        report['entry']=page.url.split(':')[0]+' index.html'
        times=page.evaluate("CT_REPLAY.frames.map(f=>f.t)")
        probes={0,1.999,2,2.05,2.25,2.45,2.5,2.501,2.60,4.5}
        if not negative:
            for i in (115,116,117,239,241,363,364,365):
                probes.add(times[i])
            for i in (115,116,238,239,240,241,363,364):
                probes.add(((2.5 if i==240 else times[i])+times[i+1])/2)
        if rigidity:
            probes.update([.75,.755,.76,.765,.77,1.8,1.9,2.55,2.7,3.73,3.74,3.75])
            for i in (6,117,118,361,362,473):
                probes.add((times[i]+times[i+1])/2)
            for i in (6,116,363,473):
                probes.update((times[i],times[i+1]))
                for u in (.25,.75):
                    probes.add(times[i]+u*(times[i+1]-times[i]))
        if full:
            probes.update(((2.5 if i==240 else times[i])+times[i+1])/2 for i in range(480))
        samples={}
        for t in sorted(probes):
            s=page.evaluate("t=>sample(t)",t)
            assert abs(t-s['playbackTime'])<1e-12 and s['triangles']>0
            samples[t]=s
            print(t,s['depthMm'],flush=True)
        still=[samples[t]['matrices']==samples[2]['matrices'] for t in report['holdSamplesSeconds']]
        assert not external
        if negative:
            assert not any(still) and samples[2.25]['depthMm']<samples[2]['depthMm']
            report['ignoredHoldDepth225']=samples[2.25]['depthMm']
        else:
            assert all(still) and samples[2.501]['depthMm']<samples[2]['depthMm']
            assert first['matrices']==samples[4.5]['matrices']
            for group in ('arm','thorax','hand','spine'):
                ix=page.evaluate("g=>CT_REPLAY.meshes.map((m,i)=>m.group===g?i:-1).filter(i=>i>=0)",group)
                assert ix and all(first['matrices'][i]!=samples[2]['matrices'][i] for i in ix)
            report.update(holdDepth=samples[2]['depthMm'],depthAfter=samples[2.60]['depthMm'],drawCalls=first['drawCalls'],triangles=first['triangles'],meshCount=160,frameCount=481,externalRequests=0)
            (output/'real.json').write_text(json.dumps(list(samples.values())))
        (output/'browser.json').write_text(json.dumps(report,indent=2))
        browser.close()
    server.shutdown()
