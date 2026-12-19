"""Check private par seek1 and seek2 in local Chromium. No pixels or matrices leave the process."""
import argparse
from collections import Counter
import io
import json
from pathlib import Path
import sys
import zipfile

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
import par_seek_batch as batch
import test_par_seek_camera as qa
from par_seek_batch import gate, need, prev, sha

# Read actual Three scene completions and frame serials, without replacing renderer.render.
# For each trusted control event count only work inside its capture/bubble interval.
MONITOR = """()=>{
  const proto=THREE.Scene.prototype, original=proto.onAfterRender;
  let count=0, serial=null, camera=null;
  const actions=[];
  proto.onAfterRender=function(r,s,c){
    const ret=original.apply(this,arguments);
    if(s===this) {
      count++;
      serial=r.info.render.frame;
      camera=[c.matrixWorld,c.matrixWorldInverse,c.projectionMatrix,c.projectionMatrixInverse]
        .map(m=>m.toArray());
    }
    return ret;
  };
  const controls = [['input','#shoulder-time'],['click','[data-drop],#hold-middle']];
  for(const [event,selector] of controls){
    document.addEventListener(event,e=>{
      if (e.target.matches(selector)) actions.push({event,trusted:e.isTrusted,start:count});
    },{capture:true,passive:true});
    document.addEventListener(event,e=>{
      if (e.target.matches(selector)) actions.at(-1).renders=count-actions.at(-1).start;
    },{passive:true});
  }
  window.readSeekTest=()=>({camera,count,serial,actions:actions.splice(0)});
}"""


def evidence(p, tracks, size, version):
    """Read the state after each real UI operation. Keep only fingerprints for comparison."""
    qa.image_check(p)
    p.evaluate(MONITOR)
    rows = {}
    counts = []
    previous = None
    track = "B"

    def shot(label, target=None, source=None, playing=False):
        nonlocal previous
        t = p.evaluate("getCtReplayState().playbackTime") if target is None else target
        s = qa.live.observe(p, tracks, track, t, playing)
        image, _ = qa.image_check(p)
        obs = p.evaluate("readSeekTest()")
        need(obs["camera"] is not None and obs["count"] > 0 and label not in rows, label)
        n = obs["count"] - (previous["count"] if previous else 0)
        if previous:
            need(n == obs["serial"] - previous["serial"], "three-frame-count/" + label)
        previous = obs
        events = obs["actions"]
        if source:
            need(len(events) == 1 and events[0]["event"] == source and events[0]["trusted"]
                 and n == events[0]["renders"], "event/" + label)
            if s["activeView"]:
                need(n == 1 if version == "seek2" else 1 <= n <= 3, "preset-count/" + label)
            else:
                need(n == 1, "manual-count/" + label)
            counts.append(("preset" if s["activeView"] else "manual", source, n))
        else:
            need(not events, "unexpected-seek/" + label)
        data = json.dumps([s, obs["camera"]], sort_keys=True, allow_nan=False).encode()
        rows[label] = (sha(data), image, None if source and s["activeView"] else n)
        return s, image

    def switch(label, start):
        nonlocal track
        track = "A" if track == "B" else "B"
        p.locator(qa.live.BUTTONS[track]).click()
        end, _ = shot(label, start["playbackTime"])
        qa.live.pair(start, end)
        return end

    def mark(label, mm, phase):
        p.locator(f'[data-drop="{mm}"][data-phase="{phase}"]').click()
        s, _ = shot(label, source="click")
        need(abs(s["depthMm"]-mm) < 1e-8 and
             (s["playbackTime"] < 2 if phase == "descent" else s["playbackTime"] > 2.5), label)
        return s

    p.locator(qa.live.BUTTONS[track]).click()
    shot("start-B", 0)
    for j, view in enumerate(("front", "side", "oblique")):
        p.locator(f"[data-view={view}]").click()
        before, ref = shot(view + "-standing-B", 0)
        need(before["activeView"] == view, "preset")
        for k, which in enumerate(("B", "A")):
            need(track == which, "track")
            name = view + "-" + track
            i = 2*j + k + (6 if size == "narrow" else 0)
            if track == "A":
                mark(name + "-depth", (250, 310, 325, 425)[i % 4],
                     "descent" if i % 8 < 4 else "ascent")
            p.locator("#bottom").click()
            low, low_image = shot(name + "-bottom", 2)
            need(low["camera"] != before["camera"], "bottom")
            if j == 2:
                p.locator("#hold-middle").click()
                hold, still = shot(name + "-hold", 2.25, "click")
                need(still == low_image and hold["matrices"] == low["matrices"], "hold")
            drag = (j + k + (size == "narrow")) % 2 == 0
            qa.to_start(p, drag)
            zero, im = shot(name + "-zero", 0, "input")
            need(zero["activeView"] == view and zero["camera"] == before["camera"], "time-fit")
            if which == "B":
                need(im == ref and zero["matrices"] == before["matrices"], "crop-B")
                pose = mark(name + "-depth", (250, 310, 325, 425)[i % 4],
                            "descent" if i % 8 < 4 else "ascent")
                switch(name + "-pair", pose)
            else:
                p.locator("#standing").click()
                reset, key_image = shot(name + "-stand-confirm", 0)
                need(im == key_image and zero == reset, "crop-A")
                switch(name + "-pair", zero)
            qa.report(version=version, size=size, track=which, view=view,
                      input="drag" if drag else "Home", matchedStanding=True)

    if size == "wide":
        # Manual controls after repeated automatic seeks. Verify that the listener is still live.
        box = p.locator("canvas").bounding_box()
        x, y = box["x"] + box["width"]/2, box["y"] + box["height"]/2
        p.mouse.move(x, y)
        p.mouse.down()
        p.mouse.move(x+34, y-8)
        p.mouse.up()
        orbit, _ = shot("orbit", 0)
        need(orbit["activeView"] is None and orbit["camera"] != zero["camera"], "manual-orbit")
        p.mouse.wheel(0, -85)
        p.wait_for_function("c=>getCtReplayState().camera.some((x,i)=>x!==c[i])", arg=orbit["camera"])
        zoom, _ = shot("zoom", 0)
        s = mark("manual-depth", 310, "ascent")
        a = switch("manual-A", s)
        qa.to_start(p, True)
        t, _ = shot("manual-zero", 0, "input")
        p.locator("#frame").press("ArrowRight")
        step, _ = shot("key-step", tracks["A"][1]["t"])
        p.locator("#frame").press("Home")
        key, _ = shot("key-reset", 0)
        need(all(q["camera"] == zoom["camera"] and q["activeView"] is None
                 for q in (s, a, t, step, key)), "manual-camera")
        p.locator("[data-view=oblique]").click()
        auto, _ = shot("preset-restored", 0)
        need(auto == zero, "preset-restored")
        # The existing controlled tick driver is separate from both native input and timing.
        play = p.locator("#play")
        play.evaluate(qa.live.clock_hook())
        play.click()
        initial, _ = shot("play-start", 0, playing=True)
        for ms in (1999, 2000, 2250, 2500, 2501, 4500):
            p.evaluate("ms=>{window.probeTick(ms)}", ms)
            item, _ = shot(f"tick-{ms}", ms/1000, playing=ms != 4500)
            need(item["camera"] == initial["camera"] and
                 (item["matrices"] == tracks["A"][285]["matrices"]) == (2000 <= ms <= 2500), "tick")
        need(item["matrices"] == auto["matrices"] and play.inner_text() == "Воспроизвести", "return")
    qa.report(version=version, size=size, states=len(rows),
              observed={f"{mode}-{event}-{n}": v for (mode, event, n), v in Counter(counts).items()})
    return rows, counts


