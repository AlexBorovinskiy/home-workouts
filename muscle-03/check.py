"""Author's replay check. Only run on the locally built ZIP. No external browser requests."""
import argparse
import base64
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.request import urlopen
from zipfile import ZipFile

import numpy as np
from playwright.sync_api import sync_playwright, Error

import build
from build import HERE, BODIES, MESHES, require, sha, binding
from shells import IDS, EDGE

SAMPLES = (0, 12, 30, 46, 58, 80, 103, 117, 135, 154, 197, 236, 308)
LAYERS = (*IDS, "achilles")


def reject(fn, message):
    try:
        fn()
    except ValueError as e:
        require(message in str(e), "unexpected negative control: "+str(e))
    else:
        raise AssertionError("not rejected: "+message)


def inspect_zip(path, dest, c06):
    # The archive can run scripts. Check it against trusted local sources first.
    expected = build.assemble(c06)
    with ZipFile(path) as z:
        require(z.namelist() == list(expected) and z.testzip() is None, "members/CRC")
        for name, raw in expected.items():
            require(raw == z.read(name), "build mismatch "+name)
            (dest/name).write_bytes(raw)
    html = expected["index.html"]
    raw_json = html.split(b'id="model" data-sha256="', 1)[1].split(b'">', 1)[1].split(b'</script>', 1)[0]
    manifest = json.loads(expected["manifest.json"])
    require(sha(html) == manifest["htmlSha256"] and sha(raw_json) == manifest["modelJsonSha256"], "page identity")
    model = json.loads(raw_json)
    require(model["layer"]["shared"] == {"achilles": EDGE}, "shared edge")
    for m, name in zip(model["meshes"], MESHES, strict=True):
        xyz = np.frombuffer(base64.b64decode(m["xyz"]), "<f4").reshape(-1, 3)
        indices = np.frombuffer(base64.b64decode(m["faces"]), "<u"+str(m["width"]))
        require(m["mesh"] == name and m["body"] == binding(name) and m["id"] == name+"-r"
                and sha(xyz[indices].tobytes()) == m["sha256"], "restored triangle "+name)
    # No mutating inputs in Git. Exercise the same guards with memory-only copies.
    raw_motion = json.loads(build.pinned("frames"))
    inv = json.loads(build.pinned("bindings"))
    base = json.loads(build.pinned("base"))
    require(model["source"] == build.MOTION and model["blob"] == build.PIN["frames"][2], "motion pin")
    frames = raw_motion["frames"]
    require([[x["t"], x["holdUntil"]] for x in model["frames"]] ==
            [[x["t"], x.get("hold_until")] for x in frames], "control clock")
    for i, f in enumerate(frames):
        require(model["frames"][i]["matrices"] == [f["bones_right"][b] for b in BODIES], "right body")
    replay = dict(sourceCommit=build.MOTION, frames=[None]*309, floorY=model["floor"], meshes=[])
    reject(lambda: build.verify_motion(dict(inv, units="mm"), base, raw_motion, replay), "units/frame")
    slots = [dict(id="tibia-r", geometry="tibia", mirrorZ=True, group="lower")] + [{}]*20
    reject(lambda: build.verify_motion(inv, base, raw_motion, dict(replay, meshes=slots)), "right slot tibia")
    frames[154]["hold_until"] = 2.25
    reject(lambda: build.verify_motion(inv, base, raw_motion, replay), "hold")
    frames[154]["hold_until"] = 2.5
    bad = json.loads(build.pinned("ids"))
    bad["achilles"]["members"].pop()
    reject(lambda: build.shells.make(raw_motion, {}, bad), "pilot identities")
    reject(lambda: build.c06_bytes(dest/"START.txt"), "wrong original c06 archive")
    return model, frames


def state(page, surface=False):
    return page.evaluate("full=>window.getMuscle03State(full)", surface)


def shown(s):
    return [m["id"] for m in s["layers"] if m["visible"]]


