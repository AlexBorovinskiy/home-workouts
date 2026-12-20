"""Private offline candidate checks. Separate CPU seeks, software GL and two Play modes.

Run only on the exact source and its byte-verified display package. No platform
preview, upload, network service, screenshot files or live cadence claim.
"""
from __future__ import annotations

import argparse
import ast
import base64
from contextlib import contextmanager
import io
import json
from pathlib import Path
import tempfile
from zipfile import ZipFile

import numpy as np
from PIL import Image
from playwright.sync_api import sync_playwright

from build import HERE, components, verify
from seek2 import Seek2, require, sample_plan, sha


CONTROLLED_TIMES=(1000,1999,2000,2250,2500,2501,3500,4500)


def key_digest(poses,times):
    """Reference raw B rows. Match the browser's packed little-endian doubles."""
    keys=[key for _,stored,key,_ in times if stored]
    packed=poses[keys].swapaxes(-1,-2).astype("<f8",order="C")
    packed[packed==0.]=0. # signed zero can be lost when multiplying an identity matrix
    return sha(packed.tobytes())


# Adapt the controlled Play setup from the pinned input repository to allow
# its final callback to stop. Run ordinary real-time Play before this hook.
def clock_hook():
    script = (HERE.parent/"bs3soft"/"runtime_probe.py").read_text(encoding="utf-8")
    source, = (ast.literal_eval(node.value) for node in ast.parse(script).body
               if isinstance(node,ast.Assign) and getattr(node.targets[0],"id",None)=="CLOCK")
    need='if (!pending || !s.playing || s.playbackTime'
    require(source.count(need)==1,"clock driver mismatch")
    return source.replace(need,
        'if ((ms===4500 ? !!pending || s.playing : !pending || !s.playing) || s.playbackTime')


@contextmanager
def open_entry(browser,folder,name,size):
    ctx=browser.new_context(viewport=dict(width=size[0],height=size[1]),service_workers="block")
    allowed={(folder/p.name).as_uri() for p in folder.iterdir() if p.suffix==".js" or p.name==name}
    errors=[]
    def route(r):
        if r.request.method=="GET" and r.request.url in allowed:
            return r.continue_()
        errors.append("unexpected request")
        r.abort()
    ctx.route("**/*",route)
    try:
        p=ctx.new_page()
        p.set_default_timeout(180_000)
        p.on("pageerror",lambda e: errors.append(type(e).__name__))
        p.goto((folder/name).as_uri(),wait_until="load")
        p.wait_for_function("typeof window.getCtReplayState==='function'")
        require(not errors and p.locator("#error").is_hidden(),"viewer startup")
        gl=p.evaluate("""()=>{
          const c=document.querySelector('canvas'), gl=c.getContext('webgl2');
          const extension=gl.getExtension('WEBGL_debug_renderer_info');
          return !gl.isContextLost() && extension &&
            gl.getParameter(extension.UNMASKED_RENDERER_WEBGL);
        }""")
        require(gl and "swiftshader" in gl.lower(),"software GL expected")
        if name=="seek2.html":
            p.locator("#shoulder-other").click()
        require(p.locator("#shoulder-other").get_attribute("aria-pressed")=="true","wrong track")
        yield p,gl
        require(not errors and p.url==(folder/name).as_uri(),"script or network")
    finally:
        ctx.close()


def image(page,key):
    # Read in the same JavaScript task as the redraw, before default framebuffer discard.
    pixels=page.evaluate("""k=>{
        const f=document.getElementById('frame');
        f.value=String(k); f.dispatchEvent(new Event('input',{bubbles:true}));
        return document.querySelector('canvas').toDataURL('image/png').split(',')[1];
    }""",key)
    return np.asarray(Image.open(io.BytesIO(base64.b64decode(pixels))).convert("RGB"))


def software_pixels(p,reference):
    result={}
    for view in ("front","side","oblique"):
        p.locator(f'[data-view="{view}"]').click()
        for key in (0,285):
            if reference is None:
                result[(view,key)]=image(p,key)
                continue
            p.locator('#m05-off').click()
            off=image(p,key)
            require(np.array_equal(reference[view,key],off),"different whole-body reference pixels")
            p.locator('#m05-all').click()
            on=image(p,key)
            require(on.shape==off.shape and np.any(on!=off),"no rendered tissue")
            result[f"{view}/{key}"]=int(np.any(off!=on,axis=2).sum())
    return result