def negative(p, tracks):
    p.locator(qa.live.BUTTONS["B"]).click()
    p.locator("[data-view=front]").click()
    start = qa.live.observe(p, tracks, "B", 0)
    ref, top = qa.image_check(p)
    p.locator("#bottom").click()
    low = qa.live.observe(p, tracks, "B", 2)
    qa.to_start(p, True)
    zero = qa.live.observe(p, tracks, "B", 0)
    got, end = qa.image_check(p)
    need(start["camera"] != low["camera"] == zero["camera"] and got != ref and
         zero["matrices"] == start["matrices"], "original-stale-camera")
    qa.report(version="original", staleCamera=True, firstBrightRows=[top, end])


def run(args):
    original = gate.pinned(args.original, prev.COMPARISON, "original")
    seek1 = gate.pinned(args.seek1, prev.CANDIDATE, "seek1")
    seek2 = gate.pinned(args.seek2, batch.CANDIDATE, "seek2")
    prev.verify(original, seek1)
    batch.verify(seek1, seek2)
    with zipfile.ZipFile(io.BytesIO(seek1)) as z:
        tracks = {k: qa.live.src.unpack(z.read(f))["frames"]
                  for k, f in (("A", "replay-data.js"), ("B", "shoulder-replay.js"))}
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=args.chromium, args=[
            "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--disable-background-networking"])
        try:
            for size in args.suite:
                if size == "negative":
                    with qa.opened(browser, original, "wide") as p:
                        negative(p, tracks)
                    continue
                with qa.opened(browser, seek1, size) as p:
                    source, c1 = evidence(p, tracks, size, "seek1")
                with qa.opened(browser, seek2, size) as p:
                    result, c2 = evidence(p, tracks, size, "seek2")
                need(source.keys() == result.keys(), "coverage")
                for key, (state, image, count) in source.items():
                    need(state == result[key][0], "world-or-camera/" + key)
                    need(image == result[key][1], "pixels/" + key)
                    need(count == result[key][2], "other-frame-count/" + key)
                need(len(c1) == len(c2) and all(x[:2] == y[:2] for x, y in zip(c1, c2))
                     and sum(r[2] for r in c1) > sum(r[2] for r in c2), "no-reduction")
                qa.report(size=size, matchingStatesAndImages=len(source), matchingOtherCounts=True)
        finally:
            browser.close()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    for role in ("original", "seek1", "seek2"):
        cli.add_argument(role, type=Path)
    cli.add_argument("--suite", nargs="+", choices=("negative", *qa.SIZES), default=("negative", *qa.SIZES))
    cli.add_argument("--chromium", default="/usr/bin/chromium")
    run(cli.parse_args())