def check_pose(s, frame, model):
    right = frame["bones_right"]
    require(s["meshIds"] == [k+"-r" for k in MESHES] and s["side"] == "R", "mesh slots")
    require(s["matrices"] == [right[binding(k)] for k in MESHES], "rendered skeleton "+str(s["index"]))
    parts = {m["id"]: m for m in s["layers"]}
    require(list(parts) == list(LAYERS) and s["shared"]["achilles"] == EDGE, "ids")
    for name, part in parts.items():
        require(part["triangles"] > 0 and part["status"]["attachments"] == "synthetic"
                and part["status"]["shape"] == "conditional_hull" and part["status"]["force"] == "none",
                "layer status")
        points = []
        for guide in model["layer"]["profiles"][name]:
            matrix = np.array(right[guide["body"]]).reshape(4,4).T
            points.append((matrix @ np.r_[guide["local"],1])[:3])
        require(np.max(np.abs(np.asarray(part["controls"])-points)) < 1e-12, "guide transform "+name)
    for name in EDGE["members"]:
        require(parts[name]["controls"][-1] == parts["achilles"]["controls"][0], "junction")


def drain(page):
    # Let the software renderer present batches before queuing more UI events.
    # Keep the browser clock and renderer unchanged.
    ok = page.evaluate("""async () => {
        const gl = document.querySelector('canvas').getContext('webgl2');
        gl.finish();
        await new Promise(resolve => requestAnimationFrame(resolve));
        return !gl.isContextLost();
    }""")
    require(ok, "WebGL context lost")


def run_keys(page, frames, model, with_contacts):
    # Drive the same Next button as the reviewer. Do not substitute renderer stubs.
    page.locator("#all").click()
    page.keyboard.press("Home")
    skeleton = []
    contacts = []
    for i, frame in enumerate(frames):
        if i:
            page.locator("#next").evaluate("b=>b.click()")
        sample = with_contacts and i in SAMPLES
        s = state(page, sample)
        if i % 8 == 0 or i == len(frames)-1:
            drain(page)
        if i % 75 == 0:
            print("visible key", i, flush=True)
        require(s["time"] == frame["t"] and s["index"] == i and s["alpha"] == 0
                and shown(s) == list(LAYERS), "on key "+str(i))
        check_pose(s, frame, model)
        skeleton.append(s["matrices"])
        if sample:
            contacts.append(s)
    require(skeleton[0] == skeleton[-1], "exact skeleton return")
    print("309 keys with layer and all guide checks passed", flush=True)
    page.locator("#bones").evaluate("b=>b.click()")
    page.keyboard.press("Home")
    for i, matrices in enumerate(skeleton):
        if i:
            page.locator("#next").evaluate("b=>b.click()")
        s = state(page)
        if i % 8 == 0 or i == len(frames)-1:
            drain(page)
        if i % 75 == 0:
            print("skeleton key", i, flush=True)
        require(s["index"] == i and s["time"] == frames[i]["t"] and
                not shown(s) and s["matrices"] == matrices, "layer-off key "+str(i))
    page.locator("#all").evaluate("b=>b.click()")
    page.keyboard.press("Home")
    print("309 keys without layer passed", flush=True)
    return contacts


def midpoints(page, frames):
    # Independent midpoint for two rigid transforms: the polar factor of the
    # rotation sum gives the half-angle rotation away from the antipodal case.
    slider = page.locator("#seek")
    peak = 0.
    for i in (0, 74, 153, 154, 201, 307):
        a, b = frames[i:i+2]
        t = (a.get("hold_until", a["t"]) + b["t"])/2
        slider.evaluate("(el,t)=>{el.value=t;el.dispatchEvent(new Event('input'))}", t)
        s = state(page)
        require(s["index"] == i and abs(s["alpha"]-.5) < 1e-10, "midpoint time")
        for key, column in zip(MESHES, s["matrices"], strict=True):
            left, right = (np.reshape(f["bones_right"][binding(key)],(4,4),order="F") for f in (a,b))
            mean = (left+right)/2
            if not np.array_equal(left, right):
                # Preserve column scales as c06 does, even for near-unit source transforms.
                a_scale, b_scale = (np.linalg.norm(m[:3,:3], axis=0) for m in (left,right))
                pair = left[:3,:3]/a_scale + right[:3,:3]/b_scale
                u, singular, vt = np.linalg.svd(pair/2)
                require(singular[-1]>.99, "unexpected midpoint rotation")
                mean[:3,:3] = (u@vt)*((a_scale+b_scale)/2)
            peak = max(peak,float(np.max(abs(mean-np.reshape(column,(4,4),order="F")))))
    require(peak < 1e-11, "rigid midpoint mismatch")
    return peak


