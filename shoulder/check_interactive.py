"""Run private loopback entry points with controlled model time and actual WebGL draws.

  python3 -I -B shoulder/check_interactive.py "$CONTROL" "$BUNDLE" --sha256 "$BUNDLE_SHA256" \
      --mode B --chromium /usr/bin/chromium

Requires Playwright, Chromium and the build dependencies. Only 127.0.0.1 is used, on an ephemeral port.
No screenshots, files from the player or raw poses leave the local process.
Optional --cache DIR can reuse only byte-verified, already unpacked geometry
shards from a private copy via temporary hard links on the same filesystem.
Each other entry is freshly extracted. All temporary paths are private.
Software rendering and controlled Play cannot assess GPU speed or presentation.
"""
import argparse
import ast
from bisect import bisect_right
from contextlib import contextmanager
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import secrets
from threading import Thread
import zipfile

import numpy as np
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
import integrate as build
from integrate import phase, src, need, sha


def clock_hook():
    # Reuse exactly the verified tick driver, including the hold-easing end-key amendment.
    path = build.HERE.parent/"bs3soft/runtime_probe.py"
    raw = path.read_bytes()
    need(hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest() ==
         "ee95cd7a752171988aaa70a817cb929987973aca", "clock-source")
    clock, = (ast.literal_eval(n.value) for n in ast.parse(raw).body
              if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", None) == "CLOCK")
    return build.once(clock, "if (!pending || !s.playing || s.playbackTime",
                      "if ((ms===4500 ? !!pending || s.playing : !pending || !s.playing) || s.playbackTime")


def read_bundle(raw, control, ref, mode):
    with zipfile.ZipFile(io.BytesIO(control)) as base, zipfile.ZipFile(io.BytesIO(raw)) as z:
        meta = src.parse(z.read("shoulder-report.json"))
        need(meta["schema"] == build.SCHEMA and meta["kind"] in build.KINDS
             and meta["diagnosticMode"] == mode and meta["baseZipSha256"] == src.ZIP
             and meta["baseReplaySha256"] == src.REPLAY, "wrong-mode-or-reference")
        allowed = set(base.namelist()) | {"shoulder-replay.js", "shoulder-switch.js", "shoulder-report.json"}
        need(len(z.namelist()) == len(allowed) and set(z.namelist()) == allowed, "unexpected-entry")
        need(z.read("viewer.js") == build.patch_viewer(base.read("viewer.js"))
             and z.read("index.html") == build.patch_index(base.read("index.html"), meta["kind"])
             and z.read("shoulder-switch.js") == (build.HERE/"shoulder-switch.js").read_bytes(),
             "interactive-code-mismatch")
        for name in base.namelist():
            if name not in {"viewer.js", "index.html", "START-RU.txt"}:
                need(z.read(name) == base.read(name), "changed-reference")
        other = z.read("shoulder-replay.js")
        need(sha(other) == meta["companionReplaySha256"] and
             (sha(other) == src.REPLAY) == (meta["kind"] == "neutral"), "second-track")
        data = src.unpack(other)
        fs = data["frames"]
        need(len(fs) == build.COUNT and all(build.timing(a) == build.timing(b)
             for a, b in zip(fs, ref.frames, strict=True)), "timeline")
        poses = src.matrices([x["matrices"] for x in fs])
        need(np.array_equal(poses[:, build.FROZEN], ref.poses[:, build.FROZEN])
             and np.array_equal(poses[0], poses[-1]), "protected-keys-or-cycle")
        need(meta["viewerSha256"] == sha(z.read("viewer.js"))
             and meta["switchSha256"] == sha(z.read("shoulder-switch.js"))
             and meta["entrySha256"] == sha(z.read("index.html"))
             and meta["clockSha256"] == build.CLOCK, "manifest")
        return src.Replay(fs, poses, data["floorY"], ref.hashes, {}), meta


@contextmanager
def installed(raw, cache):
    with tempfile.TemporaryDirectory(prefix="local-player-") as tmp, zipfile.ZipFile(io.BytesIO(raw)) as z:
        folder = Path(tmp)
        for name in z.namelist():
            need(Path(name).name == name and name not in (".", ".."), "archive-path")
            dest, content = folder/name, z.read(name)
            if cache and name in src.PARTS:
                need((cache/name).is_file() and not (cache/name).is_symlink()
                     and (cache/name).read_bytes() == content, "stale-cache")
                os.link(cache/name, dest)
            else:
                build.save(dest, content)
            need(dest.read_bytes() == content, "unpacked-readback")
        yield folder


@contextmanager
def loopback(folder):
    """Use the original launcher's local HTTP alternative, with private test access only."""
    key = secrets.token_hex(24)
    paths = {"/"+f.name: f for f in folder.iterdir() if f.suffix == ".js" or f.name == "index.html"}
    served = set()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            if self.path not in paths or self.headers.get("X-Private-Check") != key:
                self.send_error(403)
                return
            body = paths[self.path].read_bytes()
            self.send_response(200)
            media = "text/html" if self.path == "/index.html" else "application/javascript"
            self.send_header("Content-Type", media+"; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
            served.add(self.path)

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            url = f"http://127.0.0.1:{server.server_port}"
            yield url, {url+name for name in paths}, key
            need(served == set(paths), "incomplete-loopback")
        finally:
            server.shutdown()
            thread.join()


@contextmanager
def opened(browser, raw, cache, mode):
    with installed(raw, cache) as d, loopback(d) as (url, expected, key):
        ctx = browser.new_context(viewport={"width": 1100, "height": 820},
                                  service_workers="block")
        errors, seen = [], set()

        def guard(route):
            if route.request.url in expected and route.request.method == "GET":
                route.continue_(headers={**route.request.headers, "X-Private-Check": key})
            else:
                errors.append("unexpected request")
                route.abort()

        ctx.route("**/*", guard)
        page = ctx.new_page()
        page.set_default_timeout(120000)
        page.on("pageerror", lambda _: errors.append("script error"))
        page.on("request", lambda r: seen.add(r.url))
        try:
            response = page.goto(url+"/index.html")
            need(response.status == 200 and response.body() == (d/"index.html").read_bytes()
                 and not errors and seen == expected and page.locator("#error").is_hidden(), "local-entry")
            need(page.evaluate("typeof getCtReplayState === 'function'"), "viewer-not-ready")
            if mode == "B":
                page.locator("#ab-b").click()
            backend = page.evaluate("""() => {
              const gl=document.querySelector('canvas').getContext('webgl2');
              const ext=gl.getExtension('WEBGL_debug_renderer_info');
              return !gl.isContextLost() && ext && gl.getParameter(ext.UNMASKED_RENDERER_WEBGL);
            }""")
            need(backend, "missing-renderer")
            yield page, backend, len(seen)
            need(not errors and seen == expected,
                 "unexpected-requests")
        finally:
            ctx.close()


def stamps(frames, mode):
    # Exact early and return keys, phase midpoints and separately clock midpoints.
    targets = phase.wrist_targets(frames, phase.schedule(frames))
    times = {0., 2.25, frames[-1]["t"]}
    for name, stage, depth, clock in targets:
        if clock is not None:
            times.add(clock)
    if mode == "B":
        for i in (239, 240):
            lo, hi = 0., 1.
            for _ in range(54):
                u = (lo+hi)/2
                a = u+u*u*(1-u) if i == 239 else u*u*(2-u)
                if a < .5:
                    lo = u
                else:
                    hi = u
            start = frames[i].get("holdUntil", frames[i]["t"])
            times.add(start+(frames[i+1]["t"]-start)*(lo+hi)/2)
    return sorted(t*1000 for t in times)


def expected(track, scripts, mode, ticks):
    times, jobs = [], []
    keys = [f["t"] for f in track.frames]
    for ms in ticks:
        t = ms/1000
        i = bisect_right(keys, t)-1
        if 2 <= t <= 2.5:
            jobs.append((240, 240, 0.))
            times.append(None)
        else:
            jobs.append((i, i if t == keys[i] else i+1, None))
            times.append(t)
    return phase.sample(track, jobs, scripts, mode, times=times)


def trace(page, track, scripts, mode):
    ticks = stamps(track.frames, mode)
    wanted = expected(track, scripts, mode, ticks)
    play = page.locator("#play")
    play.evaluate(clock_hook())
    play.click()
    poses, drift = [], []
    for ms, (loc, pose) in zip(ticks, wanted, strict=True):
        s = page.evaluate("ms => probeTick(ms)", ms)
        need(s["i"] == loc["keys"][0] and abs(s["depth"]-loc["depthMm"]) < 1e-8, "browser-phase")
        actual = src.matrices([s["matrices"]])[0]
        poses.append(actual)
        drift.append(float(abs(actual-pose).max()))
        need(np.array_equal(actual[list(build.FROZEN)], pose[list(build.FROZEN)]), "protected-runtime")
        if 2000 <= ms <= 2500:
            need(np.array_equal(actual, track.poses[240]), "live-hold")
        print(f"Live {ms/1000:.6f} s, key {s['i']}", file=sys.stderr, flush=True)
    need(max(drift) == 0. and np.array_equal(poses[0], poses[-1]), "runtime-or-return")
    return np.stack(poses), dict(modelTimeS=[t/1000 for t in ticks], matricesPerSample=160,
                                 maxMatrixElementError=max(drift), exactHold=True, closed=True)

def state(page):
    value = page.evaluate("""() => {
        const s=getCtReplayState();
        const pressed = id => document.getElementById(id)?.getAttribute('aria-pressed')==='true';
        return {...s, other:pressed('shoulder-other'), base:pressed('shoulder-base'),
                mode:pressed('ab-b')?'B':'A',
                label:document.getElementById('shoulder-current').textContent};
    }""")
    need(value["meshCount"] == 160 and value["frameCount"] == 481
         and value["triangles"] > 0 and value["drawCalls"] > 0, "missing-render")
    return value


def choose(page, other, ref, alt, scripts, mode):
    before = state(page)
    need(before["mode"] == mode and before["other"] != other, "switch-source")
    button = page.locator("#shoulder-other" if other else "#shoulder-base")
    button.click()
    current = state(page)
    need(current["other"] == other and current["base"] != other and not current["playing"]
         and current["label"] == button.inner_text(), "switch-status")
    need(all(before[k] == current[k] for k in ("mode", "camera", "activeView", "depthMm",
                                               "index", "playbackTime")), "switch-view-or-clock")
    actual = src.matrices([current["matrices"]])[0]
    ms = current["playbackTime"]*1000
    loc, pose = expected(alt if other else ref, scripts, mode, [ms])[0]
    need(np.array_equal(actual, pose) and loc["keys"][0] == current["index"], "switched-pose")
    return current


def exercise(page, ref, alt, scripts, mode):
    """Use actual controls at rest, on moving segments, on hold and after rotation."""
    switches = 0

    def switch(other):
        nonlocal switches
        result = choose(page, other, ref, alt, scripts, mode)
        switches += 1
        return result

    initial = state(page)
    need(page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "page-overflow")
    need(initial["base"] and initial["index"] == 0, "initial-control")
    switch(True)
    page.locator("#ab-in").click()
    incoming = switch(False)
    need(incoming["index"] == 239 and incoming["playbackTime"] < 2, "incoming")
    page.locator("#ab-mid").click()
    inside = switch(True)
    need(inside["index"] == 240 and inside["playbackTime"] == 2.25, "hold")
    page.locator("#ab-out").click()
    outgoing = switch(False)
    need(outgoing["index"] == 240 and outgoing["playbackTime"] > 2.5, "outgoing")
    page.locator("#frame").press("ArrowRight")
    need(state(page)["index"] == 241, "key-control")
    page.locator("#shoulder-time").press("End")
    need(state(page)["index"] == 480, "time-control")
    page.locator("#bottom").click()
    need(state(page)["playbackTime"] == 2, "bottom")
    page.locator("[data-view=side]").click()
    side = state(page)
    need(side["activeView"] == "side", "preset")
    canvas = page.locator("canvas")
    box = canvas.bounding_box()
    x, y = box["x"]+box["width"]*.5, box["y"]+box["height"]*.5
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x+45, y-10)
    page.mouse.up()
    rotated = state(page)
    need(rotated["camera"] != side["camera"] and rotated["activeView"] is None, "drag")
    page.mouse.wheel(0, -90)
    page.wait_for_function("old => getCtReplayState().camera.some((v,i)=>v!==old[i])",
                           arg=rotated["camera"])
    zoomed = switch(True)
    need(zoomed["camera"] != rotated["camera"], "zoom")
    page.locator("#standing").click()
    page.locator("[data-view=oblique]").click()
    final = state(page)
    need(final["index"] == 0 and final["other"] and final["mode"] == mode, "restore")
    return dict(switches=switches, preservedTimeAndView=True, frameAndTimeScrub=True,
                bottomAndStanding=True, presetDragAndWheel=True)


def run(args):
    raw, ref, scripts = build.control(args.control, args.mode)
    packed = args.bundle.read_bytes()
    need(sha(packed) == args.sha256, "interactive-zip-digest")
    alt, meta = read_bundle(packed, raw, ref, args.mode)
    summary = dict(zipSha256=args.sha256, kind=meta["kind"], mode=args.mode,
                   origin="127.0.0.1/index.html", clock="controlled Play ticks, no cadence claim")
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=args.chromium,
                  args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
        try:
            summary["chromium"] = browser.version
            with opened(browser, raw, args.cache, args.mode) as (page, gl, resources):
                summary.update(renderer=gl, originalResources=resources)
                original, summary["original"] = trace(page, ref, scripts, args.mode)
            with opened(browser, packed, args.cache, args.mode) as (page, gpu, n):
                need(gpu == gl, "backend-changed")
                summary["interactiveResources"] = n
                summary["ui"] = exercise(page, ref, alt, scripts, args.mode)
                companion, summary["companion"] = trace(page, alt, scripts, args.mode)
                choose(page, False, ref, alt, scripts, args.mode)
                summary["ui"]["switches"] += 1
            need(np.array_equal(original[:, build.FROZEN], companion[:, build.FROZEN]), "runtime-lower")
            if meta["kind"] == "neutral":
                need(np.array_equal(original, companion), "neutral-runtime-identity")
            summary.update(exactProtectedSlots=True, sameSampledMatrices=bool(np.array_equal(original, companion)))
        finally:
            browser.close()
    return summary


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("control", type=Path)
    parser.add_argument("bundle", type=Path)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--mode", choices=("A", "B"), required=True)
    parser.add_argument("--chromium", default="/usr/bin/chromium")
    parser.add_argument("--cache", type=Path)
    args = parser.parse_args(argv)
    try:
        print(json.dumps(run(args), allow_nan=False))
    except src.Unknown as exc:
        parser.exit(2, "Not verified. " + str(exc) + "\n")
    except Exception as exc:
        parser.exit(2, "Not verified. Check local inputs and browser ("+type(exc).__name__+").\n")


if __name__ == "__main__":
    main()
