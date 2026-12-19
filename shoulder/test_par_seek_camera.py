"""Private browser regression for par A/B. See PAR_SEEK_CAMERA.md. No image or pose output."""
import argparse
from contextlib import contextmanager
import io
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import zipfile

import numpy as np
from PIL import Image
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
import par_live as live
from par_seek_camera import COMPARISON, CANDIDATE, gate, need, sha, verify

SIZES = {"wide": (1100, 900), "narrow": (360, 940)}
SUITES = (*SIZES, "controls", "clock-A", "clock-B", "switch", "native")


def report(**fields):
    print(json.dumps(fields, ensure_ascii=False, sort_keys=True), flush=True)


@contextmanager
def opened(browser, raw, size):
    # As in par_live.run, serve only the comparison entry. Read directly from the pinned bytes.
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        folder = zipfile.Path(z)
        files = SimpleNamespace(iterdir=lambda: (x for x in folder.iterdir() if x.name != "viewer.js"))
        with live.loopback(files) as (host, expected, key):
            w, h = SIZES.get(size, SIZES["wide"])
            ctx = browser.new_context(viewport=dict(width=w, height=h), service_workers="block")
            errors, seen = [], set()

            def guard(route):
                req = route.request
                if req.method == "GET" and req.url in expected:
                    return route.continue_(headers={**req.headers, "X-Private-Check": key})
                errors.append("non-local or unlisted request")
                return route.abort()

            try:
                ctx.route("**/*", guard)
                p = ctx.new_page()
                p.set_default_timeout(150000)
                p.on("request", lambda r: seen.add(r.url))
                p.on("pageerror", lambda _: errors.append("page error"))
                url = host + "/index.html"
                r = p.goto(url, wait_until="load")
                need(r.status == 200 and r.body() == z.read("index.html") and p.url == url
                     and seen == expected and p.locator("#error").is_hidden(), "entry")
                gl = p.evaluate("""()=>{
                    const g=document.querySelector('canvas').getContext('webgl2');
                    const ext=g.getExtension('WEBGL_debug_renderer_info');
                    return ext && !g.isContextLost() && g.getParameter(ext.UNMASKED_RENDERER_WEBGL);
                }""")
                need(gl and not errors, "renderer")
                report(suite=size, chromium=browser.version, renderer=gl, resources=len(seen))
                yield p
                need(p.url == url and seen == expected and not errors, "request or script")
            finally:
                ctx.close()


