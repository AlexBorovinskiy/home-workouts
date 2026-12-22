"""Exercise the actual offline profile view (checkout or unpacked preview). No screenshots or archive output."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
C05 = "bdb796e4981658004197f34541ecdd5084b69aea"
PINS = {
    "demo": ("synthetic", 33, None, None),
    "c05": ("public-c05", 337, "551e9ba8c0c446cb4538a36056ad59c38b2dcdc16ef6327735ce3970236ef354",
            "4aad2087e53aa67a40ce1ab7941650fd534f5587397b7de21219bf94b66a4dd6"),
    "seek2": ("verified-subset", 571, "0add097311d036e8d9aec86ab71b3751bf322d04b35146beb6d51bae1a41abef",
              "ae36661f5f94fc11c7a230f39c9a29539089a5323a8b2a5ce77fdb81ac551326"),
}


def require(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def state(page):
    return page.evaluate("getReplayState()")


def ready(page, kind):
    page.wait_for_function("() => window.getReplayState && !getReplayState().busy")
    s = state(page)
    require(not s["failure"] and s["kind"] == kind and not s["registeredFK"] and
            s["keys"] == PINS[kind][1] and "не приёмка" in page.locator("#mode").inner_text(), "scene")
    return s


def choose(page, button, source):
    with page.expect_file_chooser() as chooser:
        page.locator("#" + button).click()
    if isinstance(source, bytes):
        source = dict(name="wrong.profile", mimeType="application/octet-stream", buffer=source)
    else:
        require(source.is_file() and not source.is_symlink(), "input-file")
        source = source.resolve()
    chooser.value.set_files(source)


def checked(page, kind, sampling=None):
    s = state(page)
    require(s["kind"] == kind and not s["busy"] and not s["failure"] and not s["registeredFK"] and
            s["profileReady"] and s["paired"] and s["continuous"] and s["time"] == s["transport"] and
            s["sameCamera"] and s["sacrumDrawn"] and s["pelvisDrawn"] == 3 and not s["childDrawn"] and
            s["comparisonTriangles"] == s["renderedTriangles"] > 0, "continuous-render")
    c = s["comparison"]
    require(c and all(c[k] == s[k] for k in ("time", "u", "held", "index")) and c["knee"] is None
            and (c["engineCount"], c["bodyCount"], c["sourceCount"]) == (3, 2, s["meshes"]-3), "scope")
    a, p = c["sacrum"], c["pelvis"]
    demo = kind == "demo"
    require((a["source"], s["keys"], a["inputSha"], a["profileSha"]) == PINS[kind] and
            a["method"] == p["method"] == "composeMatrixPose" and p["external"] is None and
            a["slot"] == (0 if demo else 107) and p["body"] == "pelvis" and
            [e["slot"] for e in p["errors"]] == ([1, 2] if demo else [127, 128]), "driver")
    if sampling:
        require(p["sampling"] == sampling, "sampling-" + sampling)
    # Same diagnostic sanity checks as the recorded-107 path. Robot body
    # offsets orbit during interpolation, unlike independent mesh interpolation.
    require(a["error"]["maxAbs"] < 1e-12 and all(math.isfinite(e["maxAbs"]) for e in p["errors"]), "anchor")
    if not demo or sampling == "key":
        require(all(e["translationMm"] < .01 and e["rotationMaxAbs"] < 1e-6 for e in p["errors"]), "body")
    return s


def profile_controls(page, kind, profile, wrong):
    initial = ready(page, kind)
    if kind == "demo":
        require(initial["paired"] and initial["kneeReady"] and not initial["continuous"], "demo-default")
        page.locator("#driven").click()
    else:
        require(not initial["paired"] and not initial["profileReady"] and
                page.locator("#driven").is_disabled() and initial["meshes"] == 160, "missing-profile")
        page.locator("#dual").click()
        old = state(page)
        require(not old["continuous"] and old["comparison"]["sacrum"] is None and
                old["comparison"]["pelvis"]["external"] == 107, "recorded-anchor")

        def reject(source):
            choose(page, "openProfile", source)
            page.wait_for_function("() => !getReplayState().busy && getReplayState().failure === 'profile-input'")
            s = state(page)
            require(not s["paired"] and not s["profileReady"] and not s["playing"] and
                    not s["comparison"] and not s["comparisonTriangles"] and not s["sacrumDrawn"] and
                    s["digest"] == initial["digest"] and page.locator("#driven").is_disabled() and
                    page.locator("#error").is_visible(), "silent-switch")
            page.locator("#dismiss").click()

        require(profile.is_file() and not profile.is_symlink() and profile.stat().st_size <= 100000, "file")
        raw = profile.read_bytes()
        require(hashlib.sha256(raw).hexdigest() == PINS[kind][3], "test-profile")
        if wrong:
            other = "seek2" if kind == "c05" else "c05"
            require(wrong.is_file() and not wrong.is_symlink() and wrong.stat().st_size <= 100000 and
                    hashlib.sha256(wrong.read_bytes()).hexdigest() == PINS[other][3], "wrong-kind-fixture")
        reject(wrong or b"{}")
        # Same length, independent throwaway copies. The good profile stays untouched.
        for token in (b'"driver":"', b'"t":', b'"pitchDeg":'):
            offset = raw.index(token) + len(token)
            if raw[offset] == ord("-"):
                offset += 1
            bad = raw[:offset] + (b"1" if raw[offset] != ord("1") else b"2") + raw[offset+1:]
            for line in bad.splitlines():
                json.loads(line)
            reject(bad)
        choose(page, "openProfile", profile)
        page.wait_for_function("() => !getReplayState().busy && getReplayState().profileReady")
        checked(page, kind, "key")
        reject(b"{}")  # bad replacement must revoke the active profile
        choose(page, "openProfile", profile)
        page.wait_for_function("() => !getReplayState().busy && getReplayState().profileReady")
        text = page.locator("#pelvisInfo").inner_text()
        require(all(x in text for x in ("107", "Расчёт из профиля", "127 · слева", "128 · справа",
                                        "не зарегистрированы", "оригинал B при 1×")), "scope-label")
    s = checked(page, kind, "key")
    require(page.locator("#cadence").inner_text() == "Непрерывно" and
            page.locator("#driven").get_attribute("aria-pressed") == "true" and
            page.locator("#context").inner_text() == f'{s["meshes"]-3} из {s["meshes"]} · исходная запись' and
            not page.locator("#kneeInfo").is_visible(), "coverage-label")


def exercise(page, kind):
    def click(button):
        page.locator("#" + button).click()

    def seek(value):
        # Chromium normalizes long decimals on range input. Keep a stable
        # decimal here and verify the actual interpolation fraction below.
        page.locator("#time").fill(f"{value:.12f}".rstrip("0").rstrip("."))

    click("bottom")
    low = checked(page, kind, "key")
    require(low["held"] and low["index"] == low["bottom"], "bottom")
    click("next")
    after = checked(page, kind, "key")
    require(after["time"] > 2.5 and not after["held"], "next")
    seek((after["time"] + 2.5) / 2)
    require(abs(checked(page, kind, "interpolated")["u"] - .5) < 1e-8, "moving-half")
    for t in (2.25, 2.5, 2.500001):
        seek(t)
        r = checked(page, kind, "hold" if t <= 2.5 else "interpolated")
        require(r["time"] == t and r["held"] == (t <= 2.5) and (r["u"] == 0) == r["held"], "hold")
    click("start")
    click("next")
    midpoint = checked(page, kind, "key")["time"] / 2
    seek(midpoint)
    require(abs(checked(page, kind, "interpolated")["u"] - .5) < 1e-8, "midpoint")
    page.locator('[data-view="back"]').click()
    require(checked(page, kind)["view"] == "back", "camera")
    click("grid")
    require(not checked(page, kind)["grid"], "grid")
    click("solo")
    solo = state(page)
    require(not solo["paired"] and not solo["comparison"] and solo["profileReady"], "solo")
    click("driven")
    require(checked(page, kind)["time"] == solo["time"], "switch-time")
    # Step the browser clock, not the scene. No access to app internals.
    page.clock.install(time="2026-01-01T00:00:00Z")
    page.clock.pause_at("2026-01-01T00:01:00Z")
    click("play")
    live = checked(page, kind, "interpolated")
    require(live["playing"] and live["time"] == solo["time"] and live["speed"] == 1, "play-snap")
    page.clock.run_for(32)
    moved = checked(page, kind, "interpolated")
    require(0 < moved["u"] < 1 and 0 < moved["time"]-live["time"] <= .032001, "raf-snap")
    click("play")
    page.clock.fast_forward(180)
    require(checked(page, kind)["time"] == moved["time"], "pause")
    seek(2.25)
    click("play")
    page.clock.run_for(32)
    held = checked(page, kind, "hold")
    require(2.25 < held["time"] < 2.5 and held["held"] and held["u"] == 0, "frozen-transport")
    page.clock.fast_forward(240)
    require(checked(page, kind)["time"] > 2.5 and not state(page)["held"], "release")
    seek(2.25)
    click("dual")
    require(page.locator("#cadence").inner_text() == "По ключам", "cadence")
    click("play")
    page.clock.run_for(32)
    old = state(page)
    require(old["playing"] and not old["continuous"] and old["time"] == low["time"] and
            old["transport"] > 2.25 and old["comparison"]["sacrum"] is None and
            (old["childDrawn"] if kind == "demo" else old["comparison"]["pelvis"]["external"] == 107),
            "legacy-step")
    click("driven")
    resumed = checked(page, kind, "hold")
    require(not resumed["playing"] and resumed["time"] == old["transport"], "legacy-offset")
    seek(4.45)
    click("play")
    page.clock.fast_forward(80)
    end = checked(page, kind, "key")
    require(not end["playing"] and end["time"] == 4.5 and end["index"] == end["keys"]-1, "return")
    click("start")
    require(checked(page, kind, "key")["time"] == 0, "restart")
    page.clock.resume()
    print(json.dumps(dict(kind=kind, keys=end["keys"], source=end["comparison"]["sacrum"]["source"],
                          clock=end["clock"], inputSha=end["comparison"]["sacrum"]["inputSha"],
                          computedMeshes=3, bodies=2, recordedMeshes=end["meshes"]-3, registeredFK=False,
                          profileRejections=0 if kind == "demo" else 5)), flush=True)


def run(opts, tmp, url, html):
    kind = "c05" if opts.public_c05 else "seek2" if opts.seek2 else "demo"
    path = opts.seek2
    if opts.public_c05:
        path = tmp / "c05.zip"
        with path.open("xb") as f:
            subprocess.run(["git", "--no-lazy-fetch", "--no-replace-objects", "cat-file", "blob", C05],
                           cwd=HERE, check=True, stdout=f, stderr=subprocess.DEVNULL)
    with sync_playwright() as runtime:
        browser = runtime.chromium.launch(executable_path=opts.chromium, headless=True)
        print("Chromium", browser.version, flush=True)
        page = browser.new_page(viewport={"width": 1100, "height": 768})
        page.set_default_timeout(120_000)
        requests, errors = [], []
        page.on("request", lambda r: requests.append(r.url))
        page.on("pageerror", lambda e: errors.append("page-error"))
        page.on("console", lambda m: errors.append("console-error") if m.type == "error" else None)
        response = page.goto(url)
        require(response and response.status == 200 and response.body() == html, "build-identity")
        ready(page, "demo")
        if path:
            choose(page, "open", path)
        profile_controls(page, kind, opts.profile, opts.wrong_profile)
        print("Profile controls OK", kind, flush=True)
        exercise(page, kind)
        if path:
            page.locator("#toDemo").click()
            require(ready(page, "demo")["comparison"]["sacrum"] is None, "dispose")
        require(requests == [url] and not errors, "network-or-page-error")
        browser.close()
        print("Continuous UI OK · one loopback request · HTML SHA256", hashlib.sha256(html).hexdigest())


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--chromium", default=shutil.which("chromium"))
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--public-c05", action="store_true", help="requires local Git objects")
    mode.add_argument("--seek2", type=Path, help="authorized QA machine only")
    parser.add_argument("--profile", type=Path)
    parser.add_argument("--wrong-profile", type=Path, help="optional other kind for the mismatch control")
    opts = parser.parse_args()
    if bool(opts.profile) != bool(opts.seek2 or opts.public_c05) or (opts.wrong_profile and not opts.profile):
        parser.error("each archive requires its own --profile")
    with tempfile.TemporaryDirectory() as folder:
        tmp = Path(folder)
        if (HERE / "preview.py").exists():
            launch = ["preview.py", "--serve"]
            path = tmp / "player.html"
            subprocess.run([sys.executable, "-I", "-B", "preview.py", "--html", str(path)], cwd=HERE, check=True)
        else:
            launch = ["serve.py"]
            path = HERE / "player.html"
        with subprocess.Popen([sys.executable, "-I", "-B", *launch], cwd=HERE,
                              stdout=subprocess.PIPE, text=True) as server:
            try:
                url = server.stdout.readline().strip()
                require(re.fullmatch(r"http://127\.0\.0\.1:[0-9]+/", url), "loopback")
                run(opts, tmp, url, path.read_bytes())
            finally:
                server.terminate()


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        # Keep paths, input bytes and browser internals out of reports.
        print("UI REJECT", str(exc) if type(exc) is RuntimeError else type(exc).__name__, file=sys.stderr)
        sys.exit(1)
