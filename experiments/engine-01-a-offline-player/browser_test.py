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
    require("регистрация всего тела не подтверждена" in page.locator("footer").inner_text(), "scope")
    require(info["comparisonReady"] and info["paired"] == info["kneeReady"] and
            info["pelvisReady"] == (kind != "demo"), "default-mode")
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


def verify_pair(page, exact):
    s = state(page)
    r = s["comparison"]
    require(s["paired"] and s["comparisonReady"] and not s["failure"] and s["sameCamera"], "shared-render")
    require(r and all(r[k] == s[k] for k in ("time", "index", "held", "u")), "shared-clock")
    weld, knee = s["kind"] != "demo", s["kneeReady"]
    count = 2 * weld + int(knee and exact)
    require(r["engineCount"] == count and r["bodyCount"] == count - int(weld)
            and r["sourceCount"] == s["meshes"] - 2 * weld - int(knee), "scope-count")
    require(page.locator("#coverage").inner_text() == f'{count} из {s["meshes"]}', "coverage")
    require("исходная запись" in page.locator("#context").inner_text(), "context-label")
    require(page.locator("#pelvisInfo").is_visible() == weld and
            page.locator("#kneeInfo").is_visible() == knee, "coverage-labels")
    require(s["childDrawn"] == (knee and exact) and
            page.locator("#gap").is_visible() == (knee and not exact), "child-draw")
    if weld:
        w = r["pelvis"]
        sampling = "key" if exact else "hold" if s["held"] else "interpolated"
        require(s["pelvisDrawn"] == 3 and w["method"] == "composeMatrixPose" and w["external"] == 107
                and w["body"] == "pelvis" and w["sampling"] == sampling, "pelvis-draw")
        require([x["slot"] for x in w["errors"]] == [127, 128] and
                all(x["rotationMaxAbs"] < 1e-6 and x["translationMm"] < .01 for x in w["errors"]),
                "pelvis-diagnostic")
        label = page.locator("#pelvisInfo").inner_text()
        status = {"key": "Ключ", "hold": "Удержание", "interpolated": "Между ключами"}
        require(page.locator("#pelvisStatus").inner_text() == status[sampling] and
                all(text in label for text in ["107", "Внешняя запись", "127 · слева", "128 · справа",
                "без клинической проверки", "Корень не задан"]) and label.count(" мм") == 2,
                "pelvis-provenance")
    else:
        require(not s["pelvisDrawn"] and r["pelvis"] is None, "demo-scope")
    if not knee:
        require(r["knee"] is None and s["comparisonTriangles"] == s["renderedTriangles"], "weld-only")
        return s
    require((r["parent"], r["child"]) == ((74, 80) if s["kind"] == "demo" else (19, 0)), "pair-ids")
    if exact:
        require(r["method"] == "composeMatrixPose" and r["maxAbs"] is not None and
                s["comparisonTriangles"] == s["renderedTriangles"], "engine-render")
        if s["kind"] == "demo":
            require(r["maxAbs"] < 1e-12, "demo-delta")
    else:
        require(r["method"] is None and r["maxAbs"] is None and r["translationMm"] is None and
                0 < s["comparisonTriangles"] < s["renderedTriangles"], "no-fallback")
    return s


