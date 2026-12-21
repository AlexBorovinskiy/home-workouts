"""Optional UI smoke test through preview.py --serve. Screenshots cover only the generated demo."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
OBJECT = "bdb796e4981658004197f34541ecdd5084b69aea"
QA160 = "551460469aca1265cd43e685ffcbd38c97522ae00744d65bd4ff5b318ac75542"


def require(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def state(page):
    return page.evaluate("window.getReplayState()")


def wait_ready(page, kind):
    page.wait_for_function("() => window.getReplayState && !getReplayState().busy", timeout=180_000)
    info = state(page)
    require(not info["failure"], "UI-" + str(info["failure"]))
    require(info["kind"] == kind and not info["registeredFK"], "source-label")
    require("не приёмка" in page.locator("#mode").inner_text(), "scope-label")
    require(page.locator(".engine").inner_text().endswith("Ждёт регистрации"), "engine-label")
    return info


def snapshot(page, info):
    with page.expect_download() as event:
        page.locator("#snapshot").click()
    raw = event.value.path().read_bytes()
    rows = json.loads(raw)
    require(len(rows) == info["meshes"], "snapshot-count")
    for slot, row in enumerate(rows):
        require(row["slot"] == slot and list(row) == [
            "indexHash", "nameHash", "positionHash", "slot", "triangles", "vertices"
        ], "snapshot-format")
    require(sum(r["triangles"] for r in rows) == info["renderedTriangles"], "render-count")
    require(raw == json.dumps(rows, sort_keys=True, separators=(",", ":")).encode(), "canonical")
    require(hashlib.sha256(raw).hexdigest() == info["digest"], "live-digest")
    if info["kind"] != "demo":
        require(info["digest"] == QA160 and len(rows) == 160, "QA160")
        require(sum(r["indexHash"] is not None for r in rows) == 60, "indexed-count")


def exercise(page, kind):
    info = wait_ready(page, kind)
    keys, bottom, count, triangles = {
        "demo": (33, 16, 88, 54784),
        "c05": (337, 168, 160, 4523166),
        "seek2": (571, 285, 160, 4523166)
    }[kind]
    require(info["keys"] == keys and info["bottom"] == bottom and info["end"] == 4.5, "clock")
    require(info["meshes"] == count and info["renderedTriangles"] == triangles, "draw")
    if kind == "demo":
        require(info["sourceMode"] == "synthetic" and info["sourceSha256"] is None, "synthetic")
    else:
        require(info["sourceMode"] == "recorded-world" and info["sourceSha256"] == {
            "c05": "30f58b971346b3e755d990900dded15d4df61f61bd72b5264e603cb5664a5e35",
            "seek2": "69deacda28a168d7d07e015e8d9882bb394ceaee33ac492a90e56aadc2840cae"
        }[kind], "source-identity")
        require(info["time"] == 0 and info["index"] == 0, "archive-start")
    page.locator("#bottom").click()
    s = state(page)
    require(s["index"] == bottom and s["held"] and s["u"] == 0 and
            s["time"] == (2.000168 if kind == "c05" else 2), "bottom")
    page.locator("#graph").click()
    s = state(page)
    require(2.2 < s["time"] < 2.3 and s["held"] and s["index"] == bottom and s["u"] == 0, "hold")
    page.locator("#next").click()
    s = state(page)
    require(s["time"] > 2.5 and s["index"] == bottom + 1 and not s["held"], "next")
    page.locator("#prev").click()
    require(state(page)["index"] == bottom, "prev")
    page.keyboard.press("End")
    s = state(page)
    require(s["index"] == keys - 1 and s["time"] == 4.5 and not s["playing"], "return")
    page.locator("#start").click()
    require(state(page)["time"] == 0, "restart")
    for view in ("front", "back", "side"):
        page.locator(f'[data-view="{view}"]').click()
        require(state(page)["view"] == view and state(page)["time"] == 0, "view")
    page.locator("#grid").click()
    require(not state(page)["grid"], "grid-off")
    page.locator("#grid").click()
    require(state(page)["grid"], "grid-on")
    page.locator('[data-view="oblique"]').click()
    page.locator("#speed").select_option(".25")
    page.locator("#play").click()
    page.wait_for_function("() => getReplayState().time > .05")
    page.locator("#play").click()
    s = state(page)
    require(not s["playing"] and s["speed"] == .25 and 0 < s["time"] < 4.5, "pause")
    page.locator("#speed").select_option("1")
    page.locator("#start").click()
    thumb = page.locator("#time")
    thumb.click(position={"x": thumb.bounding_box()["width"] * .75, "y": 10})
    require(3.2 < state(page)["time"] < 3.5 and not state(page)["playing"], "scrub")
    page.locator("#start").click()
    page.locator("#play").click()
    page.wait_for_function("() => !getReplayState().playing && getReplayState().time === 4.5")
    require(state(page)["index"] == keys - 1 and state(page)["speed"] == 1, "run-to-end")
    snapshot(page, info)
    print(json.dumps({"case": kind, "keys": keys, "meshes": count, "triangles": triangles,
                      "digest": info["digest"], "clock": info["clock"], "registeredFK": False}), flush=True)


def run(opts, url, tmp):
    with sync_playwright() as runtime:
        browser = runtime.chromium.launch(executable_path=opts.chromium, headless=True)
        print("Chromium", browser.version, flush=True)
        page = browser.new_page(viewport={"width": 1440, "height": 920})
        page.set_default_timeout(120_000)
        requests, faults = [], []
        page.on("request", lambda r: requests.append(r.url))
        page.on("pageerror", lambda e: faults.append("page-error"))
        page.on("console", lambda m: faults.append("console-error") if m.type == "error" else None)
        response = page.goto(url)
        require(response and response.status == 200, "load")
        built = tmp / "player.html"
        subprocess.run([sys.executable, "-I", "-B", "preview.py", "--html", str(built)],
                       cwd=HERE, check=True, stdout=subprocess.DEVNULL)
        require(response.body() == built.read_bytes(), "build-identity")
        demo = wait_ready(page, "demo")
        require(not faults, "demo-" + ",".join(faults))
        for width, height in [(1440, 920), (1024, 768), (768, 910), (390, 844), (320, 640)]:
            page.set_viewport_size({"width": width, "height": height})
            page.wait_for_function("() => document.querySelector('canvas').width === "
                                   "document.querySelector('#viewport').clientWidth")
            require(page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "horizontal-scroll")
            if opts.demo_screens and width in (1440, 390):
                out = opts.demo_screens / f"demo-{width}.png"
                with out.open("xb") as f:
                    f.write(page.screenshot(full_page=True))
        page.set_viewport_size({"width": 1100, "height": 768})
        exercise(page, "demo")
        with page.expect_file_chooser() as chooser:
            page.locator("#open").click()
        chooser.value.set_files({"name": "invalid.zip", "mimeType": "application/zip", "buffer": b"invalid"})
        page.wait_for_function("() => getReplayState().failure === 'archive-size'")
        s = state(page)
        require(s["kind"] == "demo" and s["digest"] == demo["digest"], "reject-preserve")
        page.locator("#dismiss").click()
        require(not state(page)["failure"], "dismiss")
        path = opts.seek2
        if opts.public_c05:
            path = tmp / "c05.zip"
            with path.open("xb") as f:
                subprocess.run(["git", "--no-lazy-fetch", "--no-replace-objects", "cat-file", "blob", OBJECT],
                               cwd=HERE, check=True, stdout=f, stderr=subprocess.DEVNULL)
        if path:
            require(path.is_file() and not path.is_symlink(), "input")
            with page.expect_file_chooser() as chooser:
                page.locator("#open").click()
            chooser.value.set_files(path.resolve())
            exercise(page, "c05" if opts.public_c05 else "seek2")
            page.locator("#toDemo").click()
            require(wait_ready(page, "demo")["digest"] == demo["digest"], "restore-demo")
        require(requests == [url], "unexpected-network-request")
        require(not faults, ",".join(faults))
        browser.close()
        print("UI OK · one loopback request · zero page or console errors")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chromium", default=shutil.which("chromium"))
    parser.add_argument("--demo-screens", type=Path, help="existing output directory, demo only")
    optional = parser.add_mutually_exclusive_group()
    optional.add_argument("--public-c05", action="store_true")
    optional.add_argument("--seek2", type=Path, help="authorized offline QA only")
    args = parser.parse_args()
    with subprocess.Popen([sys.executable, "-I", "-B", "preview.py", "--serve"], cwd=HERE,
                          stdout=subprocess.PIPE, text=True) as server:
        try:
            with tempfile.TemporaryDirectory() as folder:
                run(args, server.stdout.readline().strip(), Path(folder))
        except Exception as exc:
            # Keep browser diagnostics, paths and payloads out of QA reports.
            msg = str(exc) if type(exc) is RuntimeError else type(exc).__name__
            print("UI REJECT", msg, file=sys.stderr)
            sys.exit(1)
        finally:
            server.terminate()
