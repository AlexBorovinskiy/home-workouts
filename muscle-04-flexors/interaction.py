"""Exercise the controls of the private ZIP via its own loopback server."""
import argparse
import json
import os
from pathlib import Path
import time

from playwright.sync_api import sync_playwright

from verify import (ADDED, DEEP, LAYER_IDS, base, drain, inspect, launch, local_page,
                    plate, read, require, sha, shown, state)

CAMERA = ("camera", "cameraTarget", "projection", "zoom", "cameraQuaternion", "nearJoin", "full")
FROZEN = (*CAMERA, "index", "alpha", "time", "playing", "speed", "loop", "matrices", "meshIds")
GL = """() => {
    const gl = document.querySelector('#stage canvas').getContext('webgl2');
    const ext = gl.getExtension('WEBGL_debug_renderer_info');
    return [gl.getParameter(gl.VERSION), gl.getParameter(ext ? ext.UNMASKED_RENDERER_WEBGL : gl.RENDERER)];
}"""


def equal(a, b, attrs=FROZEN):
    for key in attrs:
        require(a[key] == b[key], "unexpected change " + key)


def observe(page, condition):
    # Do not use page.wait_for_function: its predicate evaluator can conflict
    # with the offline viewer's CSP. Keep the CSP and the real clock enabled.
    deadline = time.monotonic() + 40
    while time.monotonic() < deadline:
        sample = page.evaluate("""async () => {
            await new Promise(resolve => requestAnimationFrame(resolve));
            const s=getMuscle04State();
            return {time:s.time, zoom:s.zoom, last:window.sweepLog?.at(-1)};
        }""")
        if condition(sample):
            return
    raise AssertionError("requestAnimationFrame timeout")


def switched(page):
    start = state(page)
    require(start["version"] == "B+", "initial track")
    page.locator("#before").click()
    b = state(page)
    equal(start, b)
    require(b["version"] == "B" and shown(b) == [k for k in shown(start) if k not in ADDED],
            "common visibility")
    require(b["layers"] == start["layers"][:10], "common controls and opacity")
    page.locator("#after").click()
    end = state(page)
    equal(start, end)
    require(start["layers"] == end["layers"], "track restoration")


def playback(page):
    page.keyboard.press("Home")
    page.locator("#speed").click()
    require(state(page)["speed"] == .5, "half rate")
    page.locator("#play").click()
    observe(page, lambda s: s["time"] > .05)
    active = page.evaluate("""() => {
        const times=[];
        for (const id of ['before','after']) {
            const a=getMuscle04State();
            document.getElementById(id).click();
            const b=getMuscle04State();
            if (!b.playing || a.version===b.version) throw Error('switch while playing');
            for (const k of ['time','playing','camera','projection','cameraQuaternion','zoom',
                             'matrices','index','alpha','cameraTarget'])
                if(JSON.stringify(a[k])!==JSON.stringify(b[k])) throw Error('live: '+k);
            times.push(b.time);
        }
        return times[0];
    }""")
    page.locator("#play").click()
    paused = state(page)
    require(0 < active <= paused["time"] < 4.5 and not paused["playing"], "manual pause")
    drain(page)
    equal(paused, state(page))
    switched(page)
    page.locator("#play").click()
    observe(page, lambda s: s["time"] > paused["time"])
    page.locator("#play").click()
    require(state(page)["time"] > paused["time"], "resume")
    page.locator("#speed").click()
    require(state(page)["speed"] == .25, "quarter rate")
    page.locator("#speed").click()
    require(state(page)["speed"] == 1, "full rate")
    page.keyboard.press("Home")
    initial = state(page)
    # Observe the real animation clock. Do not expect all 309 keys to be
    # presented as screen refreshes by a software renderer.
    page.evaluate("""() => {
        window.sweepLog = [];
        document.getElementById('play').click();
        function observe(){
            const s=getMuscle04State();
            sweepLog.push(s.time);
            if(s.playing) requestAnimationFrame(observe);
        }
        requestAnimationFrame(observe);
    }""")
    observe(page, lambda s: s.get("last") == 4.5)
    times = page.evaluate("sweepLog")
    end = state(page)
    require(not end["playing"] and end["index"] == 308 and times[-1] == 4.5 and
            any(0 < t < 4.5 for t in times) and times == sorted(times), "natural playback")
    equal(initial, end, ("matrices", "layers", "cameraTarget", "zoom", "projection"))
    page.locator("#loop").click()
    page.keyboard.press("ArrowLeft")
    require(state(page)["index"] == 307, "previous key")
    page.locator("#play").click()
    observe(page, lambda s: s["time"] < 4)
    page.locator("#play").click()
    require(state(page)["loop"] and not state(page)["playing"], "repeat")
    page.locator("#loop").click()
    return dict(observedFrames=len(times), pauseAt=paused["time"], playbackReturn=end["time"])


