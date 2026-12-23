"""Run the real local entry in Chromium. No B or in-scene data is exported."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from time import monotonic, sleep

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
DRIVE = "b42471e606dcbcd92d4ad8ba3df2599700cdd6b7d96a7eb0760ed7c9fecda4de"
KEYS = "91f6eb0f57c51ff8a5dd2eefb39196885ae7f3a0a486de55a51a84a791834e5e"
SAMPLES = "0dcb541eaa2d11d25fe47411750683bc276b2df8c866e62c361e3ed23c6d14a4"
ADDED_KEYS = "17a029474b6d9cffa1a69411894f99dfc86601edcaec69a417d3ee7aa8b50551"
ADDED_SAMPLES = "2a36234d662c178d9f9786accd015346a3892355da19a1d61fa62bd64ad6d679"
TABLE = "42826b0931a8107caaef2a198bcf0706f061fc2b785ed8910512d80f9f58eb1d"
KEPT_KEYS = "d99edc2a24aea6da41b2a93ab3c697a89498748f8960c4558d8e4d731966c330"
KEPT_SAMPLES = "d8ad4d4c68cc355dce7ff8928b345f3cac7f0a277ca89ef6ee1fed8901ff9888"
OLD_KEYS = "f6eeaa2ef9bcf4012e0a22af35931af9ad1f78d4ee63743334d7aad2a1da9e5e"
OLD_SAMPLES = "8dce9a5517d19f5cb1dbbea6ce5a4285ef2acd56d8adb33c8601d7d168234f54"
RIGHT_KEYS = "daec363e04ec7881969803083fe893abf42cb087a6b3e2c3fe3a06fb29fff542"
RIGHT_SAMPLES = "6a9d88baecda2153a39f2aa348e9f7bd753d163bb0dff9d6dc610e31cea5aa67"
PATELLA_KEYS = "fce0b40a2ba6673544f6067d2a4f1b054db9491162326f5d630fb811ea3de9c0"
PATELLA_SAMPLES = "3ce523d945df6d7b4b699d12fd1c8c0fc07e42dfa4e88cba30eb5164ab667699"
PREVIOUS_KEYS = "e76fd987c682b0b9c76cdf3f75ce1cc2060e5023846fbd9d2e23f5c098acc5dd"
PREVIOUS_SAMPLES = "b3c1a627737867a036d38842e964ac07f485521ac20acc8ae0ba8c1909a2710b"
NINE_KEYS = "0b7908385d074a1fe07b6478f9c7b1168f15e511f6a77b68098df099691d3460"
NINE_SAMPLES = "61f5dcf7e571962c13f64415878fa185145b09f68edf0929445efbcb839b55f4"
SIX_KEYS = "5c859e8e1c6859f12260158f36f6b2201b631491bb6d761ee2cbe50cad3e8f66"
SIX_SAMPLES = "cdaf08ce4af817d0cd45d703ccbb2fb260f0e72ddc9c62ec7fcff05c51865b59"
FOOT_KEYS = "33dd013a4bc9e2fe3462df3929b76db855f414561f17551ba444db5176fbbc2c"
FOOT_SAMPLES = "0e032d9466c1d15858e2a1bd702ae6c39efd195c14bf63c4e6795bc2ea4653dd"
B_CLOCK = "b77da7556469667d4b1221ef7d1b88c0cb2758b0534754010e0dd5ed893dfeb3"
B_REPLAY = "69deacda28a168d7d07e015e8d9882bb394ceaee33ac492a90e56aadc2840cae"
MESH160 = "551460469aca1265cd43e685ffcbd38c97522ae00744d65bd4ff5b318ac75542"


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def state(page):
    return page.evaluate("previewState()")


def ready(page):
    page.locator("#pickDrive:enabled").wait_for()
    s = state(page)
    require(not s["busy"], "busy")
    return s


def checked(page, kind, full=True):
    s = ready(page)
    require(s["failure"] is None and s["kind"] == kind, s["reason"] or "scene")
    d = s["display"]
    require(d["linked"] and d["floorMatched"] and d["time"] == s["time"], "pair")
    require(d["canonicalWorld"] and d["untouched"] == 115 and
            d["proximalLit"] == (2 if d["highlighted"] else 0), "conditional-roles")
    if full:
        require(d["proximalDrawn"], "both-right-parts")
        require(d["leftDrawn"] == d["rightDrawn"] == 160 and d["drawnAll"] and
                d["triangles"][0] == d["triangles"][1] > 0, "draw")
    require(s["held"] == (2 <= s["time"] <= 2.5), "hold")
    require(d["addedLit"] == (19 if d["highlighted"] else 0) and d["coverLit"] == bool(d["highlighted"]), "control-role")
    return s


def coverage(page, kind):
    s = checked(page, kind)
    a = s["report"]
    require((a["slots"], a["contexts"], a["computed"], a["footSlots"]) == (160, 115, 45, 34) and
            (a["registeredFK"], a["intermediateFK"], a["contactPhysics"]) == (0, 0, False), "scope")
    require([g["times"] for g in a["groups"]] == [571, 570, 8], "queries")
    require((a["orders"], a["seeks"], a["heldCount"], a["floorSamples"]) == (3, 3447, 6, 1149) and
            set(a["maxMinYDeltaMm"]) == {"L", "R"} and
            all(set(x) == {"heel", "representative", "distal"} for x in a["maxMinYDeltaMm"].values()), "orders-and-floor")
    for g in a["groups"]:
        n = g["times"]
        require(g["left"] == g["right"] == n*160 and g["calculated"] == n*45 and g["recorded"] == n*115 and
                g["feet"] == n*34 and g["maxAbs"] < 1e-8 and g["distalInstances"] == n*28 and
                g["previous"] == n*26 and g["added"] == 19*n and max(g["byRole"].values()) < 1e-8,
                "numerical-sweep")
    require(a["canonicalWorld"] and a["worldSampling"] and not a["producerFactors"] and
            not a["independentOrientation"] and set(a["deepMax"]) == {"0", "1", "2", "3", "4", "19", "20", "41"} and
            max(a["deepMax"].values()) < 1e-8, "world-only")
    require((a["sharedViews"], a["representatives"]) == (28, [4, 25]), "shared-provider")
    require(s["display"]["coverLit"] and page.locator("#cover + em").inner_text() == "20 / 41" and
            page.locator("#cover").inner_text() == ("Накладка" if kind == "demo" else "Надколенник"),
            "bilateral-knee")
    if kind == "seek2":
        require((a["oldKeys"], a["oldSamples"], a["addedKeys"], a["addedSamples"]) ==
                (OLD_KEYS, OLD_SAMPLES, ADDED_KEYS, ADDED_SAMPLES), "bilateral")
        require((a["keptKeys"], a["keptSamples"], a["rightKeys"], a["rightSamples"]) ==
                (KEPT_KEYS, KEPT_SAMPLES, RIGHT_KEYS, RIGHT_SAMPLES), "combined-forecasts")
        require((a["previousKeys"], a["previousSamples"], a["patellaKeys"], a["patellaSamples"]) ==
                (PREVIOUS_KEYS, PREVIOUS_SAMPLES, PATELLA_KEYS, PATELLA_SAMPLES), "accepted-outputs")
        require((a["nineKeys"], a["nineSamples"], a["binding"]) ==
                (NINE_KEYS, NINE_SAMPLES, TABLE), "prior-nine")
        require((a["sixKeys"], a["sixSamples"], a["footKeys"], a["footSamples"]) ==
                (SIX_KEYS, SIX_SAMPLES, FOOT_KEYS, FOOT_SAMPLES), "retained-poses")
        require(a["seek2BKeys"] == 571 and (a["keys"], a["samples"], a["clock"], a["replay"], a["geometry"]) ==
                (KEYS, SAMPLES, B_CLOCK, B_REPLAY, MESH160), "seek2-identity")
    else:
        require(a["seek2BKeys"] == 0 and not a["replay"] and not s["profile"] and
                "Синтетическое демо" in page.locator("#mode").inner_text(), "demo")
    require("не приёмка" in page.locator("#mode").inner_text() and
            "115 из записи" in page.locator(".result").inner_text(), "label")
    require(page.locator("#fibula").inner_text() == ("Стойка" if kind == "demo" else "Малоберцовая") and
            page.locator("#fibula + em").inner_text() == "1 / 22" and
            page.locator("#tibia + em").inner_text() == "0 / 21", "shanks")
    for role, slot in [("talus", 23), ("heel", 24), ("navicular", 25)]:
        require(page.locator("#"+role+" + em").inner_text() == f"{slot-21} / {slot}", "foot-role")
    print(json.dumps({"browserScene": a}), flush=True)


def wait_state(page, condition, code, seconds=20):
    until = monotonic() + seconds
    while monotonic() < until:
        s = state(page)
        require(not s["failure"], s["reason"] or code)
        if condition(s):
            return s
        sleep(.02)
    raise RuntimeError(code)


def play(page, kind):
    # Real Play, no fake clock, frame injection, virtual time, FPS or timing verdict.
    page.locator("#start").click()
    page.locator('[data-speed="1"]').click()
    page.locator("#play").click()
    seen = {"betweenKeys": False, "descent": False, "hold": False, "ascent": False}
    previous = 0

    def ended(s):
        nonlocal previous
        t = s["time"]
        d = s["display"]
        require(t >= previous and d["time"] == t and d["linked"] and d["floorMatched"] and
                d["canonicalWorld"] and d["untouched"] == 115 and d["proximalDrawn"] and
                d["proximalLit"] == 2 and d["addedLit"] == 19 and d["drawnAll"] and d["leftDrawn"] == d["rightDrawn"] == 160, "play-sync")
        previous = t
        seen["betweenKeys"] |= 0 < s["u"] < 1
        seen["descent"] |= 0 < t < 2
        seen["hold"] |= s["held"] and s["u"] == 0 and s["index"] == 285
        seen["ascent"] |= 2.5 < t < 4.5
        return not s["playing"] and t == 4.5

    wait_state(page, ended, "ordinary-play", 90)
    require(checked(page, kind)["index"] == 570 and page.locator("#phase").inner_text() == "Возврат", "end")
    print(json.dumps({"play": kind, "ordinary1x": True, "return": True, **seen}), flush=True)
    require(all(seen.values()), "incomplete-continuous-play")


def inspection(page, kind, pixels, right):
    start = 4 if right else 25
    target = start+7
    side = "R" if right else "L"
    view = "rFoot" if right else "foot"
    # The checked name comes from the actual hovered object. Point at each
    # individual selector and at real triangles in both scissor passes.
    def selected():
        s = checked(page, kind, False)
        require(s["display"]["drawnFoot"] and s["display"]["view"] == view, "foot-visible")
        return s["display"]["inspection"]

    demo = kind == "demo"
    actual = (["navicular", "cuboid", "medial_cuneiform", "intermediate_cuneiform", "lateral_cuneiform"] +
              [f"metatarsal_{i}" for i in range(1, 6)] + [f"phalange_foot_{i}" for i in range(1, 6)])
    robot = (["toe", "sole", "guard_1", "guard_2", "guard_3"] +
             [f"rail_{i}" for i in range(1, 6)] + [f"tip_{i}" for i in range(1, 6)])
    names = [name+"-"+side.lower() for name in (robot if demo else actual)]
    before = pixels()
    for i, name in enumerate(names, start):
        page.locator(f'[data-slot="{i}"]').hover()
        pick = selected()
        require(pick["id"] == name and pick["slot"] == i and pick["side"] == side and pick["accent"] and
                pick["ray"] == (None if i < start+5 else 1+(i-start-5) % 5) and
                name in page.locator("#partName").inner_text(), "object-id")
        if before and i == target:
            after = pixels()
            require(after[0] == before[0] and after[1] != before[1], "isolated-hover-color")
    page.locator(f'[data-slot="{target}"]').click()
    page.locator("#partTitle").hover()
    require(selected()["sticky"] == selected()["slot"] == target, "pinned-selection")
    for marker in [2, 2.5, 4.5, 0]:
        page.locator(f'[data-t="{marker}"]').click()
        require(selected()["slot"] == target and selected()["accent"], "pinned-seek")
    page.locator("#play").click()
    wait_state(page, lambda s: s["playing"] and s["speed"] == 1 and 0 < s["u"] < 1 and
               s["display"]["inspection"]["sticky"] == target and s["display"]["linked"], "foot-play")
    page.locator("#play").click()
    require(selected()["slot"] == target and not state(page)["playing"], "foot-pause")
    page.locator('#start').click()
    page.locator("#highlight").click()
    require(not selected()["accent"] and not state(page)["display"]["highlighted"], "highlight-off")
    page.locator("#highlight").click()
    require(selected()["accent"], "highlight-on")
    page.keyboard.press("Escape")
    require(selected()["slot"] is None, "escape-inspection")
    area = page.locator("#port canvas").bounding_box()
    w = int(area["width"]) // 2
    # Normalized scan of the visible foot. No exported coordinates, fixed
    # private landmarks, display override or injected selection.
    probes = [(.42, .53), (.4, .59), (.32, .63), (.48, .58)]
    probes.extend((i/20, j/20) for j in [11, 10, 12, 9, 13, 8, 14, 7, 15] for i in range(4, 17))
    hit = None
    for x, y in probes:
        if right:
            x = 1-x
        page.mouse.move(area["x"]+w*x, area["y"]+area["height"]*y)
        q = selected()
        if q["ray"] is not None and q["pane"] == 0:
            require(q["accent"] and q["id"] == names[q["slot"]-start], "left-pick")
            page.mouse.move(area["x"]+area["width"]-w+w*x, area["y"]+area["height"]*y)
            other = selected()
            require(q["id"] == other["id"] and other["pane"] == 1 and other["accent"], "paired-pick")
            hit = q["slot"]
            break
    require(hit is not None, "ray-pick")
    page.locator("#partTitle").hover()
    require(selected()["slot"] is None, "leave-pick")
    print(json.dumps({"inspection": kind, "side": side, "ids": 15, "rayIds": 10, "panes": 2,
                      "directPick": hit, "stickySeek": True, "pinnedPlay": True,
                      "unchangedLeftPixels": True if demo else None}), flush=True)


def check_knee(page, kind, pixels, right):
    name = "rKnee" if right else "knee"
    link = "19 → 20" if right else "40 → 41"
    def knee():
        state = checked(page, kind, False)
        view = state["display"]
        require(view["view"] == name and view["zoom"] > 1 and view["kneeInFrame"] and
                view["linked"] and view["floorMatched"], "knee-frame")
        return state
    require(page.locator("#kneeNote").is_visible() and
            link in page.locator("#kneeNote").inner_text() and
            page.locator("#kneeName").inner_text() ==
            ("Накладка робота" if kind == "demo" else "Надколенник"), "knee-label")
    for t in [4.5, 0, 1.787301, 2.5, 2.500001, 2.25, 2]:
        page.locator("#time").fill(str(t))
        s = knee()
        require(s["time"] == t and not s["playing"], "knee-seek")
    before = pixels()
    page.locator("#highlight").click()
    require(not knee()["display"]["coverLit"], "knee-off")
    if before:
        now = pixels()
        require(now[0] == before[0] and now[1] != before[1], "knee-pixels")
    page.locator("#highlight").click()
    require(knee()["display"]["highlighted"] == 45, "knee-on")
    page.locator('[data-t="0"]').click()
    page.locator("#play").click()
    wait_state(page, lambda s: s["playing"] and 0 < s["u"] < 1 and
               s["display"]["kneeInFrame"], "knee-play")
    page.locator("#play").click()
    s = knee()
    require(not s["playing"] and s["speed"] == 1 and s["time"] > 0, "knee-pause")
    page.locator('[data-t="0"]').click()
    print(json.dumps({"kneeView": kind, "shared": True, "held": True,
                      "cover": 20 if right else 41, "play": True, "seek": True}), flush=True)


def exercise(page, kind):
    click = lambda selector: page.locator(selector).click()
    sample = lambda: checked(page, kind)
    def pixels():
        # Do not capture a single pixel of an original archive.
        if kind != "demo":
            return None
        r = page.locator("#port canvas").bounding_box()
        return [sha256(page.screenshot(clip={"x": r["x"] + r["width"]*x, "width": r["width"]*.4,
                                            "y": r["y"]+60, "height": r["height"]-62})).digest()
                for x in (.05, .55)]

    before = pixels()
    t = sample()["time"]
    for speed in [0.5, 0.25, 2, 1]:
        click(f'[data-speed="{speed}"]')
        s = sample()
        require(s["speed"] == speed and s["time"] == t and not s["playing"], "speed-while-paused")
    for on in [0, 45]:
        click("#highlight")
        s = sample()
        require(s["display"]["highlighted"] == on and s["time"] == t, "highlight")
        if before:
            now = pixels()
            require(now[0] == before[0] and (now[1] == before[1]) == bool(on), "highlight-pixels")
    for on in [False, True]:
        click("#floor")
        require(sample()["display"]["grid"] is on, "floor")
    # Hold the deepest pose and move the camera only. Before and after
    # every render the UI checks all 320 poses against the same-time inputs.
    click('[data-t="2"]')
    for view in ["side", "back", "front", "oblique"]:
        click(f'[data-view="{view}"]')
        s = sample()
        require(s["display"]["view"] == view and s["display"]["canonicalWorld"] and
                s["held"] and s["time"] == 2 and not s["playing"], "canonical-camera")
        if view == "front":
            lit = pixels()
            click("#highlight")
            require(not sample()["display"]["proximalLit"], "front-off")
            if lit:
                plain = pixels()
                require(lit[0] == plain[0] and lit[1] != plain[1], "front-highlight")
            click("#highlight")
            require(sample()["display"]["proximalLit"] == 2, "front-on")
    print(json.dumps({"camera": kind, "canonicalChecked": True, "fixedDeepPose": True,
                      "commonViews": 4, "addedRightViews": 19}), flush=True)
    for right in [True, False]:
        page.locator("#time").fill(str(t))
        click('[data-view="rKnee"]' if right else '[data-view="knee"]')
        require(checked(page, kind, False)["time"] == t, "knee-changed-time")
        check_knee(page, kind, pixels, right)
        click('[data-view="rFoot"]' if right else '[data-view="foot"]')
        require(page.locator("#kneeNote").is_hidden(), "knee-label-reset")
        foot = checked(page, kind, False)["display"]
        require(foot["view"] == ("rFoot" if right else "foot") and foot["zoom"] > 1 and foot["drawnFoot"] and
                foot["linked"] and foot["floorMatched"], "foot-camera")
        inspection(page, kind, pixels, right)
    click("#resetView")
    box = page.locator("#port canvas").bounding_box()
    prior = sample()["display"]["cameraChanges"]
    mouse = page.mouse
    x, y = box["x"] + box["width"]*.74, box["y"] + box["height"]*.47
    mouse.move(x, y)
    mouse.down()
    mouse.move(x + 46, y + 14, steps=4)
    mouse.up()
    require(sample()["display"]["view"] == "custom" and sample()["display"]["cameraChanges"] > prior, "orbit")
    mouse.wheel(0, -100)
    wait_state(page, lambda s: s["display"]["zoom"] > 1, "zoom")
    require(checked(page, kind, False)["display"]["linked"], "linked-zoom")
    click("#resetView")
    require(sample()["display"]["zoom"] == 1, "reset")
    click("#about")
    require(page.locator("#guide").is_visible() and "малоберцовая кость 1" in page.locator("#guide").inner_text()
            and "128 → 19 → 0" in page.locator("#guide").inner_text(), "help")
    page.keyboard.press("Escape")
    for time in [0, 2, 2.5, 4.5]:
        click(f'[data-t="{time}"]')
        require(sample()["time"] == time, "markers")
    click("#prev")
    require(sample()["index"] == 569, "previous")
    click("#next")
    require(sample()["time"] == 4.5, "next")
    for time in [2.500001, 1.999999, 2.25, 2.499999, 2.000001, 2.55, 1.134567, 3.444444, 0]:
        page.locator("#time").fill(str(time))
        s = sample()
        require(abs(s["time"] - time) < 1e-10 and not s["playing"], "scrub")
        if 2 <= time <= 2.5:
            require(s["index"] == 285 and s["u"] == 0, "hold-pose")
        if time == 2.500001:
            require(s["index"] == 285 and 0 < s["u"] < 1, "exit-hold")

    rail = page.locator("#rail").bounding_box()
    mouse.click(rail["x"] + rail["width"]*.5, rail["y"]+2)
    require(abs(sample()["time"] - 2.25) < .02 and sample()["held"], "pointer")
    click('[data-speed="0.25"]')
    click("#play")
    wait_state(page, lambda s: s["time"] > 2.28 and s["held"] and s["playing"], "resume")
    click("#play")
    paused = sample()
    require(not paused["playing"] and paused["speed"] == .25, "pause")
    sleep(.16)
    require(sample()["time"] == paused["time"], "pause-drift")
    click('[data-speed="2"]')
    click("#play")
    wait_state(page, lambda s: s["time"] > 2.5 and s["u"] > 0 and s["speed"] == 2, "release")
    page.locator("#time").fill("1.132")
    require(not sample()["playing"] and abs(sample()["time"] - 1.132) < 1e-10, "seek-playing")
    page.keyboard.press("End")
    click("#play")
    wait_state(page, lambda s: s["playing"] and 0 < s["time"] < 4.5, "replay")
    page.keyboard.press("Home")
    require(sample()["time"] == 0 and not sample()["playing"], "restart")
    play(page, kind)



def choose(page, button, source):
    if isinstance(source, bytes):
        source = dict(name="bad.profile", mimeType="application/octet-stream", buffer=source)
    else:
        require(source.is_file() and not source.is_symlink(), "file")
        source = source.resolve()
    with page.expect_file_chooser() as dialog:
        page.locator("#" + button).click()
    dialog.value.set_files(source)
    return ready(page)


def files(page, tmp, drive, archive):
    rejected = 0
    require(page.locator("#pickZip").is_disabled() and page.locator("#zip").is_disabled() and
            state(page)["opened"] == 0, "missing-profile")

    def reject_profile(data):
        nonlocal rejected
        s = choose(page, "pickDrive", data)
        require(s["failure"] == "profile" and not s["kind"] and not s["profile"] and not s["display"] and
                not s["playing"] and page.locator("#pickZip").is_disabled() and
                page.locator("#workspace").is_hidden(), "profile-revocation")
        rejected += 1

    reject_profile(b"{}")
    reject_profile(bytes(212667))
    reject_profile(bytes(213463))
    reject_profile(bytes(433809))
    reject_profile(bytes(508296))
    reject_profile(bytes(652077))
    if not drive:
        return
    require(drive.is_file() and not drive.is_symlink() and drive.stat().st_size == 946256, "drive")
    data = drive.read_bytes()
    require(sha256(data).hexdigest() == DRIVE, "digest")
    # Previous source, atlas bind, each complete right local, and last byte.
    start = len(data)-571*4*128
    for i in (0, 190, 45000, 87000, 230000, 435208, 470000, 510141, 510469,
              start-128, start, start+128, start+256, start+384, 800000, len(data)-1):
        reject_profile(data[:i] + bytes([data[i] ^ 1]) + data[i+1:])

    def accept():
        s = choose(page, "pickDrive", drive)
        require((s["nineKeys"], s["nineSamples"], s["binding"]) ==
                (NINE_KEYS, NINE_SAMPLES, TABLE), "preflight-binding")
        require((s["sixKeys"], s["sixSamples"], s["footKeys"], s["footSamples"]) ==
                (SIX_KEYS, SIX_SAMPLES, FOOT_KEYS, FOOT_SAMPLES), "preflight-roles")
        require((s["oldKeys"], s["oldSamples"], s["addedKeys"], s["addedSamples"]) ==
                (OLD_KEYS, OLD_SAMPLES, ADDED_KEYS, ADDED_SAMPLES), "preflight-45")
        require((s["keptKeys"], s["keptSamples"], s["rightKeys"], s["rightSamples"]) ==
                (KEPT_KEYS, KEPT_SAMPLES, RIGHT_KEYS, RIGHT_SAMPLES), "preflight-26")
        require((s["previousKeys"], s["previousSamples"], s["patellaKeys"], s["patellaSamples"]) ==
                (PREVIOUS_KEYS, PREVIOUS_SAMPLES, PATELLA_KEYS, PATELLA_SAMPLES), "preflight-24")
        require("Прогноз для 45 объектов готов" in page.locator("#status").inner_text(), "preflight-message")
        require((s["profile"], s["keys"], s["samples"]) == (DRIVE, KEYS, SAMPLES) and
                s["opened"] == 0 and not s["kind"] and not s["failure"] and
                page.locator("#pickZip").is_enabled(), s["reason"] or "preflight")

    accept()
    reject_profile(b"{}")
    accept()
    print(json.dumps({"stage": "forecast-frozen", "sha256": DRIVE, "keys": KEYS, "samples": SAMPLES,
                      "profileRejections": rejected, "archiveReads": 0}), flush=True)
    wrong = tmp / "wrong.zip"
    with wrong.open("xb") as f:
        f.truncate(56131164)
    s = choose(page, "pickZip", wrong)
    require(s["failure"] == "archive" and s["reason"] == "archive-identity" and not s["kind"] and
            not s["display"] and s["profile"] == DRIVE and s["opened"] == 1, "wrong-archive")
    if archive:
        # First access to the actual B path. Never take a screenshot of that scene.
        s = choose(page, "pickZip", archive)
        require(s["kind"] == "seek2" and not s["failure"] and s["opened"] == 2, s["reason"] or "archive")
        coverage(page, "seek2")
        exercise(page, "seek2")
        reject_profile(b"{}")
    page.locator("#demo").click()
    require(checked(page, "demo")["profile"] is None, "back-to-demo")


def run(opts, tmp, url, document):
    with sync_playwright() as runtime:
        browser = runtime.chromium.launch(headless=True, executable_path=opts.chromium)
        page = browser.new_page(viewport={"width": 1130, "height": 768})
        page.set_default_timeout(120_000)
        requests, errors = [], []
        page.on("request", lambda r: requests.append(r.url))
        page.on("pageerror", lambda e: errors.append("page-error"))
        page.on("console", lambda m: errors.append("console-error") if m.type == "error" else None)
        response = page.goto(url)
        require(response and response.status == 200 and response.body() == document, "entry-identity")
        page.locator("#workspace:visible, #message:has(#spinner[hidden])").first.wait_for()
        first = state(page)
        require(not first["failure"], first["reason"] or "startup")
        coverage(page, "demo")
        exercise(page, "demo")
        for width, height in [(390, 844), (820, 820), (1440, 900)]:
            page.set_viewport_size({"width": width, "height": height})
            wait_state(page, lambda s: abs(s["display"]["panes"][0] - width*.48) < 8, "resize")
            page.locator('[data-view="rKnee"]').click()
            view = checked(page, "demo", False)["display"]
            require(view["kneeInFrame"] and view["zoom"] > 1 and view["linked"], "knee-resize")
            require(page.evaluate("""() => {
              const note = document.querySelector('#kneeNote').getBoundingClientRect();
              const panel = document.getElementById('stage').getBoundingClientRect();
              return note.left >= panel.left && note.right <= panel.right && note.bottom <= panel.bottom;
            }"""), "knee-label-width")
            page.locator("#resetView").click()
            require(page.evaluate("document.documentElement.scrollWidth<=innerWidth") and
                    checked(page, "demo")["display"]["linked"], "width")
            require(page.evaluate("""() => {
              const legend = document.querySelector('.legend').getBoundingClientRect();
              const boxes = Array.from(document.querySelectorAll('.parts em'), e => e.getBoundingClientRect());
              return boxes.length === 10 && boxes.every(b=>b.right <= legend.right &&
                b.bottom <= legend.bottom && b.left >= legend.left && b.top >= legend.top);
            }"""), "legend-width")
            page.locator('[data-view="rFoot"]').click()
            page.locator('[data-slot="18"]').hover()
            require(checked(page, "demo", False)["display"]["inspection"]["id"] == "tip_5-r",
                    "responsive-inspection")
            require(page.evaluate("""() => {
              const outer = document.getElementById('inspector').getBoundingClientRect();
              const boxes = Array.from(document.querySelectorAll('[data-slot]'), b => b.getBoundingClientRect());
              return document.documentElement.scrollWidth <= innerWidth && boxes.length === 15 &&
                boxes.every(b=>b.right <= outer.right && b.bottom <= outer.bottom &&
                  b.left >= outer.left && b.top >= outer.top);
            }"""), "inspector-width")
            page.locator("#resetView").click()
            require(checked(page, "demo")["display"]["inspection"]["slot"] is None, "reset-object")
        if opts.screenshot:
            require(not opts.screenshot.exists() and opts.screenshot.suffix == ".png", "new-png")
            page.locator("#time").fill("1.15")
            page.mouse.move(2, 2)
            require(checked(page, "demo")["display"]["highlighted"] == 45 and
                    "Синтетическое" in page.locator("#mode").inner_text(), "synthetic-only")
            page.screenshot(path=opts.screenshot, full_page=True)
        files(page, tmp, opts.drive, opts.seek2)
        require(requests == [url] and not errors, "request-or-page-error")
        print(json.dumps({"chromium": browser.version, "html": sha256(document).hexdigest(),
                          "loopback": 1, "externalRequests": 0, "seek2BKeys": 571 if opts.seek2 else 0,
                          "wrongArchiveRejected": bool(opts.drive), "ordinaryDemoPlay": True, "demoPixels": True,
                          "ordinarySeek2Play": bool(opts.seek2), "registeredFK": 0}), flush=True)
        browser.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--chromium", default=shutil.which("chromium"))
    parser.add_argument("--drive", type=Path, help="verified legs45.profile from this bundle")
    parser.add_argument("--seek2", type=Path, help="original seek2 B, authorized QA host only")
    parser.add_argument("--screenshot", type=Path, help="new PNG of the synthetic demo only")
    opts = parser.parse_args()
    if opts.seek2 and (not opts.drive or opts.screenshot):
        parser.error("--seek2 needs --drive and forbids --screenshot")
    with tempfile.TemporaryDirectory() as folder:
        tmp = Path(folder)
        if (HERE / "start.py").is_file():
            launch = ["start.py"]
            document = (HERE / "preview.html").read_bytes()
        else:
            launch = ["preview.py", "--serve"]
            subprocess.run([sys.executable, "-I", "-B", "preview.py", "--html", str(tmp / "page.html")],
                           check=True, cwd=HERE)
            document = (tmp / "page.html").read_bytes()
        with subprocess.Popen([sys.executable, "-I", "-B", *launch], cwd=HERE,
                              stdout=subprocess.PIPE, text=True) as server:
            try:
                url = server.stdout.readline().strip()
                require(re.fullmatch(r"http://127\.0\.0\.1:[0-9]+/", url), "server")
                run(opts, tmp, url, document)
            finally:
                server.terminate()


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        net = re.search(r"net::ERR_[A-Z_]+", str(e))
        reason = net.group() if net else str(e) if type(e) is RuntimeError else type(e).__name__
        print("REJECT", reason, file=sys.stderr)
        sys.exit(1)
