"""One local document, measured with real Chromium presentation events.
No injection, screenshots, changed browser flags, saved traces or target files.
"""
import argparse
import itertools
import json
import math
from pathlib import Path
import re
import runpy
import shutil
import sys

harness = runpy.run_path(str(Path(__file__).with_name("browser_test.py")))
launch, require = harness["launch"], harness["require"]
MODES = ("both", "record", "engine")
DRAWN = dict(both="160/160", record="160/0", engine="0/160")
CATEGORIES = ["devtools.timeline", "blink.user_timing", "disabled-by-default-devtools.timeline.frame"]
PREFIX = "pa160|"


def one(items, code):
    result = list(items)
    require(len(result) == 1, code)
    return result[0]


def decode(events, panel, passes):
    """Join by flow id, not by nearest timestamp. A previous presentation can
    occur during the next RAF callback. Do not count a submission as a display."""
    marks = sorted((e for e in events if e["name"].startswith(PREFIX)), key=lambda e:e["ts"])
    origin = one((m for m in marks if m["name"] == PREFIX+"start|0|1"), "start-mark")
    local = [e for e in events if (e["pid"], e["tid"]) == (origin["pid"], origin["tid"])]
    jobs = [e for e in local if e["name"] == "FireAnimationFrame" and e["ph"] == "X"]
    frames = [e for e in local if e["name"] == "AnimationFrame"]
    presented = [e for e in local if e["name"] == "AnimationFrame::Presentation"]
    draws = {e["args"]["frameSeqId"] for e in events if e["name"] == "DrawFrame" and
             e["pid"] == origin["pid"] and "frameSeqId" in e["args"]}
    require(marks[0] is origin and len(marks) > 1, "no-raf")
    updates = []
    used = set()
    for marker in marks[1:]:
        fields = marker["name"].split("|")
        allowed = ("record","engine") if panel is None else (panel,)
        require(len(fields) == 9 and fields[1] in allowed and fields[3] == "1", "mode-clock")
        t, pose, verify, submit = [float(fields[k]) for k in (2, 4, 5, 6)]
        calls, triangles = map(int, fields[-2:])
        require(calls == passes*161 and triangles > 0, "draw-calls")
        require(0 <= t <= 4.5 and (not updates or t > updates[-1]["time"]), "trajectory")
        fire = one((e for e in jobs if e["ts"] <= marker["ts"] <= e["ts"]+e["dur"]), "raf-marker")
        begin = max((e for e in frames if e["ph"] == "b" and e["ts"] <= fire["ts"]),
                    key=lambda e:e["ts"], default=None)
        require(begin is not None and "tdur" in fire, "no-frame-cpu")
        end = min((e["ts"] for e in frames if e["ph"] == "e" and e["id2"] == begin["id2"]
                   and e["ts"] >= begin["ts"]), default=0)
        require(end >= marker["ts"], "marker-outside-frame")
        start = one((e for e in frames if e["ph"] == "s" and e["ts"] == begin["ts"]), "start-flow")
        require(start["id"] not in used, "reused-flow")
        used.add(start["id"])
        finish = [e for e in frames if e["ph"] == "f" and e["id"] == start["id"]]
        elapsed = (fire["ts"]-origin["ts"])/1000
        data = dict(time=t, calls=calls, triangles=triangles, poseMs=pose, verifyMs=verify,
                    submitMs=submit, rafCpuMs=fire["tdur"]/1000, rafWallMs=fire["dur"]/1000,
                    startOffsetMs=t*1000-min(elapsed,4500))
        if panel is None:
            data.update(panel=fields[1], submittedMs=(marker["ts"]-origin["ts"])/1000)
        if finish:
            stamp = one(finish, "end-flow")["ts"]
            receipt = one((e for e in presented if e["ts"] == stamp and e["id2"] == begin["id2"]),
                          "presentation-event")
            seq = receipt["args"]["begin_frame_id"]["sequence_number"]
            require(seq in draws and stamp >= end, "presentation-draw")
            data.update(displayMs=(stamp-origin["ts"])/1000,
                        callbackToDisplayMs=(stamp-fire["ts"])/1000,
                        afterRafMs=(stamp-fire["ts"]-fire["dur"])/1000)
        updates.append(data)
    shown = [e for e in updates if "displayMs" in e]
    require(updates[-1]["time"] == 4.5 and shown and shown[-1] is updates[-1], "no-presented-return")
    require(all(a["displayMs"] < b["displayMs"] for a,b in zip(shown, shown[1:])), "order")
    return updates