def play_summary(events):
    """Report what was actually observed. A missing phase stays visibly unobserved."""
    require(len(events)>=2 and events[0]==[0,0] and events[-1]==[4.5,570],"Play endpoints")
    times,keys=np.asarray(events,dtype=float).T
    require(np.isfinite(times).all() and np.all(np.diff(times)>=0) and
            np.all(np.diff(keys)>=0),"Play went backwards")
    hold=(times>=2) & (times<=2.5)
    require(np.all(keys[hold]==285),"Play left held pose")
    return dict(observedClockChanges=len(times)-1,
                descent=int(((times>0) & (times<2)).sum()),
                hold=int(hold.sum()),ascent=int(((times>2.5) & (times<4.5)).sum()),
                maxObservedStepMs=round(float(np.diff(times).max())*1000,1))


def ordinary_play(p,mode):
    """Observe trusted Play via the existing displayed clock. No tick or render overrides."""
    if mode!="reference":
        p.locator('#m05-whole').click()
        p.locator('#m05-'+mode).click()
    p.locator('[data-view="oblique"]').click()
    p.locator('#standing').click()
    p.evaluate("""()=>{
        const clock=document.getElementById('shoulder-clock');
        const first=getCtReplayState(), events=[[first.playbackTime,first.index]];
        const start=JSON.stringify(first.matrices);
        const native=[requestAnimationFrame,cancelAnimationFrame,performance.now];
        let held=null, stable=true, moved=false, valid=true;
        const observer=new MutationObserver(()=>{
          const s=getCtReplayState(), t=s.playbackTime;
          events.push([t,s.index]);
          valid=valid && s.meshCount===160 && s.frameCount===571 && s.matrices.length===160 &&
                s.drawCalls>0 && s.triangles>0 && clock.textContent===t.toFixed(6)+' с';
          if (t>0 && t<4.5 && !moved) moved=JSON.stringify(s.matrices)!==start;
          if (t>=2 && t<=2.5) {
            const pose=JSON.stringify(s.matrices);
            if (held===null) held=pose;
            stable=stable && pose===held;
          }
          if (t===4.5) window.m05PlayDone=true;
        });
        window.m05PlayDone=false;
        observer.observe(clock,{childList:true,characterData:true,subtree:true});
        window.m05PlayResult=()=>{
          observer.disconnect();
          const s=getCtReplayState();
          const returned=!s.playing && s.playbackTime===4.5 && JSON.stringify(s.matrices)===start;
          const untouched=native[0]===requestAnimationFrame && native[1]===cancelAnimationFrame &&
                          native[2]===performance.now;
          delete window.m05PlayDone;
          delete window.m05PlayResult;
          return {events,returned,untouched,valid,stable,moved};
        };
    }""")
    p.locator("#play").click()
    p.wait_for_function("window.m05PlayDone===true",polling=250)
    result=p.evaluate("window.m05PlayResult()")
    require(all(result[x] for x in ("valid","returned","untouched","stable")),"ordinary Play")
    stats=play_summary(result["events"])
    return dict(mode=mode,observedMotion=result["moved"],returnExact=True,
                holdEqualityObserved=stats["hold"]>=2,**stats)


def controlled_play(p,mode):
    if mode!="reference":
        p.locator('#m05-'+mode).click()
    p.locator('[data-view="oblique"]').click()
    p.locator('#standing').click()
    play=p.locator('#play')
    play.evaluate(clock_hook())
    play.click()
    observations=[]
    def record(t):
        state=p.evaluate("getCtReplayState()")
        require(state["playbackTime"]==t and state["playing"]==(t<4.5) and
                state["frameCount"]==571 and state["meshCount"]==160 and
                state["drawCalls"] and state["triangles"],"controlled Play")
        sample=[state[k] for k in ("playbackTime","index","depthMm","camera","activeView","matrices")]
        observations.append((sha(json.dumps(sample,allow_nan=False).encode()),
                            sha(json.dumps(sample[-1],allow_nan=False).encode())))
    record(0)
    for ms in CONTROLLED_TIMES:
        p.evaluate("ms=>{window.probeTick(ms)}",ms)
        record(ms/1000)
    hashes=[v[1] for v in observations]
    require(hashes[0]==hashes[-1] and hashes[0]!=hashes[3]
            and hashes[2]!=hashes[3]==hashes[4]==hashes[5]!=hashes[6],"hold, motion or return")
    return observations


