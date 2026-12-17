"""Real Chromium, local comparison entry, controlled clock only. No images or poses saved."""
import argparse
from bisect import bisect_right
import json
from pathlib import Path
import sys
from types import SimpleNamespace

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
from par_coupled import COMPARISON as ZIP, SECOND, base, gate, ig, need, src
from check_interactive import clock_hook, installed, loopback

BUTTONS = {"A":"#shoulder-base", "B":"#shoulder-other"}

# Reconstruct the already-pinned viewer convention from the archive, independently
# of the active track, interval search and cached equality flags in the UI.
COMPARE = """({first,last,u}) => {
  const s=getCtReplayState();
  const pos=new THREE.Vector3(), pos2=new THREE.Vector3();
  const q=new THREE.Quaternion(), q2=new THREE.Quaternion();
  const scale=new THREE.Vector3(), scale2=new THREE.Vector3();
  const m=new THREE.Matrix4();
  const exact = s.matrices.length===160 && s.matrices.every((row,j)=>{
    let want=first[j];
    if(u && want.some((v,k)=>v!==last[j][k])){
      m.fromArray(want).decompose(pos,q,scale);
      m.fromArray(last[j]).decompose(pos2,q2,scale2);
      want=m.compose(pos.lerp(pos2,u),q.slerp(q2,u),scale.lerp(scale2,u)).elements;
    }
    return row.length===16 && row.every((v,k)=>v===want[k]);
  });
  const label=document.querySelector('#shoulder-current').textContent;
  const buttons=document.querySelectorAll('#shoulder-pair [aria-pressed=true]');
  const clock=document.querySelector('#shoulder-clock').textContent;
  return {...s,exact,label:buttons.length===1 && buttons[0].textContent===label && label[0],
          timeOK:clock===s.playbackTime.toFixed(6)+' с'};
}"""


def observe(page, tracks, which, t, playing=False):
    fs = tracks[which]
    i = bisect_right([f["t"] for f in fs], t)-1
    a, b = fs[i], fs[min(i+1,570)]
    start = a.get("holdUntil", a["t"])
    u = (t-start)/(b["t"]-start) if t > start else 0
    need(0 <= t <= 4.5 and 0 <= u < 1, "time-domain")
    s = page.evaluate(COMPARE, {"first":a["matrices"], "last":b["matrices"], "u":u})
    label = which+"/"+str(t)
    need(s["label"] == which and s["timeOK"] and s["playbackTime"] == t and s["playing"] == playing
         and (s["index"],s["bottomIndex"],s["frameCount"],s["meshCount"]) == (i,285,571,160),
         "selection/"+label)
    need(s["drawCalls"] > 0 and s["triangles"] > 0 and s["exact"], "world-matrix/"+label)
    return s


def pair(a,b):
    need(all(a[k] == b[k] for k in ("camera","activeView","playbackTime","index","depthMm")),
         "comparison-drift")
    x,y = a["matrices"], b["matrices"]
    need(all(x[j] == y[j] for j in ig.FROZEN), "protected-live")
    if 0.9 < a["playbackTime"] < 3.6:
        need(all(x[slots[0]] != y[slots[0]] for _,slots in ig.GROUPS), "ineffective-switch")


def controls(page, tracks):
    def snap(which, t):
        return observe(page, tracks, which, t)

    def switch(s, other):
        page.locator(BUTTONS[other]).click()
        v = snap(other, s["playbackTime"])
        pair(s, v)
        return v

    start = snap("A",0)
    need(start["activeView"] == "oblique", "default-camera")
    switch(start, "B")
    page.locator("#bottom").click()
    s = snap("B",2)
    page.locator("#hold-middle").click()
    held = snap("B",2.25)
    need(s["matrices"] == held["matrices"], "middle")
    switch(held, "A")
    page.locator("#frame").press("ArrowRight")
    snap("A", tracks["A"][286]["t"])
    page.locator("#standing").click()
    snap("A",0)
    cameras = []
    for view in ("front","side","oblique"):
        page.locator("[data-view="+view+"]").click()
        s = snap("A",0)
        need(s["activeView"] == view and s["camera"] not in cameras, "preset")
        cameras.append(s["camera"])
    box = page.locator("canvas").bounding_box()
    x, y = box["x"]+box["width"]/2, box["y"]+box["height"]/2
    page.mouse.move(x,y)
    page.mouse.down()
    page.mouse.move(x+45,y-10)
    page.mouse.up()
    rot = snap("A",0)
    need(rot["activeView"] is None and rot["camera"] != cameras[-1], "rotation")
    page.mouse.wheel(0,-85)
    page.wait_for_function("c=>getCtReplayState().camera.some((x,i)=>x!==c[i])",arg=rot["camera"])
    zoom = snap("A",0)
    need(zoom["camera"] != rot["camera"], "zoom")
    time = page.locator("#shoulder-time")
    time.click(position={"x":round(time.bounding_box()["width"]*.31),"y":8})
    t = page.evaluate("getCtReplayState().playbackTime")
    need(1 < t < 1.8 and t not in {f["t"] for f in tracks["A"]}, "scrub")
    drag = snap("A",t)
    need(drag["camera"] == zoom["camera"], "manual-camera")
    switch(drag,"B")
    marks = {}
    which = "B"
    for phase in ("descent","ascent"):
        marks[phase] = {}
        for mm in (250,310,325,425):
            page.locator(f'[data-drop="{mm}"][data-phase="{phase}"]').click()
            t = page.evaluate("getCtReplayState().playbackTime")
            a = snap(which,t)
            need((t < 2 if phase == "descent" else t > 2.5) and abs(a["depthMm"]-mm) < 1e-8
                 and a["camera"] == zoom["camera"], "depth-jump")
            which = "A" if which == "B" else "B"
            switch(a,which)
            marks[phase][mm] = t
        print(phase, "pairs checked", file=sys.stderr, flush=True)
    page.locator("#standing").click()
    switch(snap("B",0),"A")
    page.locator("[data-view=oblique]").click()
    need(snap("A",0)["camera"] == cameras[-1], "reset-view")
    return dict(drawCalls=start["drawCalls"], triangles=start["triangles"], depthTimesS=marks,
                presets=3, drag=True, zoom=True, timeScrub=True, keyStep=True,
                switchedAtHold=True, exactReset=True, equalProtectedAtSwitch=True)