def percentiles(values):
    """Linear quantiles over samples within each mode, including return."""
    values = sorted(values)
    def at(q):
        rank = (len(values)-1)*q
        lo, hi = math.floor(rank), math.ceil(rank)
        return round(values[lo]+(rank-lo)*(values[hi]-values[lo]), 3)
    return dict(p50=at(.50), p95=at(.95)) if values else None


def summarize(series):
    samples = [e for row in series for e in row]
    shown = [[e for e in row if "displayMs" in e] for row in series]
    screens = [e for row in shown for e in row]
    gaps = [b["displayMs"]-a["displayMs"] for row in shown for a,b in zip(row,row[1:])]
    held = [sum(2 <= e["time"] <= 2.5 for e in row) for row in shown]
    on_time = sum(any(2 <= e["time"] <= 2.5 and 2000 <= e["displayMs"] <= 2500
                      for e in row) for row in shown)
    report = dict(cycles=len(series), submitted=len(samples), presented=len(screens),
                  displayedPerCycle=[len(row) for row in shown],
                  holdPerCycle=held, missedHold=held.count(0), holdInWallWindow=on_time,
                  returns=len(shown), maxStartOffsetMs=round(max(abs(e["startOffsetMs"]) for e in samples),3),
                  calls=sorted(set(e["calls"] for e in samples)),
                  triangles=sorted(set(e["triangles"] for e in samples)),
                  gapMs=percentiles(gaps), finishMs=percentiles([row[-1]["displayMs"] for row in shown]))
    for field in ("poseMs","verifyMs","submitMs","rafCpuMs","rafWallMs"):
        report[field] = percentiles([e[field] for e in samples])
    for field in ("callbackToDisplayMs","afterRafMs"):
        report[field] = percentiles([e[field] for e in screens])
    return report


class View:
    def __init__(self, page):
        self.page = page
        self.app = page.locator("#app")
        self.canvas = page.locator("canvas")
        page.locator("#app[data-state=ready],#app[data-state=blocked]").wait_for(
            state="attached", timeout=120000)
        require(self.attr("state") == "ready" and self.attr("forecast") ==
                "ebaf06d8b47813d5c0f12026fd19bb894d897ae35b3f97169130a5877028d28d", "startup")
        self.software = self.info("software")
        self.validate("both", 0)
        self.size = [int(self.info(k)) for k in ("half","height")]

    def attr(self, key):
        return self.app.get_attribute("data-"+key)

    def info(self, key):
        return self.canvas.get_attribute("data-"+key)

    def tap(self, selector):
        box = self.page.locator(selector).bounding_box()
        require(box and box["width"] and box["height"], "button")
        self.page.mouse.click(box["x"]+box["width"]/2, box["y"]+box["height"]/2)

    def choose(self, mode):
        self.tap('button[data-panel="'+mode+'"]')

    def validate(self, mode, t, full=True):
        require(self.attr("state") == "ready" and self.attr("recorded-right") == "0" and
                self.attr("playing") == "false", "paused-state")
        require(self.attr("time") == self.info("time") and float(self.attr("time")) == t and
                self.attr("held") == str(2 <= t <= 2.5).lower(), "same-time")
        require(self.info("linked") == "true" and self.info("panel") == mode and
                self.page.locator('button[data-panel][aria-pressed=true]').get_attribute("data-panel")
                == mode, "mode")
        if full:
            require(self.info("drawn") == DRAWN[mode], "visible-slots")
        require(int(self.info("passes")) == (2 if mode=="both" else 1), "passes")


