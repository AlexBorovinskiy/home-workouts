"""Exercise the extracted release with stock headless Chromium via its local launcher.
No test page, JS injection, disabled browser protections or private URLs in reports.
"""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

from playwright.sync_api import sync_playwright


def require(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def check(page, output):
    loc = page.locator
    app = loc("#app")
    port = loc("canvas")
    wait = 120000
    loc("#app[data-state=ready], #app[data-state=blocked]").wait_for(state="attached", timeout=wait)
    require(app.get_attribute("data-state") == "ready", "startup")
    require(app.get_attribute("data-forecast") ==
            "ebaf06d8b47813d5c0f12026fd19bb894d897ae35b3f97169130a5877028d28d", "forecast")
    require("par A, контроль, не B, не физическая симуляция" in loc("header").inner_text(), "label")

    def attr(name):
        return app.get_attribute("data-"+name)

    def shot(name):
        if output:
            page.screenshot(path=str(output/(name+".png")), timeout=wait)

    def click(key):
        loc(key).click(timeout=wait)

    def state(t=None, view=None, whole=True):
        require(attr("state") == "ready" and attr("recorded-right") == "0", "state")
        require(attr("playing") == "false", "not-paused")
        pos = float(attr("time"))
        require(port.get_attribute("data-linked") == "true" and
                float(port.get_attribute("data-time")) == pos, "sync")
        if whole:
            require(port.get_attribute("data-drawn") == "160/160", "draw-count")
        if t is not None:
            require(abs(t-pos) < 1e-6, "time")
        if view:
            require(port.get_attribute("data-view") == view, "view")
        require(attr("held") == str(2 <= pos <= 2.5).lower(), "hold")
        return pos

    state(0, "oblique")
    require(attr("speed") == "1" and port.get_attribute("data-colored") == "160", "initial")
    shot("start")
    click('[data-at="2.25"]')
    state(2.25)
    require(attr("index") == "285" and attr("fraction") == "0", "bottom")
    shot("hold")
    click("#prev")
    state(2)
    click("#next")
    require(state() > 2.5, "release")
    click("#prev")
    state(2)
    click("#tint")
    require(port.get_attribute("data-colored") == "0", "palette-off")
    state(2)
    shot("matching")
    click("#tint")
    require(port.get_attribute("data-colored") == "160", "palette-on")
    for flag in ("false", "true"):
        click("#grid")
        require(port.get_attribute("data-grid") == flag, "grid")
    for view in ("front", "back", "side", "oblique"):
        click('[data-view="'+view+'"]')
        state(2, view)
        if view == "front":
            shot("front")
    click("#in")
    require(float(port.get_attribute("data-zoom")) > 1, "zoom")
    click("#out")
    box = port.bounding_box()
    x, y = box["x"] + box["width"]*.25, box["y"] + box["height"]*.5
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x+85, y+32)
    page.mouse.up()
    state(2, "custom", whole=False)
    click("#home")
    state(2, "oblique")
    require(float(port.get_attribute("data-zoom")) == 1, "home")
    click("#about")
    loc("dialog[open]").wait_for(state="visible")
    click(".close")
    loc("dialog").wait_for(state="hidden")
    # Use the actual range with pointer input. Exercise both sides of the hold.
    box = loc("#scrub").bounding_box()
    positions = []
    for fraction in (.80, .13, .50, .32):
        page.mouse.click(box["x"]+box["width"]*fraction, box["y"]+box["height"]/2)
        positions.append(state())
    require(positions[0] > 2.5 and 2 <= positions[2] <= 2.5 and
            0 < positions[1] < positions[3] < 2 and float(attr("fraction")) > 0, "scrub")
    click("#reset")
    state(0)
    loc("#speed").select_option(".25")
    # A second locator.click() waits two animation frames for actionability.
    # With large real meshes in software WebGL that can outlast the cycle.
    # Use the on-screen button's measured centre for two actual mouse clicks.
    button = loc("#play").bounding_box()
    x, y = button["x"]+button["width"]/2, button["y"]+button["height"]/2
    page.mouse.click(x, y)
    page.wait_for_timeout(160)
    page.mouse.click(x, y)
    at = state()
    require(0 < at < 4.5, "paused")
    page.wait_for_timeout(120)
    state(at)
    loc("#speed").select_option("1")
    click("#reset")
    state(0)
    # This is the unmodified RAF path with a real wall clock. No FPS gate.
    page.mouse.click(x, y)
    samples = []
    deadline = time.monotonic()+90
    while time.monotonic() < deadline:
        now = float(attr("time"))
        require(not samples or now >= samples[-1], "seek-during-play")
        if not samples or now != samples[-1]:
            samples.append(now)
        if now == 4.5 and attr("playing") == "false":
            break
        page.wait_for_timeout(40)
    state(4.5)
    require(attr("index") == "570" and attr("speed") == "1" and
            any(0 < q < 4.5 for q in samples), "playback")
    shot("returned")
    click("#reset")
    state(0)
    page.set_viewport_size({"width": 390, "height": 844})
    click('[data-at="2.25"]')
    state(2.25)
    shot("narrow")
    for key in ("#play", "#speed", "#about", "#tint", "#grid", "#scrub", "#home"):
        if loc(key).is_visible():
            b = loc(key).bounding_box()
            require(0 <= b["x"] and b["x"]+b["width"] <= 391, "narrow")
    return dict(roles=160, scenes=2, recordedRight=0, controlledHold=True, restart=True,
                seeks=len(positions), views=4, orbit=True, zoom=True, floor=True, tint=True,
                pause=True, ordinaryPlay1x=True, observedPlayTimes=len(samples),
                holdObservedDuringOrdinaryPlay=any(2 <= q <= 2.5 for q in samples),
                returnChecked=True, viewportWidths=[1440, 390], seek2BKeys=0)