def hold(page):
    page.locator("#all").click()
    page.locator("#down").click()
    require(state(page)["time"] == 1, "down")
    page.locator("#hold").click()
    require(state(page)["time"] == 2.25, "hold preset")
    # Compare all actual positions at the start, inside and at the release
    # boundary. Clock time itself is expected to change.
    locked = []
    for t in (2., 2.125, 2.25, 2.375, 2.5):
        obs = read(page, (154, False, "seek", t))
        require(obs["time"] == t and obs["index"] == 154 and obs["alpha"] == 0, "hold state")
        locked.append((obs["positions"], obs["matrices"]))
    require(all(x == locked[0] for x in locked[1:]), "motion during hold")
    out = read(page, (154, True, "seek", 2.501))
    require(out["alpha"] > 0 and out["positions"] != locked[0][0] and
            out["matrices"] != locked[0][1], "release")
    page.locator("#after").click()
    page.locator("#up").click()
    require(state(page)["time"] == 3.5, "up")
    page.keyboard.press("Home")
    page.keyboard.press("ArrowRight")
    require(state(page)["index"] == 1, "next key")
    page.locator("#prev").click()
    require(state(page)["index"] == 0, "previous button")
    return len(locked)


def filters(page, model):
    click = lambda sel: page.locator(sel).click()
    initial = state(page)
    require(shown(initial) == list(DEEP) and initial["time"] == 0 and
            page.locator("[data-view=back]").get_attribute("aria-pressed") == "true", "default")
    switched(page)
    click("#withSol")
    require(set(shown(state(page))) == {*DEEP, "soleus"}, "with SOL")
    switched(page)
    click("#all")
    require(shown(state(page)) == list(LAYER_IDS) and state(page)["septum"], "all layers")
    for expected in (False, True):
        click("#septum")
        require(state(page)["septum"] == expected, "guide")
    for key in ("anterior", "lateral", "posterior_deep"):
        click("#" + key)
        ids = DEEP if key == "posterior_deep" else model["layer"]["groups"][key]
        require(set(shown(state(page))) == set(ids) and not state(page)["septum"], "group")
        switched(page)
    click("#bones")
    require(not shown(state(page)) and state(page)["matrices"] == initial["matrices"], "bones")
    switched(page)
    click("#all")
    for name in LAYER_IDS:
        row = f'[data-layer="{name}"] '
        click(row + ".eye")
        require(shown(state(page)) == [id_ for id_ in LAYER_IDS if id_ != name], "visibility")
        click(row + ".eye")
        click(row + ".solo")
        s = state(page)
        require(shown(s) == [name] and s["selected"] == name and
                s["matrices"] == initial["matrices"], "solo " + name)
        require(page.locator(".label:visible").count() == 1 and
                page.locator(".label:visible").get_attribute("data-tag") == name, "label")
        text = page.locator("#inspector").inner_text()
        require(all(t in text for t in ("Форма", "Крепления", "условные", "Сила", "не рассчитана")),
                "layer limits")
        if name in ADDED or name == "tibialis_post":
            switched(page)
        click(row + ".solo")
        require(shown(state(page)) == list(LAYER_IDS), "restore all")
    click("#tags")
    require(page.locator(".label:visible").count() == 0, "labels off")
    click("#tags")
    click("#chain")
    require(set(shown(state(page))) == {*base.EDGE["members"], "achilles"}, "heel group")
    click("[data-view=join]")
    click("#hold")
    require(state(page)["nearJoin"], "junction")
    switched(page)
    click("[data-view=back]")
    click("#withSol")
    click(f'[data-layer="{ADDED[1]}"] .select')
    click("#ghost")
    s = state(page)
    require(s["ghost"] and s["selected"] == ADDED[1] and
            all(r["opacity"] == (1 if r["id"] == ADDED[1] else .13) for r in s["layers"]),
            "FHL through neighbors")
    switched(page)
    click("#posterior_deep")
    require(not state(page)["ghost"], "group exit")
    return len(LAYER_IDS)


