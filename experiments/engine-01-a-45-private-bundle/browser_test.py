"""QA-only Playwright test. Takes the exact player ZIP and cannot take a B input."""
import argparse
from hashlib import sha256
from http.client import HTTPConnection
import json
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
from time import monotonic
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
APP = runpy.run_path(str(HERE/"start.py"))
require = APP["require"]

# Only the test page uses a robot. Capture the authentic 45-profile receipts,
# remove the profile, then compare two independent executions of the stock robot.
# No call to openRecording with a synthetic profile or pretend seek2 archive.
ROBOT = """
  window.sourceReceipt=Object.fromEntries(Object.entries(window.previewState())
    .filter(([key,v])=>typeof v==='string' && v.length===64));
  profile=null;
  const {openDemo}=await import('leg-view.mjs');
  const {queries}=await import('chain-view.mjs');
  const {slots}=await import('legs.mjs');
  const live=await openDemo(), original=await openDemo();
  await activate(live);
  const saved=live.pose.time;
  const times=queries(original.drive.frames), counts=new Map(slots.map(n=>[n,0]));
  let left=0,right=0;
  const identical=(a,b)=>a.name===b.name && a!==b && a.matrix!==b.matrix &&
    a.matrixWorld.elements.every((x,i)=>Object.is(x,b.matrixWorld.elements[i])) &&
    a.matrix.elements.every((x,i)=>Object.is(x,b.matrix.elements[i])) &&
    a.geometry.userData.localReflectionZ===b.geometry.userData.localReflectionZ &&
    a.material.color.equals(b.material.color);
  try {
    need(slots.length===45 && times.length===1149 && live.data.kind==='demo' &&
      original.data.kind==='demo' && original.drive.keys===live.drive.keys &&
      original.drive.samples===live.drive.samples,'robot-binding');
    for(const t of times) {
      const a=live.seek(t), b=original.seek(t);
      need(['time','index','held','u','depth'].every(k=>Object.is(a[k],b[k])),'time');
      for (let i=0;i<160;i++) {
        need(identical(live.left[i],original.left[i]),'stock-left');
        need(identical(live.right[i],original.right[i]),'stock-right');
        left++; right++;
        if (counts.has(i)) counts.set(i,counts.get(i)+1);
      }
    }
    need(counts.size===45 && [...counts.values()].every(n=>n===times.length),'role-coverage');
    window.robotCheck={left,right,roles:counts.size,perRole:times.length};
  } finally {
    original.dispose();
    update(saved);
  }
"""


def chunks(path, mode):
    raw = APP["read"](path, APP["PLAYER"], "player")
    html, drive = APP["player"](raw)
    if mode == "stock":
        return (html,)
    header, imports, original, main, tail = APP["shell"](html)
    if mode == "robot":
        main = APP["once"](main, "  await chooseArchive(embedded('motionBytes',56131164));", ROBOT)
    elif mode == "changed-profile":
        drive = bytes([drive[0] ^ 1])+drive[1:]
    else:
        require(mode == "missing-payload", "mode")
    return tuple(APP["document"]((header, imports, original, main, tail), [("legBytes", drive)]))


def test_routes(url):
    parsed = urlsplit(url)
    require(parsed.hostname == "127.0.0.1" and len(parsed.path) >= 40, "local-url")
    paths = [("/", {}), ("/inputs/player45.zip", {}), ("/inputs/seek2.zip", {}),
             (parsed.path, {"Host": "localhost"}), (parsed.path, {"Sec-Fetch-Site": "cross-site"}),
             (parsed.path, {"Origin": "null"}), (parsed.path, {"Range": "bytes=0-1"}),
             (parsed.path+"?again", {})]
    for path, headers in paths:
        with_conn = HTTPConnection("127.0.0.1", parsed.port, timeout=5)
        try:
            with_conn.request("GET", path, headers=headers)
            response = with_conn.getresponse()
            require(response.status == 404 and len(response.read()) < 1024, "route")
        finally:
            with_conn.close()


def state(page):
    s = page.evaluate("previewState()")
    d = s["display"]
    require(not s["busy"] and not s["failure"] and not s["opened"] and s["kind"] == "demo" and
            d["time"] == s["time"] and d["linked"] and d["floorMatched"] and d["canonicalWorld"]
            and d["untouched"] == 115, "paired-time")
    return s


