"""Local interactive smoke test. Only synthetic scenes and invalid selections, never B."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys
from time import monotonic

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent


def require(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def state(page):
    result = page.evaluate("previewState()")
    require(not result["failure"] and result["kind"] == "demo" and not result["opened"], "synthetic-only")
    d = result["display"]
    require(d["linked"] and d["canonicalWorld"] and d["floorMatched"] and
            d["time"] == result["time"], "shared-world")
    return result


def launch(chromium, folder, mode):
    with subprocess.Popen([sys.executable, "-IB", str(HERE/"run.py"), "--player", str(folder), mode],
                          stdout=subprocess.PIPE, text=True) as server:
        try:
            url = server.stdout.readline().strip()
            require(url.startswith("http://127.0.0.1:"), "localhost")
            page = chromium.new_page(viewport={"width": 1280, "height": 840})
            page.set_default_timeout(120_000)
            requests, errors = [], []
            page.on("request", lambda r: requests.append(r.url))
            page.on("pageerror", lambda e: errors.append("script"))
            page.on("console", lambda m: errors.append("console") if m.type == "error" else None)
            response = page.goto(url)
            require(response and response.ok, "page")
            page.locator("#pickDrive:enabled").wait_for()
            result = state(page)
            report = result["report"]
            require(report["seeks"] == 3447 and report["heldCount"] == 6 and
                    [g["times"] for g in report["groups"]] == [571, 570, 8] and
                    all(g["left"] == g["right"] == g["times"]*160 for g in report["groups"]) and
                    report["floorSamples"] == 1149 and report["seek2BKeys"] == 0, "live-audit")
            if mode == "--stock":
                require(response.body() == (folder/"preview.html").read_bytes(), "stock-bytes")
                require(report["computed"] == 45 and report["contexts"] == 115 and
                        result["display"]["untouched"] == 115, "stock-coverage")
                page.locator("#drive").set_input_files(folder/"legs45.profile")
                page.locator("#pickZip:enabled").wait_for()
                ready = page.evaluate("previewState()")
                require(ready["profile"] == "b42471e606dcbcd92d4ad8ba3df2599700cdd6b7d96a7eb0760ed7c9fecda4de"
                        and ready["keys"] == "91f6eb0f57c51ff8a5dd2eefb39196885ae7f3a0a486de55a51a84a791834e5e"
                        and not ready["opened"], "stock-profile")
            else:
                require("Синтетика" in page.locator("#mode").inner_text() and
                        page.locator("#pickZip").is_disabled(), "lab-label")
                require(report["scope"] == "synthetic" and report["computed"] == 87 and
                        report["contexts"] == 73 and report["returnCount"] == 1 and
                        all(g["prior"] == g["times"]*45 and g["context"] == g["times"]*73 and
                            g["thorax"] == g["times"]*37 and g["lumbar"] == g["times"]*5
                            for g in report["groups"]), "lab-coverage")
                interact(page)
                invalid(page, folder)
            require(not errors and requests == [url], "external-request-or-browser-error")
            page.close()
            return report
        finally:
            server.terminate()


def interact(page):
    def click(selector):
        page.locator(selector).click()
        return state(page)

    def pixels():
        area = page.locator("#port canvas").bounding_box()
        return [sha256(page.screenshot(clip={"x": area["x"]+x*area["width"], "y": area["y"]+70,
                                             "width": .4*area["width"], "height": area["height"]-74})).digest()
                for x in (.05, .55)]

    click('[data-t="2"]')
    for view in ("side", "front", "back", "oblique", "knee", "rKnee", "foot", "rFoot"):
        result = click(f'[data-view="{view}"]')
        d = result["display"]
        require(d["view"] == view and result["time"] == 2 and result["held"] and d["untouched"] == 73,
                "camera-time")
        if view in ("knee", "rKnee"):
            require(d["kneeInFrame"] and d["coverLit"], "knee")
        if view in ("foot", "rFoot"):
            slot = 32 if view == "foot" else 11
            page.locator(f'[data-slot="{slot}"]').hover()
            item = state(page)["display"]["inspection"]
            require(d["drawnFoot"] and item["slot"] == slot and item["accent"], "foot")
    click("#resetView")
    lit = pixels()
    dark = click("#highlight")["display"]
    unlit = pixels()
    require(dark["bodyLit"] == dark["highlighted"] == 0 and
            lit[0] == unlit[0] and lit[1] != unlit[1], "isolated-highlight")
    require(click("#highlight")["display"]["bodyLit"] == 42, "body-highlight")
    for on in (False, True):
        require(click("#floor")["display"]["grid"] is on, "grid")
    click("#about")
    require("проекцию par A" in page.locator("#guide").inner_text(), "guide")
    page.keyboard.press("Escape")
    for t in (4.5, 2.500001, 1.999999, 2.25, 2.499999, 2.000001, 2.55, 1.13, 3.37, 2.5, 0):
        page.locator("#time").fill(str(t))
        s = state(page)
        require(abs(s["time"]-t) < 1e-10 and not s["playing"] and
                s["held"] == (2 <= t <= 2.5), "scrub")
        if s["held"]:
            require(s["index"] == 285 and s["u"] == 0, "held-index")
        if t == 2.500001:
            require(s["index"] == 285 and 0 < s["u"] < 1, "exit-hold")
    require(click("#next")["index"] == 1 and click("#prev")["index"] == 0, "step")
    for speed in (.25, .5, 2, 1):
        require(click(f'[data-speed="{speed}"]')["speed"] == speed, "speed")
    click("#play")
    require(not click("#play")["playing"], "pause")
    click("#start")
    click("#play")
    seen, previous, deadline = set(), 0, monotonic()+90
    while monotonic() < deadline:
        s = state(page)
        t, d = s["time"], s["display"]
        require(t >= previous and s["speed"] == 1 and d["bodyLit"] == 42 and d["untouched"] == 73 and
                d["highlighted"] == 87 and d["drawnAll"] and d["leftDrawn"] == d["rightDrawn"] == 160,
                "play-sync")
        previous = t
        if 0 < s["u"] < 1:
            seen.add("mid")
        if 0 < t < 2:
            seen.add("down")
        if s["held"] and s["u"] == 0 and s["index"] == 285:
            seen.add("hold")
        if 2.5 < t < 4.5:
            seen.add("up")
        if t == 4.5 and not s["playing"]:
            require(s["index"] == 570 and page.locator("#phase").inner_text() == "Возврат", "return")
            break
        page.wait_for_timeout(20)
    else:
        raise RuntimeError("play-timeout")
    require(seen == {"down", "hold", "up", "mid"}, "play-phases")


def invalid(page, folder):
    # Structural negatives only. The invalid files are zero buffers, not exports.
    raw = (folder/"legs45.profile").read_bytes()
    drive = dict(name="legs45.profile", mimeType="application/octet-stream", buffer=raw)
    bad = lambda n: dict(name="bad.bin", mimeType="application/octet-stream", buffer=bytes(n))
    for entries, code in [([drive], "three-sources-required"),
                          ([drive, bad(234176), bad(234176)], "three-sources-required"),
                          ([drive, bad(234176), bad(2191786)], "source-identity")]:
        page.locator("#drive").set_input_files(entries)
        page.locator("#pickDrive:enabled").wait_for()
        result = page.evaluate("previewState()")
        require(result["failure"] == "profile" and result["reason"] == code and
                result["opened"] == 0 and not result["kind"] and not result["profile"] and
                page.locator("#pickZip").is_disabled(), "blocked-input")


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--player", type=Path, required=True)
    parser.add_argument("--chromium", default=shutil.which("chromium"))
    args = parser.parse_args()
    with sync_playwright() as runtime:
        chromium = runtime.chromium.launch(headless=True, executable_path=args.chromium)
        try:
            stock = launch(chromium, args.player, "--stock")
            lab = launch(chromium, args.player, "--lab")
            require(stock["keys"] == lab["legKeys"] and stock["samples"] == lab["legSamples"] and
                    stock["maxMinYDeltaMm"] == lab["maxMinYDeltaMm"] and stock["clock"] == lab["clock"],
                    "stock-lab-difference")
            print(json.dumps(dict(chromium=chromium.version, mode="synthetic", stock45=True, lab42=True,
                                  bodyKeys=lab["bodyKeys"], bodyAll=lab["bodyAll"], clock=lab["clock"],
                                  keys=lab["keys"], samples=lab["samples"], poses=lab["body"],
                                  ordinary1x=True, hold=True, scrub=True, sharedCamera=True, floor=True,
                                  floorUnchanged=True, rejectedSelections=3, seek2BKeys=0)))
        finally:
            chromium.close()


if __name__ == "__main__":
    main()