def series(page, repeats):
    view = View(page)
    require(view.attr("speed") == "1" and view.info("view") == "oblique", "default")
    browser = page.context.browser
    page.wait_for_timeout(5500)
    results = {k:[] for k in MODES}
    for block, modes in enumerate(list(itertools.permutations(MODES))*repeats):
        for mode in modes:
            if view.info("panel") != mode:
                view.choose(mode)
                view.validate(mode, float(view.attr("time")))
                # Let the switch itself settle before resetting to the first pose.
                page.wait_for_timeout(5500)
            view.tap("#reset")
            view.validate(mode, 0)
            require(view.info("grid") == "true" and view.info("colored") == "160" and
                    view.info("view") == "oblique" and view.info("zoom") == "1" and
                    view.size == [int(view.info(k)) for k in ("half","height")], "fixed-conditions")
            box = page.locator("#play").bounding_box()
            x,y = box["x"]+box["width"]/2,box["y"]+box["height"]/2
            page.mouse.move(x,y)
            page.wait_for_timeout(6000)
            browser.start_tracing(page=page, screenshots=False, categories=CATEGORIES)
            page.mouse.click(x,y)
            # No DOM polling during playback. Include the asynchronous presentation tail.
            page.wait_for_timeout(18000)
            trace = json.loads(browser.stop_tracing())["traceEvents"]
            view.validate(mode, 4.5)
            rows = decode(trace, mode, 2 if mode=="both" else 1)
            del trace
            results[mode].append(rows)
            print(json.dumps(dict(block=block+1, mode=mode, frames=rows)), flush=True)
    totals = {k:summarize(v) for k,v in results.items()}
    require(totals["both"]["triangles"] == [2*x for x in totals["record"]["triangles"]] and
            totals["record"]["triangles"] == totals["engine"]["triangles"], "geometry-work")
    return dict(study="par-A-window", viewport=[1440,924], halfViewport=view.size, dpr=1,
                renderer=view.software, speed=1, results=totals, seek2BKeys=0)