def controls(page, frames, model):
    initial = state(page)
    check_pose(initial, frames[0], model)
    require(initial["triangles"] > 628880 and shown(initial) == list(LAYERS), "initial")
    page.locator("#bones").click()
    require(not shown(state(page)) and state(page)["matrices"] == initial["matrices"], "skeleton toggle")
    page.locator("#all").click()
    for name in LAYERS:
        row = page.locator('[data-layer="'+name+'"]')
        row.locator(".eye").click()
        require(shown(state(page)) == [k for k in LAYERS if k != name], "eye")
        row.locator(".eye").click()
        row.locator(".solo").click()
        s = state(page)
        require(shown(s) == [name] and s["selected"] == name and s["matrices"] == initial["matrices"], "isolation")
        require(page.locator(".label:visible").count() == 1 and
                page.locator('[data-tag="'+name+'"]').is_visible(), "isolated label")
        text = page.locator("#inspector").inner_text()
        require(all(t in text for t in ("Форма", "Крепления", "условные", "Сила", "не рассчитана")), "status text")
        row.locator(".solo").click()
        require(shown(state(page)) == list(LAYERS), "restore")
    page.locator("#chain").click()
    chain = state(page)
    require(shown(chain) == EDGE["members"]+["achilles"] and chain["selected"] == "achilles"
            and chain["matrices"] == initial["matrices"], "common tendon group")
    page.locator("#all").click()
    page.locator('[data-tag="tibialis_post"]').click()
    page.locator("#ghost").click()
    s = state(page)
    require(s["ghost"] and s["selected"] == "tibialis_post" and
            all((l["opacity"] == 1) == (l["id"] == s["selected"]) for l in s["layers"]), "deep layer")
    page.locator("#all").click()
    require(not state(page)["ghost"], "reset translucency")
    page.locator("#tags").click()
    require(page.locator(".label:visible").count() == 0, "hide names")
    page.locator("#tags").click()
    for view in ("back", "front", "lateral", "medial", "overview"):
        page.locator('[data-view="'+view+'"]').click()
        require(state(page)["matrices"] == initial["matrices"], "camera changed bones")
    box = page.locator("canvas").bounding_box()
    x,y = (box["x"]+box["width"]*.48,box["y"]+box["height"]*.49)
    page.mouse.move(x,y)
    page.mouse.down()
    page.mouse.move(x+95, y+55, steps=3)
    page.mouse.up()
    require(np.linalg.norm(np.array(state(page)["camera"])-initial["camera"]) > .01, "orbit")
    page.mouse.wheel(0,-150)
    deadline = time.monotonic()+15
    while state(page)["zoom"] <= 1:
        require(time.monotonic() < deadline, "wheel zoom")
        page.wait_for_timeout(80)
    page.locator("#reset").click()
    page.locator("#plus").click()
    require(state(page)["zoom"] > 1, "zoom")
    page.locator("#minus").click()
    page.locator("#full").click()
    require(state(page)["full"] and state(page)["matrices"] == initial["matrices"], "leg")
    page.locator("#full").click()
    page.locator("#info").click()
    require(page.locator("dialog").is_visible(), "info")
    page.locator("#close").click()
    bar = page.locator("#seek")
    bar.click()
    hold = state(page)
    require(2 <= hold["time"] <= 2.5, "range midpoint")
    check_pose(hold, frames[154], model)
    for t in (2, 2.05, 2.25, 2.45, 2.5, 2.6):
        bar.evaluate("(b,t)=>{b.value=t; b.dispatchEvent(new Event('input'))}",t)
        sample = state(page)
        require(sample["time"] == t and (sample["matrices"] == hold["matrices"]) == (t<=2.5), "hold and exit")
    page.keyboard.press("Home")
    page.locator("#next").click()
    page.locator("#prev").click()
    require(state(page)["time"] == 0, "manual stepping")
    page.locator("#speed").click()
    require(state(page)["speed"] == .5, "rate")
    page.locator("#speed").click()
    page.locator("#speed").click()
    page.locator("#loop").click()
    require(state(page)["loop"], "repeat toggle")
    page.locator("#loop").click()
    # Natural playback, no renderer stubs or fake time.
    page.evaluate("""() => {
        window.observed=[];
        function watch(){
          const {playing,time}=getMuscle03State();
          if(playing||time>0) observed.push(time);
          if(playing||time===0) requestAnimationFrame(watch);
        }
        watch();
    }""")
    page.locator("#play").click()
    deadline = time.monotonic()+40
    while state(page)["playing"]:
        require(time.monotonic() < deadline, "play timeout")
        page.wait_for_timeout(100)
    require(state(page)["time"] == 4.5, "play did not reach last key")
    observed = page.evaluate("observed")
    require(any(0 < t < 4.5 for t in observed) and
            state(page)["matrices"] == initial["matrices"], "natural playback and return")
    return len(observed)