def play_after_scrub(page):
    # Keep the actual controls, WebGL and pose calculation. Only the browser clock
    # is stepped here, after the ordinary real-time run for this scene.
    page.clock.install(time="2026-01-01T00:00:00Z")
    page.clock.pause_at("2026-01-01T00:01:00Z")
    page.locator("#bottom").click()
    bottom = verify_pair(page, True)
    page.locator("#next").click()
    following = verify_pair(page, True)
    play = page.locator("#play")
    for rate in (".25", ".5", "1"):
        page.locator("#speed").select_option(rate)
        if rate == ".5":
            page.locator("#graph").click()
        else:
            page.locator("#time").fill("2.25")
        gap = verify_pair(page, False)
        require(not gap["playing"] and gap["held"] and 2.2 < gap["time"] < 2.3, "paused-gap")
        require(rate == ".5" or gap["time"] == 2.25, "exact-scrub")
        play.click()
        live = state(page)
        require(live["playing"] and live["time"] == bottom["time"] and live["held"]
                and live["comparison"]["knee"]["method"] == "composeMatrixPose"
                and live["childDrawn"], "play-left-engine-gap")
        verify_pair(page, True)
        page.clock.run_for(32)
        require(verify_pair(page, True)["time"] == bottom["time"], "first-hold-frame")
        play.click()
        page.clock.run_for(500)
        paused = verify_pair(page, True)
        require(not paused["playing"] and paused["time"] == bottom["time"], "pause-at-key")
        play.click()
        # Crossing from the scrubbed instant, not from the displayed hold key.
        crossing = int(1000 * (following["time"] - gap["time"]) / float(rate))
        page.clock.run_for(crossing - 64)  # 32 ms already played, leave 32 ms before the key.
        require(verify_pair(page, True)["time"] == bottom["time"], "early-next-key")
        # The next two producer keys are less than 30 ms apart. Observe the first
        # change one callback at a time, allowing for the phase of the paused RAF.
        for _ in range(5):
            page.clock.run_for(16)
            if state(page)["time"] != bottom["time"]:
                break
        require(verify_pair(page, True)["time"] == following["time"], "transport-reset")
        play.click()

    # Also enter comparison from an interpolated source pose outside the hold.
    page.locator("#solo").click()
    thumb = page.locator("#time")
    thumb.click(position={"x": thumb.bounding_box()["width"] * .75, "y": 10})
    scrub = state(page)
    play.click()
    page.clock.run_for(48)
    solo = state(page)
    require(solo["playing"] and not solo["paired"] and not solo["held"] and 0 < solo["u"] < 1
            and scrub["time"] < solo["time"] < 4.5, "solo-free")
    page.locator("#dual").click()
    gap = verify_pair(page, False)
    require(not gap["playing"] and gap["time"] == solo["time"], "switch-gap")
    play.click()
    live = verify_pair(page, True)
    require(live["playing"] and live["index"] == gap["index"] and live["time"] < gap["time"], "switch-key")
    play.click()
    page.clock.resume()
    print("Play after free seek OK ·", bottom["kind"],
          "· hold at .25/.5/1, pause/resume, next key, solo to paired", flush=True)


def connect_pair(page, paths):
    info = wait_ready(page, "seek2")
    require(not info["paired"] and not info["kneeReady"] and page.locator("#dual").is_enabled(),
            "B-starts-with-weld")
    page.locator("#dual").click()
    verify_pair(page, True)
    for path in paths:
        require(path.is_file() and not path.is_symlink(), "donor-file")
    for bad in [True, False]:
        page.locator("#attach").click()
        for name, path in zip(("track", "knee", "lower"), paths, strict=True):
            src = {"name": "invalid.json", "mimeType": "application/json", "buffer": b"{}"} if bad else path.resolve()
            page.locator("#" + name).set_input_files(src)
        page.locator("#donorForm button[type=submit]").click()
        page.wait_for_function("() => !getReplayState().busy")
        if bad:
            s = state(page)
            require(s["failure"] == "donor-input" and s["paired"] and not s["kneeReady"]
                    and s["time"] == info["time"] and s["digest"] == info["digest"]
                    and page.locator("#dual").is_enabled(), "foreign-input-blocked")
            page.locator("#dismiss").click()
            verify_pair(page, True)
    verify_pair(page, True)
    require(state(page)["kneeReady"], "missing-knee")