def inspect(page):
    def click(selector):
        page.locator(selector).click()
        return state(page)

    def snapshot():
        area = page.locator("#port canvas").bounding_box()
        # Hash only synthetic pixels in memory, with a separate crop for each scene.
        return [sha256(page.screenshot(clip={"x": area["x"]+x*area["width"],
                "y": area["y"]+70, "width": .4*area["width"], "height": area["height"]-74})).hexdigest()
                for x in (.05, .55)]

    start = state(page)
    report = start["report"]
    require("Синтетическое демо" in page.locator("#mode").inner_text() and "115 из записи" in
            page.locator(".result").inner_text() and report["kind"] == "demo" and
            report["seek2BKeys"] == 0 and report["computed"] == 45 and report["contexts"] == 115 and
            report["floorSamples"] == 1149 and report["orders"] == 3 and
            report["seeks"] == 3447 and report["heldCount"] == 6, "scene")
    require([g["times"] for g in report["groups"]] == [571, 570, 8] and
            all(g["left"] == g["right"] == 160*g["times"] and g["calculated"] == 45*g["times"] and
                g["recorded"] == 115*g["times"] and g["feet"] == 34*g["times"]
                for g in report["groups"]), "scope")
    samples = []
    for t in (0, 2, 2.5, 4.5):
        s = click(f'[data-t="{t}"]')
        require(s["time"] == t and s["held"] == (2 <= t <= 2.5), "markers")
        samples.append(snapshot())
    require(samples[0] == samples[3] and samples[1] == samples[2] and samples[0] != samples[1],
            "pixel-hold-return")
    click('[data-t="2"]')
    for view in ("side", "front", "back", "rKnee", "knee", "foot", "rFoot", "oblique"):
        s = click(f'[data-view="{view}"]')
        d = s["display"]
        require(s["time"] == 2 and s["held"] and d["view"] == view and d["highlighted"] == 45, "camera")
        if view in ("rKnee", "knee"):
            require(d["kneeInFrame"] and d["coverLit"], "knee")
        if view in ("rFoot", "foot"):
            require(d["drawnFoot"], "foot")
    require(click("#highlight")["display"]["highlighted"] == 0, "highlight-off")
    require(click("#highlight")["display"]["highlighted"] == 45, "highlight-on")
    for enabled in (False, True):
        require(click("#floor")["display"]["grid"] is enabled, "floor")
    for t in (2.500001, 1.999999, 2.25, 2.499999, 2.000001, 2.55, 1.134567, 3.444444, 0):
        page.locator("#time").fill(str(t))
        s = state(page)
        require(abs(s["time"]-t) < 1e-10 and not s["playing"] and s["held"] == (2 <= t <= 2.5),
                "scrub")
        if s["held"]:
            require(s["u"] == 0 and s["index"] == 285, "held-pose")
        if t == 2.500001:
            require(0 < s["u"] < 1 and s["index"] == 285, "release")
    require(click("#next")["index"] == 1 and click("#prev")["index"] == 0, "keys")
    click('[data-speed="1"]')
    click("#play")
    require(not click("#play")["playing"], "pause")
    click("#start")
    click("#play")
    seen, previous, deadline = set(), 0, monotonic()+90
    while monotonic() < deadline:
        s = state(page)
        d, t = s["display"], s["time"]
        require(d["drawnAll"] and d["leftDrawn"] == d["rightDrawn"] == 160 and
                s["speed"] == 1 and t >= previous, "play-sync")
        previous = t
        if 0 < t < 2:
            seen.add("down")
        if s["held"] and s["u"] == 0 and s["index"] == 285:
            seen.add("hold")
        if 2.5 < t < 4.5:
            seen.add("up")
        if 0 < s["u"] < 1:
            seen.add("between")
        if not s["playing"] and t == 4.5:
            require(s["index"] == 570 and page.locator("#phase").inner_text() == "Возврат", "return")
            break
        page.wait_for_timeout(20)
    else:
        raise RuntimeError("play-timeout")
    require(seen == {"down", "hold", "up", "between"}, "phases")
    return report, samples