def launch(folder, chromium, output, inspect=None):
    cmd = [sys.executable, "-I", "-B", "start.py", "--manual"]
    requests, errors = [], []
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=chromium, headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 924}, device_scale_factor=1)
        page.set_default_timeout(60000)
        process = subprocess.Popen(cmd, cwd=folder, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE, text=True, encoding="utf-8",
                                   env={**os.environ, "PYTHONUTF8": "1"})
        try:
            process.stdin.write("1\n")
            process.stdin.flush()
            url = ""
            for _ in range(5):
                line = process.stdout.readline().strip()
                if re.fullmatch(r"http://127\.0\.0\.1:\d+/[A-Za-z0-9_-]{43}", line):
                    url = line
                    break
            require(url, "launcher")
            page.on("request", lambda r: requests.append(r.url == url and r.method == "GET"))
            page.on("pageerror", lambda _: errors.append("page"))
            page.on("console", lambda msg: errors.append("console") if msg.type == "error" else None)
            response = page.goto(url, wait_until="load", timeout=120000)
            require(response.status == 200 and process.wait(timeout=20) == 0, "one-shot")
            result = (inspect or check)(page, output)
            require(requests == [True] and not errors, "requests-or-errors")
            print(json.dumps(dict(result, chromium=browser.version, localRequests=1, externalRequests=0)))
        finally:
            if process.poll() is None:
                process.terminate()
                process.wait()
            browser.close()


def main():
    p = argparse.ArgumentParser(allow_abbrev=False)
    p.add_argument("--folder", type=Path, required=True)
    p.add_argument("--chromium", default=shutil.which("chromium"))
    p.add_argument("--private-shots", type=Path)
    args = p.parse_args()
    require(args.chromium, "chromium")
    if args.private_shots:
        require(not any((d/".git"/"HEAD").is_file() or (d/".git").is_file()
                        for d in args.private_shots.resolve().parents), "outside-checkout")
        args.private_shots.mkdir(mode=0o700)
    launch(args.folder, args.chromium, args.private_shots)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        reason = str(exc) if type(exc) is RuntimeError and re.fullmatch("[a-z0-9-]+", str(exc)) else type(exc).__name__
        print("BLOCKED", reason, file=sys.stderr)
        sys.exit(1)