def exercise(page, kind):
    info = wait_ready(page, kind)
    keys, bottom, count, triangles = {
        "demo": (33, 16, 88, 54784),
        "c05": (337, 168, 160, 4523166),
        "seek2": (571, 285, 160, 4523166)
    }[kind]
    require(info["keys"] == keys and info["bottom"] == bottom and info["end"] == 4.5, "clock")
    require(info["meshes"] == count and info["renderedTriangles"] == triangles, "draw")
    if not info["paired"]:
        require(info["comparison"] is None and info["comparisonTriangles"] == 0, "archive-solo")
        page.locator("#dual").click()
    verify_pair(page, True)
    page.locator("#solo").click()
    solo = state(page)
    require(not solo["paired"] and solo["comparison"] is None and solo["comparisonTriangles"] == 0
            and not solo["childDrawn"] and not solo["pelvisDrawn"] and solo["time"] == info["time"], "single-view")
    page.locator("#dual").click()
    paired = verify_pair(page, True)["paired"]
    require(state(page)["time"] == info["time"], "switch-time")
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
    if paired:
        verify_pair(page, True)
    page.locator("#graph").click()
    s = state(page)
    require(2.2 < s["time"] < 2.3 and s["held"] and s["index"] == bottom and s["u"] == 0, "hold")
    if paired:
        verify_pair(page, False)
        if kind != "demo":
            # Synchronous button events observe the actual calc before the first RAF.
            immediate = page.locator("#play").evaluate("""button => {
                button.click();
                const result = getReplayState();
                button.click();
                return result;
            }""")
            require(immediate["playing"] and immediate["held"] and immediate["index"] == bottom and
                    immediate["pelvisDrawn"] == 3 and immediate["comparison"]["pelvis"]["sampling"] == "key"
                    and immediate["childDrawn"] == s["kneeReady"], "weld-play-after-scrub")
            page.locator("#time").fill("2.25")
            verify_pair(page, False)
        if s["kneeReady"]:
            page.locator("#snap").click()
            require(verify_pair(page, True)["time"] == 2, "exact-snap")
        else:
            page.locator("#time").fill("2.5")
            require(verify_pair(page, False)["held"], "end-of-hold")
            page.locator("#time").fill("2.500001")
            require(verify_pair(page, False)["u"] > 0, "after-hold")
    page.locator("#next").click()
    s = state(page)
    require(s["time"] > 2.5 and s["index"] == bottom + 1 and not s["held"], "next")
    if paired:
        verify_pair(page, True)
    page.locator("#prev").click()
    require(state(page)["index"] == bottom, "prev")
    page.keyboard.press("End")
    s = state(page)
    require(s["index"] == keys - 1 and s["time"] == 4.5 and not s["playing"], "return")
    page.locator("#start").click()
    require(state(page)["time"] == 0, "restart")
    if kind == "demo":
        for index in range(1, keys):
            page.locator("#next").click()
            require(verify_pair(page, True)["index"] == index, "demo-key")
        page.locator("#start").click()
    for view in ("front", "back", "side"):
        page.locator(f'[data-view="{view}"]').click()
        require(state(page)["view"] == view and state(page)["time"] == 0, "view")
        if paired:
            verify_pair(page, True)
    page.locator("#grid").click()
    require(not state(page)["grid"], "grid-off")
    page.locator("#grid").click()
    require(state(page)["grid"], "grid-on")
    page.locator('[data-view="oblique"]').click()
    if paired:
        page.locator("#viewport canvas").hover()
        page.mouse.wheel(0, 60)
        page.wait_for_function("() => getReplayState().cameraZoom < 1")
        verify_pair(page, True)
        page.locator("#center").click()
        require(verify_pair(page, True)["cameraZoom"] == 1, "reset-camera")
    page.locator("#speed").select_option(".25")
    page.locator("#play").click()
    page.wait_for_function("() => getReplayState().time > .05")
    if kind == "demo":
        page.locator("#play").click()
    else:
        # On software WebGL, the second locator click can wait for stability
        # past the entire cycle. Use the keyboard on the focused Play button.
        page.keyboard.press("Space")
    s = state(page)
    require(not s["playing"] and s["speed"] == .25 and .05 < s["time"] < 4.5,
            f'pause-{s["playing"]}-{s["time"]}-{s["speed"]}')
    if paired:
        require(verify_pair(page, True)["time"] == s["time"], "pause-pair")
    page.locator("#speed").select_option("1")
    page.locator("#start").click()
    thumb = page.locator("#time")
    thumb.click(position={"x": thumb.bounding_box()["width"] * .75, "y": 10})
    require(3.2 < state(page)["time"] < 3.5 and not state(page)["playing"], "scrub")
    if paired and state(page)["u"] != 0:
        verify_pair(page, False)
    page.locator("#start").click()
    page.locator("#play").click()
    page.wait_for_function("() => !getReplayState().playing && getReplayState().time === 4.5")
    require(state(page)["index"] == keys - 1 and state(page)["speed"] == 1, "run-to-end")
    if paired:
        verify_pair(page, True)
    snapshot(page, info)
    print(json.dumps({"case": kind, "keys": keys, "meshes": count, "triangles": triangles, "paired": paired,
                      "weld": info["pelvisReady"], "knee": info["kneeReady"], "digest": info["digest"],
                      "clock": info["clock"], "registeredFK": False}), flush=True)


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
            if opts.pair:
                connect_pair(page, opts.pair)
            exercise(page, "c05" if opts.public_c05 else "seek2")
            if opts.pair:
                play_after_scrub(page)
            page.locator("#toDemo").click()
            require(wait_ready(page, "demo")["digest"] == demo["digest"], "restore-demo")
        if not opts.pair:
            play_after_scrub(page)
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
    parser.add_argument("--pair", nargs=3, type=Path, metavar=("ATLAS", "KNEE", "LOWER"),
                        help="attach exact local registration inputs to --seek2")
    args = parser.parse_args()
    if args.pair and not args.seek2:
        parser.error("--pair requires --seek2")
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