def test_page(browser, source, mode):
    command = [sys.executable, "-I", "-B", str(Path(__file__).resolve()), "--player", str(source),
               "--test-serve", mode]
    with subprocess.Popen(command, stdout=subprocess.PIPE) as server:
        page = browser.new_page(viewport={"width": 1280, "height": 840})
        try:
            server.stdout.readline()
            url = server.stdout.readline().decode("ascii").strip()
            test_routes(url)
            requests, errors = [], []
            page.on("request", lambda r: requests.append(r.url))
            page.on("pageerror", lambda _: errors.append("page"))
            page.on("console", lambda m: errors.append("console") if m.type == "error" else None)
            page.set_default_timeout(120000)
            response = page.goto(url)
            require(response and response.status == 200 and "no-store" in response.headers["cache-control"]
                    and "connect-src 'none'" in response.headers["content-security-policy"] and
                    response.body() == b"".join(chunks(source, mode)), "document")
            require(server.wait(timeout=15) == 0, "server-still-open")
            page.wait_for_function("window.previewState && !previewState().busy")
            if mode != "stock":
                require(page.locator("input[type=file]").count() == 0 and
                        page.locator("#pickZip,#pickDrive,#demo").count() == 0, "picker")
            if mode in ("changed-profile", "missing-payload"):
                s = page.evaluate("previewState()")
                expected = ("profile", "profile-identity", 0) if mode == "changed-profile" else (
                    "archive", "missing-payload", 1)
                require((s["failure"], s["reason"], s["opened"]) == expected and not s["kind"]
                        and not s["report"] and page.locator("#workspace").is_hidden(), "rejection")
                result = None
            else:
                report, images = inspect(page)
                if mode == "stock":
                    _, drive = APP["player"](source.read_bytes())
                    page.locator("#drive").set_input_files({"name": "legs45.profile",
                        "mimeType": "application/octet-stream", "buffer": drive})
                    page.locator("#pickZip:enabled").wait_for()
                    s = page.evaluate("previewState()")
                    require(not s["opened"], "stock-source-only")
                    receipt = {k: v for k, v in s.items() if isinstance(v, str) and len(v) == 64}
                else:
                    receipt = page.evaluate("window.sourceReceipt")
                    measured = page.evaluate("window.robotCheck")
                    require(measured == {"roles": 45, "left": 183840, "right": 183840, "perRole": 1149},
                            "bitwise-scenes")
                result = report, images, receipt
            require(requests == [url] and not errors, "external-requests-or-errors")
            return result
        finally:
            if server.poll() is None:
                server.terminate()
            page.close()


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--player", required=True, type=Path)
    parser.add_argument("--chromium", default=shutil.which("chromium"))
    parser.add_argument("--test-serve", choices=("stock", "robot", "changed-profile", "missing-payload"),
                        help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.test_serve:
        APP["serve"](chunks(args.player, args.test_serve), True)
        return
    from playwright.sync_api import sync_playwright
    with sync_playwright() as runtime:
        browser = runtime.chromium.launch(executable_path=args.chromium, headless=True)
        try:
            for name in ("changed-profile", "missing-payload"):
                test_page(browser, args.player, name)
                print(name+" blocked", flush=True)
            stock = test_page(browser, args.player, "stock")
            print("stock robot checked", flush=True)
            current = test_page(browser, args.player, "robot")
            require(stock == current, "changed-scene-profile-or-pixels")
            report, _, receipt = current
            require(receipt["profile"] == APP["DRIVE"][1] and
                    receipt["keys"] == "91f6eb0f57c51ff8a5dd2eefb39196885ae7f3a0a486de55a51a84a791834e5e" and
                    receipt["samples"] == "0dcb541eaa2d11d25fe47411750683bc276b2df8c866e62c361e3ed23c6d14a4",
                    "profile-receipt")
            print(json.dumps(dict(chromium=browser.version, scope="synthetic", times=[571, 570, 8],
                                  seeks=report["seeks"], comparedPerScene=183840, calculated=45,
                                  recorded=115, profile=receipt["profile"], profileKeys=receipt["keys"],
                                  profileSamples=receipt["samples"], robotKeys=report["keys"],
                                  robotSamples=report["samples"], ordinary1x=True, sharedCamera=True,
                                  scrub=True, hold=True, returned=True, noExternalRequests=True,
                                  payloadSubrequests=0, originalBOpened=0)))
        finally:
            browser.close()


if __name__ == "__main__":
    main()