def playback(page,tracks,which):
    if which == "B":
        page.locator(BUTTONS["B"]).click()
    start = observe(page,tracks,which,0)
    play = page.locator("#play")
    play.evaluate(clock_hook())
    play.click()
    initial = observe(page,tracks,which,0,True)
    exact = [0,143,284,285,286,427,570]
    holds = [2000,2001,2250,2499,2500]
    stamps = sorted({*(tracks[which][k]["t"]*1000 for k in exact), *holds, 1999, 2501})
    bottom = tracks[which][285]["matrices"]
    for ms in stamps:
        page.evaluate("ms=>{window.probeTick(ms)}", ms)
        s = observe(page,tracks,which,ms/1000,ms < 4500)
        need(s["activeView"] == "oblique" and s["camera"] == initial["camera"], "play-camera")
        need((s["matrices"] == bottom) == (ms in holds), "hold-or-edge")
    need(s["matrices"] == start["matrices"] and play.inner_text() == "Воспроизвести", "return")
    return dict(samples=len(stamps), exactKeys=exact, exactHoldMs=holds,
                distinctFromHoldMs=[1999,2501], fixedPlayCamera=True, returnedAtS=4.5, reset=True)


def mid_tick_switch(page,tracks):
    play = page.locator("#play")
    play.evaluate(clock_hook())
    play.click()
    page.evaluate("()=>{window.probeTick(1152)}")
    a = observe(page,tracks,"A",1.152,True)
    page.locator(BUTTONS["B"]).click()
    b = observe(page,tracks,"B",1.152)
    pair(a,b)
    need(play.inner_text() == "Воспроизвести", "switch-button")
    return b["playbackTime"]


def run(path, cache, chromium):
    raw = gate.pinned(path, ZIP, "comparison")
    with installed(raw,cache) as root:
        tracks = {}
        for which, name, key in (("A","replay-data.js",base.REPLAY),("B","shoulder-replay.js",SECOND)):
            tracks[which] = src.unpack(gate.pinned(root/name,key,which))["frames"]
        # viewer.js belongs exclusively to the byte-preserved base.html.
        active = SimpleNamespace(iterdir=lambda:(x for x in root.iterdir() if x.name != "viewer.js"))
        with loopback(active) as (origin,expected,token), sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=chromium,
                args=["--use-angle=swiftshader","--enable-unsafe-swiftshader"])
            ctx = browser.new_context(viewport={"width":1100,"height":900}, service_workers="block")
            errors, seen = [], set()
            try:
                def guard(route):
                    if route.request.url in expected and route.request.method == "GET":
                        return route.continue_(headers={**route.request.headers,"X-Private-Check":token})
                    errors.append("unexpected-request")
                    route.abort()
                ctx.route("**/*",guard)

                def opened():
                    seen.clear()
                    page = ctx.new_page()
                    page.on("request",lambda req:seen.add(req.url))
                    page.on("pageerror",lambda exc:errors.append("script"))
                    page.set_default_timeout(150000)
                    url = origin+"/index.html"
                    r = page.goto(url,wait_until="load")
                    need(r.status == 200 and r.body() == (root/"index.html").read_bytes()
                         and page.url == url and page.locator("#error").is_hidden()
                         and page.evaluate("typeof getCtReplayState==='function'")
                         and page.locator("#shoulder-other").is_enabled()
                         and not errors and seen == expected, "entry-or-resources")
                    return page

                page = opened()
                print("comparison loaded", file=sys.stderr, flush=True)
                renderer = page.evaluate("""()=>{
                  const gl=document.querySelector('canvas').getContext('webgl2');
                  const ext=gl.getExtension('WEBGL_debug_renderer_info');
                  return !gl.isContextLost() && ext && gl.getParameter(ext.UNMASKED_RENDERER_WEBGL);
                }""")
                need(renderer,"renderer")
                ui = controls(page,tracks)
                print("UI checked",file=sys.stderr,flush=True)
                result = {}
                for which in ("A","B"):
                    if which == "B":
                        page = opened()
                    result[which] = playback(page,tracks,which)
                    page.close()
                    print(which,"controlled cycle checked",file=sys.stderr,flush=True)
                page = opened()
                switch = mid_tick_switch(page,tracks)
                page.close()
                need(not errors, "unexpected-request-or-script")
                return dict(zipSha256=ZIP, entry="127.0.0.1/index.html", browser=browser.version,
                            renderer=renderer, resourcesPerLoad=len(expected), externalRequests=0,
                            controls=ui, controlledTicks=result, switchDuringTickS=switch)
            finally:
                ctx.close()
                browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    parser.add_argument("archive",type=Path)
    parser.add_argument("--cache",type=Path,help="optional verified private unpacked geometry directory")
    parser.add_argument("--chromium",default="/usr/bin/chromium")
    args = parser.parse_args()
    print(json.dumps(run(args.archive,args.cache,args.chromium),sort_keys=True))