def controls(page, _):
    """Exercise the actual buttons, slider, orbit and transport outside the timed sample."""
    view = View(page)
    require(view.info("switches") is None, "initial-mode")

    def state():
        return ([view.attr(k) for k in ("time","fraction","held","index","playing","speed")],
                [view.info(k) for k in ("time","zoom","view","grid","colored","half","height")],
                view.canvas.bounding_box())

    def switch(panel, full=True):
        before = state()
        count = int(view.info("switches") or 0)
        require(panel != view.info("panel"), "not-a-switch")
        view.choose(panel)
        view.validate(panel, float(before[0][0]), full)
        require(state() == before and int(view.info("switches")) == count+1, "state-change")
        if full:
            each = 160+int(view.info("grid") == "true")
            require(int(view.info("calls")) == each*(2 if panel=="both" else 1), "visible-calls")

    def point(selector):
        box = page.locator(selector).bounding_box()
        return box["x"]+box["width"]/2, box["y"]+box["height"]/2

    switch("record")
    view.tap('[data-at="2.25"]')
    view.validate("record", 2.25)
    require(view.attr("index")=="285" and view.attr("fraction")=="0", "hold")
    switch("engine")
    view.tap("#prev")
    view.validate("engine", 2)
    switch("both")
    view.tap("#next")
    require(float(view.attr("time")) > 2.5 and view.attr("held")=="false", "hold-end")
    switch("record")
    view.tap('[data-view="side"]')
    view.tap("#grid")
    require(view.info("view")=="side" and view.info("grid")=="false", "side-view")
    switch("engine")
    view.tap("#tint")
    require(view.info("colored")=="0", "color-off")
    switch("both")
    view.tap("#grid")
    view.tap("#tint")
    view.tap("#home")
    for f, panel in ((.84,"engine"), (.18,"record"), (.5,"both"), (.66,"record")):
        box = page.locator("#scrub").bounding_box()
        page.mouse.click(box["x"]+f*box["width"], box["y"]+box["height"]/2)
        t = float(view.attr("time"))
        require((f==.5)==(2 <= t <= 2.5) and (f==.5 or float(view.attr("fraction"))>0),
                "free-seek")
        require((f<.4 and t<2) or f==.5 or (f>.6 and t>2.5), "seek-phase")
        switch(panel)
    view.tap("#in")
    x,y = point("canvas")
    page.mouse.move(x,y)
    page.mouse.down()
    page.mouse.move(x+70,y+32)
    page.mouse.up()
    require(view.info("view")=="custom" and float(view.info("zoom"))>1, "drag-zoom")
    switch("engine", False)
    switch("both", False)
    view.tap("#home")
    view.tap("#reset")
    switch("record")
    # A real in-flight switch. Use the existing quarter speed only here so that
    # a slow renderer has time to receive the pause click. Not a timing sample.
    page.locator("#speed").select_option(".25")
    play = point("#play")
    other = point('button[data-panel="engine"]')
    page.wait_for_timeout(3500)
    page.mouse.click(*play)
    page.wait_for_timeout(160)
    page.mouse.click(*other)
    # The running player draws the requested pass on its already scheduled RAF.
    page.locator("canvas[data-panel=engine]").wait_for(state="attached")
    require(view.info("panel")=="engine" and view.attr("playing")=="true", "live-switch")
    page.mouse.click(*play)
    t = float(view.attr("time"))
    require(0 < t < 4.5, "live-pause")
    view.validate("engine", t)
    switch("record")
    page.wait_for_timeout(180)
    view.validate("record", t)
    page.locator("#speed").select_option("1")
    # Also exercise an actual 1x Play with a switch before its return. This
    # mixed-mode cycle is never pooled into the three fixed-mode series.
    view.tap("#reset")
    view.validate("record", 0)
    page.wait_for_timeout(4500)
    # A DOM read after the second input may execute after playback has ended.
    # Require the actual click AND a presented nonterminal ENGINE frame in
    # this same continuous trace, with one start and no restart.
    browser = page.context.browser
    browser.start_tracing(page=page, screenshots=False, categories=CATEGORIES)
    page.mouse.click(*play)
    page.wait_for_timeout(100)
    page.mouse.click(*other)
    page.wait_for_timeout(16000)
    trace = json.loads(browser.stop_tracing())["traceEvents"]
    rows = decode(trace, None, 1)
    origin = one((e for e in trace if e["name"] == PREFIX+"start|0|1"), "mixed-start")
    clicks = sorted((e["ts"]-origin["ts"])/1000 for e in trace if e["name"]=="EventDispatch"
                    and e["pid"]==origin["pid"] and e["args"].get("data",{}).get("type")=="click")
    require(len(clicks)==2 and 0 < clicks[1] < 4500, "switch-click")
    require(all(e["panel"]==("record" if e["submittedMs"] < clicks[1] else "engine")
                for e in rows), "live-wiring")
    seen = [e for e in rows if "displayMs" in e and 0 < e["time"] < 4.5]
    require({e["panel"] for e in seen}=={"record","engine"}, "live-1x")
    first = next(e for e in seen if e["panel"]=="engine")
    view.validate("engine", 4.5)
    view.tap("#reset")
    switch("both")
    for width in (390, 320):
        page.set_viewport_size(dict(width=width,height=844))
        page.wait_for_timeout(500)
        view.tap('[data-at="2.25"]')
        for mode in ("record","engine","both"):
            button = page.locator('button[data-panel="'+mode+'"]')
            box = button.bounding_box()
            require(button.is_visible() and box["x"] >= 0 and box["x"]+box["width"] <= width+1,
                    "narrow-selector")
            switch(mode)
        view.validate("both", 2.25)
    return dict(study="par-A-controls", renderer=view.software, modeChanges=int(view.info("switches")),
                hold=True, release=True, seekDirections=True, grid=True, tint=True, orbitZoom=True,
                movingSwitchRates=[.25,1], clickMs=clicks[1], firstEngineTime=first["time"],
                switchToDisplayMs=first["displayMs"]-clicks[1],
                pause=True, returnChecked=True, widths=[1440,390,320],
                seek2BKeys=0)


def main():
    p = argparse.ArgumentParser(allow_abbrev=False)
    p.add_argument("--folder", type=Path, required=True)
    p.add_argument("--chromium", default=shutil.which("chromium"))
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--repeats", type=int, choices=(1,2), default=1)
    mode.add_argument("--controls", action="store_true")
    args = p.parse_args()
    require(args.chromium, "chromium")
    launch(args.folder, args.chromium, args.repeats, controls if args.controls else series)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        reason = str(exc) if type(exc) is RuntimeError and re.fullmatch("[a-z0-9-]+", str(exc)) else type(exc).__name__
        print("BLOCKED", reason, file=sys.stderr)
        sys.exit(1)