def image_check(p):
    # Read the actual composited local viewport. Keep pixels in memory only.
    p.evaluate("()=>new Promise(ok=>requestAnimationFrame(()=>requestAnimationFrame(()=>ok(true))))")
    b = p.locator("canvas").screenshot()
    rgb = np.asarray(Image.open(io.BytesIO(b)).convert("RGB"))
    h, w, _ = rgb.shape
    # First bright central row, potentially including a badge on narrow screens.
    # Descriptive only. The comparison below uses the whole viewport and camera.
    strip = rgb[:, w//2-w//15:w//2+w//15]
    rows = np.where((strip[:, :, 0] > 86) & (strip[:, :, 2] > 123))[0]
    need(len(rows) > 0, "empty capture")
    return sha(rgb.tobytes()), int(rows.min())


def to_start(p, drag):
    slider = p.locator("#shoulder-time")
    if not drag:
        slider.press("Home")
        return
    slider.scroll_into_view_if_needed()
    x, y, left = slider.evaluate("""e=>{
        const b=e.getBoundingClientRect(), u=(+e.value - +e.min)/(+e.max - +e.min);
        return [b.x+8+u*(b.width-16), b.y+b.height/2, b.x];
    }""")
    p.mouse.move(x, y)
    p.mouse.down()
    p.mouse.move(left - 3, y)
    p.mouse.up()


def framing(p, tracks, fixed, size):
    css = p.locator("canvas").evaluate("c=>[c.clientWidth,c.clientHeight]")
    need((css[0] >= css[1]) == (size == "wide"), "viewport")
    p.locator(live.BUTTONS["B"]).click()
    for j, view in enumerate(("front", "side", "oblique")):
        preset = p.locator("[data-view=" + view + "]")
        preset.click()
        for k, which in enumerate(("B", "A")):
            start = live.observe(p, tracks, which, 0)
            ref, top = image_check(p)
            p.locator("#bottom").click()
            low = live.observe(p, tracks, which, 2)
            need(start["activeView"] == view and low["camera"] != start["camera"], "preset")
            drag = (j + k + (size == "narrow")) % 2 == 0
            to_start(p, drag)
            zero = live.observe(p, tracks, which, 0)
            got, top_at_zero = image_check(p)
            need(zero["activeView"] == view and zero["matrices"] == start["matrices"], "pose")
            need(zero["camera"] == (start if fixed else low)["camera"], "time-fit")
            need((got == ref) == fixed, "time-image")
            preset.click()
            reset = live.observe(p, tracks, which, 0)
            need(reset["camera"] == start["camera"] and image_check(p)[0] == ref, "view-reset")

            # A fractional seek and an explicit re-selection of the same view must agree.
            n = 2*j + k + (6 if size == "narrow" else 0)
            mm = (250, 310, 325, 425)[n % 4]
            phase = "descent" if n % 8 < 4 else "ascent"
            p.locator(f'[data-drop="{mm}"][data-phase="{phase}"]').click()
            t = p.evaluate("getCtReplayState().playbackTime")
            marker = live.observe(p, tracks, which, t)
            need((0 < t < 2 if phase == "descent" else 2.5 < t < 4.5)
                 and abs(marker["depthMm"] - mm) < 1e-8, "marker")
            marker_image = image_check(p)[0]
            preset.click()
            fitted = live.observe(p, tracks, which, t)
            need(marker["camera"] == (fitted if fixed else start)["camera"]
                 and (marker_image == image_check(p)[0]) == fixed, "marker-fit")
            p.locator("#frame").press("Home")
            key = live.observe(p, tracks, which, 0)
            need(key["camera"] == start["camera"] and image_check(p)[0] == ref, "key-reset")
            other = "A" if which == "B" else "B"
            p.locator(live.BUTTONS[other]).click()
            live.pair(key, live.observe(p, tracks, other, 0))
            report(case=size, canvas=css, track=which, view=view, control="drag" if drag else "Home",
                   timeMatchesStart=got == ref, topRows=[top, top_at_zero],
                   markerMm=mm, phase=phase, markerMatchesReset=marker["camera"] == fitted["camera"],
                   keyAndViewReset=True)


def native(p, tracks, fixed):
    # Real Play only. No clock injection or render hook. Samples are callback observations.
    failures = []
    for which in ("A", "B"):
        if which == "B":
            p.locator("#standing").click()
            p.locator(live.BUTTONS[which]).click()
            ref = live.observe(p, tracks, which, 0)
            p.locator("#bottom").click()
            low = live.observe(p, tracks, which, 2)
            to_start(p, False)
        start = live.observe(p, tracks, which, 0)
        if which == "B":
            need(start["camera"] == (ref if fixed else low)["camera"], "pre-play-seek")
        play = p.locator("#play")
        play.evaluate("""el=>{
          window.seekSamples = [];
          el.addEventListener("click",()=>{
            const initial=getCtReplayState().camera, first=performance.now();
            function sample(stamp){
              const s=getCtReplayState();
              window.seekSamples.push({t:s.playbackTime, key:s.index, playing:s.playing,
                elapsed:performance.now()-first, raf:stamp===undefined ? null : stamp-first,
                fixed:s.camera.every((x,i)=>x===initial[i])});
              if(s.playing) requestAnimationFrame(sample);
            }
            sample();
          },{once:true});
        }""")
        play.click()
        p.wait_for_function("()=>window.seekSamples.at(-1)?.playing===false", polling=120)
        samples = p.evaluate("window.seekSamples")
        end = live.observe(p, tracks, which, 4.5)
        ts = [q["t"] for q in samples]
        checks = dict(started=samples[0]["playing"] and ts[0] == 0, finished=ts[-1] == 4.5,
                      nondecreasing=ts == sorted(ts), fixed=all(q["fixed"] for q in samples),
                      returned=start["matrices"] == end["matrices"],
                      reset=play.inner_text() == "Воспроизвести")
        failures.extend(which + "/" + k for k, ok in checks.items() if not ok)
        report(native=which, afterTimeSeek=which == "B", observations=len(ts),
               holdObservations=sum(2 <= t <= 2.5 for t in ts),
               firstTimesS=ts[:10], finalS=ts[-1], checks=checks, firstEvents=samples[:3])
    need(not failures, "native/" + ",".join(failures))


def run(original, candidate, build, suites, chromium):
    old = gate.pinned(original, COMPARISON, "original")
    new = gate.pinned(candidate, CANDIDATE, "candidate")
    fixed = build == "candidate"
    report(build=build, verified=verify(old, new))
    raw = new if fixed else old
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        tracks = {k: live.src.unpack(z.read(f))["frames"]
                  for k, f in (("A", "replay-data.js"), ("B", "shoulder-replay.js"))}
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=chromium, args=[
            "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--disable-background-networking"])
        try:
            for suite in suites:
                with opened(browser, raw, suite) as page:
                    if suite in SIZES:
                        framing(page, tracks, fixed, suite)
                    elif suite == "controls":
                        report(controls=live.controls(page, tracks))
                    elif suite == "native":
                        native(page, tracks, fixed)
                    elif suite == "switch":
                        report(controlledSwitchS=live.mid_tick_switch(page, tracks))
                    else:
                        report(controlled=live.playback(page, tracks, suite[-1]))
                report(completed=suite, externalRequests=0)
        finally:
            browser.close()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    cli.add_argument("original", type=Path)
    cli.add_argument("candidate", type=Path)
    cli.add_argument("--build", choices=("original", "candidate"), required=True)
    cli.add_argument("--suite", nargs="+", choices=SUITES, default=SUITES)
    cli.add_argument("--chromium", default="/usr/bin/chromium")
    a = cli.parse_args()
    run(a.original, a.candidate, a.build, a.suite, a.chromium)