def mobile(page):
    page.set_viewport_size({"width":390, "height":844})
    page.locator("#reset").click()
    page.keyboard.press("Home")
    page.locator("[data-layer=achilles] .solo").click()
    require(shown(state(page)) == ["achilles"], "portrait solo")
    require(page.evaluate("document.body.scrollWidth<=innerWidth && document.querySelector('canvas').getBoundingClientRect().top>=0"), "portrait bounds")
    page.locator("#all").click()
    require(page.locator(".label:visible").count() == 6, "portrait names")
    page.locator("#hold").click()
    require(state(page)["time"] == 2.25, "portrait hold")
    page.set_viewport_size({"width":1024, "height":768})


def run(path, dest, model, frames, with_contacts, quick):
    launch = [sys.executable, "-B", "serve.py", "--no-browser"]
    proc = subprocess.Popen(launch, cwd=dest, stdout=subprocess.PIPE, text=True)
    results = {"sha256":sha(path.read_bytes())}
    samples = []
    try:
        url = proc.stdout.readline().strip()
        require(url.startswith("http://127.0.0.1:") and url.endswith("/index.html"), "loopback")
        try:
            urlopen(url.replace("index.html","manifest.json"),timeout=4)
        except HTTPError as e:
            require(e.code == 404, "only HTML permitted")
        else:
            raise AssertionError("unexpected file access")
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM","/usr/bin/chromium"),
                                        args=["--use-angle=swiftshader","--enable-unsafe-swiftshader"])
            results["browser"] = browser.version
            trial = browser.new_page()
            try:
                trial.goto((dest/"index.html").as_uri(),timeout=30000)
                trial.locator("#loading").wait_for(state="hidden", timeout=30000)
                check_pose(state(trial),frames[0],model)
                results["file"] = "opened"
            except Error as e:
                results["file"] = str(e).split(" at ")[0][:125]
            trial.close()
            page = browser.new_page(viewport={"width":1024, "height":768})
            page.set_default_timeout(120000)
            errors, external = [], []
            page.on("pageerror",lambda err:errors.append(str(err)[:220]))
            page.on("console",lambda msg:errors.append(msg.text[:220]) if msg.type=="error" else None)

            def restrict(route):
                if route.request.url == url:
                    route.continue_()
                else:
                    external.append(route.request.resource_type)
                    route.abort()
            page.route("**/*", restrict)
            page.goto(url,timeout=60000)
            page.locator("#loading").wait_for(state="hidden", timeout=60000)
            hashes = page.evaluate("getMuscle03BoneHashes()")
            require(hashes == {row["id"]:row["sha256"] for row in model["meshes"]}, "rendered buffers")
            results["rightHashes"] = len(hashes)
            results["surfaces"] = page.evaluate((HERE/"surfaces.js").read_text())
            require(not any(r["folded"] for r in results["surfaces"]), "local orientation")
            results["naturalPlayObservations"] = controls(page, frames, model)
            results["sixMidpointMatrixMaxAbs"] = midpoints(page,frames)
            mobile(page)
            print("Play, rotation, zoom, toggles, labels, hold, portrait UI and surfaces passed", flush=True)
            if not quick:
                samples = run_keys(page,frames,model,with_contacts)
                results["renderedKeyMatrixComparisons"] = len(MESHES)*len(frames)*2
            require(not errors and not external, "console/requests "+str((errors, external))[:450])
            results.update(pageErrors=0, external=0)
            browser.close()
    finally:
        proc.terminate()
        proc.wait(timeout=10)
    if samples:
        from contacts import scan
        results["surfaceSample"] = scan(model,samples)
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("zip", type=Path)
    parser.add_argument("--c06",type=Path)
    options=parser.add_mutually_exclusive_group()
    options.add_argument("--contacts",action="store_true",help="also run the sampled VTK surface screen")
    options.add_argument("--quick",action="store_true",help="controls and geometry only, omit both complete key walks")
    a=parser.parse_args()
    with TemporaryDirectory(dir=build.REPO.parent) as root:
        model,frames = inspect_zip(a.zip,Path(root),a.c06)
        print(json.dumps(run(a.zip,Path(root),model,frames,a.contacts,a.quick),ensure_ascii=False))
