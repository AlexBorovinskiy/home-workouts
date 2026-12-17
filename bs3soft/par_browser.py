"""Offline desktop smoke for the exact par base. Native viewer, controlled tick times."""
import argparse
import io
import json
from pathlib import Path
import sys
import tempfile
import zipfile

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
import par_base as base
from par_base import ZIP, REPLAY, need, src
from check_interactive import clock_hook, loopback

SNAP = """i => {
  const s=getCtReplayState(), f=CT_REPLAY.frames[i];
  const exact=s.matrices.every((m,j)=>m.every((v,k)=>v===f.matrices[j][k]));
  return {exact,index:s.index,t:s.playbackTime,view:s.activeView,cam:s.camera,playing:s.playing,
          draws:s.drawCalls,triangles:s.triangles,meshes:s.meshCount,keys:s.frameCount,bottom:s.bottomIndex};
}"""


def controls(page):
    def key(i):
        s = page.evaluate(SNAP, i)
        need(s["exact"] and s["index"] == i and not s["playing"] and s["draws"] > 0
             and s["t"] == page.evaluate("i=>CT_REPLAY.frames[i].t", i), "seek/"+str(i))
        return s

    start = key(0)
    need((start["meshes"], start["keys"], start["bottom"], start["view"]) == (160,571,285,"oblique")
         and start["triangles"] > 0, "initial")
    page.locator("#bottom").click()
    key(285)
    page.locator("#frame").press("ArrowRight")
    key(286)
    page.locator("#standing").click()
    key(0)
    cameras = {}
    for view in ("front", "side", "oblique"):
        page.locator("[data-view="+view+"]").click()
        s = key(0)
        need(s["view"] == view and s["cam"] not in cameras.values(), "preset")
        cameras[view] = s["cam"]
    box = page.locator("canvas").bounding_box()
    x, y = box["x"]+box["width"]/2, box["y"]+box["height"]/2
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x+45, y-10)
    page.mouse.up()
    rot = key(0)
    need(rot["view"] is None and rot["cam"] != cameras["oblique"], "drag")
    page.mouse.wheel(0, -90)
    page.wait_for_function("c=>getCtReplayState().camera.some((x,i)=>x!==c[i])", arg=rot["cam"])
    need(key(0)["cam"] != rot["cam"], "zoom")
    page.locator("[data-view=oblique]").click()
    reset = key(0)
    need(reset["view"] == "oblique" and reset["cam"] == cameras["oblique"], "preset-reset")
    return dict(drawCalls=start["draws"], triangles=start["triangles"], presets=list(cameras),
                drag=True, wheel=True, exactReset=True, exactSeek=[0,285,286,0])


def playback(page, frames):
    play = page.locator("#play")
    play.evaluate(clock_hook())
    play.click()
    start = page.evaluate(SNAP, 0)
    need(start["playing"] and start["exact"] and start["view"] == "oblique", "controlled-start")
    exact = {frames[k]["t"]*1000:k for k in (0,143,284,285,286,427,570)}
    holds = (2000,2001,2250,2499,2500)
    stamps = sorted({*exact, *holds, 1999, 2501})
    for ms in stamps:
        page.evaluate("ms=>{window.probeTick(ms)}", ms)
        index = exact.get(ms, 285)
        s = page.evaluate(SNAP, index)
        need(s["t"] == ms/1000 and s["playing"] == (ms < 4500)
             and s["view"] == start["view"] and s["cam"] == start["cam"]
             and s["draws"] > 0 and s["triangles"] > 0, "playhead-or-camera/"+str(ms))
        if ms in (1999, 2501):
            need(not s["exact"] and s["index"] == (284 if ms == 1999 else 285), "edge-motion")
        else:
            need(s["index"] == index and s["exact"], "live-key-or-hold/"+str(ms))
    need(page.locator("#play").inner_text() == "Воспроизвести", "return-button")
    return dict(controlled=True, exactKeys=list(exact.values()), samples=len(stamps),
                exactHoldMs=holds, distinctFromHoldMs=[1999,2501], fixedPlayCamera=True,
                returnedAtS=4.5, buttonReset=True)


def run(path, chromium):
    raw = base.gate.pinned(path, ZIP, "archive")
    with tempfile.TemporaryDirectory(prefix="par-offline-") as tmp:
        root = Path(tmp)
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            names = {"index.html", "mvp-report.json", "THREE-MIT-LICENSE.txt", *src.SCRIPT_NAMES}
            need(set(z.namelist()) == names and len(z.namelist()) == len(names) == 19
                 and z.testzip() is None, "archive-entries")
            z.extractall(root)
        data = base.gate.pinned(root/"replay-data.js", REPLAY, "replay")
        frames = src.unpack(data)["frames"]
        seen, errors = set(), []
        with loopback(root) as (origin, expected, token), sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=chromium,
                    args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
            ctx = browser.new_context(viewport={"width": 1100, "height": 820},
                                      service_workers="block")
            try:
                def guard(route):
                    if route.request.url in expected and route.request.method == "GET":
                        return route.continue_(headers={**route.request.headers, "X-Private-Check": token})
                    errors.append("unexpected-request")
                    route.abort()
                ctx.route("**/*", guard)
                page = ctx.new_page()
                page.on("request", lambda req: seen.add(req.url))
                page.on("pageerror", lambda exc: errors.append("script"))
                page.set_default_timeout(150000)
                url = origin+"/index.html"
                response = page.goto(url, wait_until="load")
                need(response.status == 200 and response.body() == (root/"index.html").read_bytes()
                     and page.url == url and page.locator("#error").is_hidden()
                     and page.evaluate("typeof getCtReplayState==='function'")
                     and base.TITLE in page.title(), "offline-entry")
                print("loopback entry loaded", file=sys.stderr, flush=True)
                ui = controls(page)
                print("controls checked", file=sys.stderr, flush=True)
                timeline = playback(page, frames)
                gpu = page.evaluate("""() => {
                  const gl=document.querySelector('canvas').getContext('webgl2');
                  const ext=gl.getExtension('WEBGL_debug_renderer_info');
                  return !gl.isContextLost() && ext && gl.getParameter(ext.UNMASKED_RENDERER_WEBGL);
                }""")
                need(gpu and not errors and seen == expected, "backend-or-resources")
                return dict(zipSha256=ZIP, replaySha256=REPLAY, entry="127.0.0.1/index.html",
                            browser=browser.version, renderer=gpu, localResources=len(seen),
                            externalRequests=0, controls=ui, timeline=timeline)
            finally:
                ctx.close()
                browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--chromium", default="/usr/bin/chromium")
    args = parser.parse_args()
    print(json.dumps(run(args.archive, args.chromium), sort_keys=True))