def manual(p):
    p.locator('#m05-all').click()
    p.locator('[data-view="oblique"]').click()
    whole=image(p,285)
    p.locator('#m05-close').click()
    close=image(p,285)
    require(not np.array_equal(whole,close),"missing detail")
    p.locator("#m05-off").click()
    off=image(p,285)
    painted={}
    for key in ("VL","VM","VI"):
        p.locator("#m05-solo-"+key).click()
        pixels=image(p,285)
        painted[key]=int(np.any(pixels!=off,axis=2).sum())
        require(painted[key]>0,"missing isolated surface")
    p.locator("#m05-sides").click()
    require(p.locator("#m05-toggle-VI").get_attribute("aria-pressed")=="false","side selection")
    p.locator("#m05-all").click()
    require(np.array_equal(close,image(p,285)),"isolation drift")
    p.locator("#m05-whole").click()
    require(np.array_equal(whole,image(p,285)),"detail camera drift")
    p.locator("#hold-middle").click()
    require(p.evaluate("getCtReplayState().playbackTime") == 2.25,"middle")
    canvas=p.locator("canvas")
    canvas.scroll_into_view_if_needed()
    box=canvas.bounding_box()
    x,y=box["x"]+box["width"]*.5,box["y"]+box["height"]*.5
    p.mouse.move(x,y)
    p.mouse.down()
    p.mouse.move(x+37,y+9)
    p.mouse.up()
    before=p.evaluate("getCtReplayState()")
    require(before["activeView"] is None,"orbit")
    p.mouse.wheel(0,-90)
    p.wait_for_function("c=>getCtReplayState().camera.some((v,i)=>c[i]!==v)",arg=before["camera"])
    after=p.evaluate("getCtReplayState().camera")
    p.locator("#m05-off").click()
    p.locator("#m05-all").click()
    require(p.evaluate("getCtReplayState().camera")==after,"manual camera reset")
    p.locator("#shoulder-time").press("Home")
    require(p.evaluate("getCtReplayState().playbackTime")==0,"time seek")
    p.evaluate("""()=>{
      const play=document.getElementById('play');
      play.click(); if(!getCtReplayState().playing) throw Error('play');
      play.click(); if(getCtReplayState().playing) throw Error('pause');
    }""")
    return dict(detail=True,pixelChanges=painted,rotate=True,zoom=True,pause=True,timeSeek=True)


def run(args):
    source=Seek2(args.seek2)
    raw=args.candidate.read_bytes()
    receipt=verify(raw,source,components(source,args.registry))
    report=dict(sha256=receipt["sha256"],passes=[],ordinaryPlay=[],controlledTimesMs=[],
                independentQA=False)
    area=args.candidate.resolve().parent
    require(not any((p/".git"/"HEAD").is_file() or (p/".git").is_file() for p in [area,*area.parents]),
            "private folder only")
    size=(360,940) if args.narrow else (1100,900)
    report["viewport"]=size
    probe=(HERE/"probe.js").read_text(encoding="utf-8")
    with tempfile.TemporaryDirectory(dir=area) as d, sync_playwright() as pw:
        root=Path(d)
        with ZipFile(io.BytesIO(raw)) as archive:
            for name in archive.namelist():
                require(name==Path(name).name and name not in (".",".."),"member path")
                (root/name).write_bytes(archive.read(name))
        b=pw.chromium.launch(executable_path=args.chromium,args=["--use-angle=swiftshader",
            "--enable-unsafe-swiftshader","--disable-background-networking"])
        try:
            report["chromium"]=b.version
            for raster in ([False] if args.cpu_only else [False,True]):
                checks=[]
                times=sample_plan(source.frames,full=not raster)
                expected=key_digest(source.poses,times)
                for mode in ("reference","off","all"):
                    name="seek2.html" if mode=="reference" else "index.html"
                    with open_entry(b,root,name,size) as (p,gl):
                        report["renderer"]=gl
                        metrics=p.evaluate(probe,dict(clock=times,mode=mode,raster=raster))
                        require(metrics["keyCount"]==(7 if raster else 571),"key coverage")
                        require(metrics["nativeMatrixSha256"]==expected,"stored B matrices")
                        require(metrics["held"]==5,"hold coverage")
                        checks.append(metrics)
                        if raster:
                            if mode=="reference":
                                originals=software_pixels(p,None)
                            elif mode=="all":
                                report["pixels"]=software_pixels(p,originals)
                                report["manual"]=manual(p)
                            report["ordinaryPlay"].append(ordinary_play(p,mode))
                            motion=controlled_play(p,mode)
                            if mode=="reference":
                                reference_motion=motion
                            else:
                                require(motion==reference_motion,"different rendered Play states")
                require(len({c["observed"] for c in checks})==1,"skeleton or camera drift")
                report["passes"].append(dict(rasterized=raster,states=checks))
                if raster:
                    report["controlledTimesMs"]=[0,*CONTROLLED_TIMES]
        finally:
            b.close()
    return report


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    for key in ("seek2","registry","candidate"):
        cli.add_argument(key,type=Path)
    cli.add_argument("--chromium",default="/usr/bin/chromium")
    cli.add_argument("--narrow",action="store_true")
    cli.add_argument("--cpu-only",action="store_true",help="omit extra GL sweeps after viewer startup")
    print(json.dumps(run(cli.parse_args()),sort_keys=True))