def camera(page):
    original = state(page)
    for name in ("overview", "front", "medial", "lateral", "back"):
        page.locator("[data-view=" + name + "]").click()
        require(state(page)["matrices"] == original["matrices"], "preset moved the skeleton")
    start = state(page)
    rect = page.locator("canvas").bounding_box()
    x, y = rect["x"] + rect["width"]*.5, rect["y"] + rect["height"]*.4
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x+92, y-50, steps=3)
    page.mouse.up()
    require(state(page)["camera"] != start["camera"], "orbit")
    page.mouse.wheel(0, -180)
    observe(page, lambda s: s["zoom"] > 1)
    switched(page)
    page.locator("#reset").click()
    page.locator("#plus").click()
    require(state(page)["zoom"] > 1, "zoom in")
    page.locator("#minus").click()
    require(abs(state(page)["zoom"]-1) < 1e-12, "zoom out")
    page.locator("#full").click()
    require(state(page)["full"] and state(page)["matrices"] == original["matrices"], "whole leg")
    switched(page)
    page.locator("#full").click()
    page.locator("[data-view=back]").click()
    page.locator("#info").click()
    require(page.locator("#about").is_visible() and "МРТ" in page.locator("#about").inner_text(),
            "limitations")
    page.locator("#close").click()


def sections(page, cuts):
    page.locator("#hold").click()
    frozen = state(page)
    page.locator("#cuts").click()
    for i, cut in enumerate(cuts):
        page.locator(f'[data-cut="{i}"]').click()
        card = page.locator("#sections .pair:visible")
        require(card.count() == 1 and card.get_attribute("data-level") == str(i), "level")
        charts = card.locator("svg")
        require(charts.count() == 2 and
                charts.nth(0).get_attribute("viewBox") == charts.nth(1).get_attribute("viewBox"),
                "equal scales")
        for j, v in enumerate(plate.TRACKS):
            drawn = charts.nth(j).locator("path[data-part]").evaluate_all(
                "ps=>ps.map(p=>[p.dataset.part,p.dataset.kind])")
            require(sorted(drawn) == sorted([d["code"], d["display"]] for d in cut[v].values()
                                            if d["area_mm2"]), "displayed profiles")
        card.locator("summary").click()
        require(card.locator("tbody tr").count() == 14 and card.locator("table").is_visible(),
                "all labeled profiles")
    page.locator("#closeCut").click()
    equal(frozen, state(page))


def sizes(page):
    page.keyboard.press("Home")
    page.locator("#all").click()
    sizes = [(1366, 768), (900, 600), (740, 360), (320, 640), (390, 844)]
    for width, height in sizes:
        page.set_viewport_size(dict(width=width, height=height))
        drain(page)
        result = page.evaluate("""() => {
            const rect=el=>el.getBoundingClientRect();
            const hits=(a,b)=>a.left<b.right && a.right>b.left && a.top<b.bottom && a.bottom>b.top;
            const tags=Array.from(document.querySelectorAll('.label:not([hidden])'),rect);
            const tools=Array.from(document.querySelectorAll('#views,#zooms,#options,#meter'),rect);
            const frame=rect(document.getElementById('view'));
            return [document.body.scrollWidth <= innerWidth, tags.length,
                    tags.filter((t,i)=>tags.slice(i+1).some(other=>hits(t,other))).length,
                    tags.filter(t=>tools.some(other=>other.height && hits(t,other))).length,
                    tags.every(t=>t.left>=frame.left && t.right<=frame.right &&
                                  t.top>=frame.top && t.bottom<=frame.bottom)];
        }""")
        require(result == [True, 12, 0, 0, True], f"layout {width} {height} {result}")
    page.locator(f'[data-layer="{ADDED[1]}"] .solo').click()
    require(shown(state(page)) == [ADDED[1]], "portrait FHL")
    page.locator("#hold").click()
    switched(page)
    page.locator("#cuts").click()
    page.locator('[data-cut="0"]').click()
    require(page.locator(".pair:visible svg").count() == 2, "portrait pair")
    page.locator("#closeCut").click()
    return sizes


def check(args):
    _, files, model, _, cuts = inspect(args.archive, args.original)
    result = dict(archiveSha256=sha(args.archive.read_bytes()))
    with sync_playwright() as pw:
        browser = launch(pw)
        result["browser"] = browser.version
        with local_page(browser, files, model) as page:
            page.set_viewport_size(dict(width=1366, height=850))
            drain(page)
            result["gl"] = page.evaluate(GL)
            print(result["gl"], flush=True)
            result["isolated"] = filters(page, model)
            print("Isolations, groups, labels, ghost and switching passed", flush=True)
            camera(page)
            sections(page, cuts)
            print("Camera, zoom, joint, full leg and cuts passed", flush=True)
            result["play"] = playback(page)
            print("Natural playback, pause, active switch, resume and loop passed", flush=True)
            result["holdTimes"] = hold(page)
            result["layouts"] = sizes(page)
        browser.close()
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original", type=Path)
    parser.add_argument("archive", type=Path)
    os.umask(0o077)
    check(parser.parse_args())
