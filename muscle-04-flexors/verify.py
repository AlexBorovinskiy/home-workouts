"""Local author checks. Use only a newly built private archive and the exact B input."""
import argparse
from base64 import b64decode
from contextlib import contextmanager
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.request import urlopen
import xml.etree.ElementTree as ET
from zipfile import ZipFile

import numpy as np
from playwright.sync_api import sync_playwright

from package import (HERE, BASE, LAYER_IDS, base, flexors, plate, original, assemble, scripts,
                     require, sha, validate_overlay)
from check import drain, reject, state, shown

READ = (HERE / "read.js").read_text()
ADDED = flexors.ADDED
DEEP = ("tibialis_post", *ADDED)


def inspect(path, source):
    src, old, model = original(source)
    with ZipFile(source) as z:
        src["manifest.json"] = z.read("manifest.json")
    require(json.loads(src["manifest.json"]) == old, "source manifest")
    files = assemble(source)
    with ZipFile(path) as z:
        require(z.namelist() == list(files) and z.testzip() is None, "file list or CRC")
        for name, value in files.items():
            require(z.read(name) == value, "rebuild mismatch " + name)
    meta = json.loads(files["manifest.json"])
    require({k: sha(v) for k, v in files.items() if k != "manifest.json"} ==
            meta["membersSHA256"], "member digests")
    three, data, ext, geo, app = scripts(files["index.html"])
    require([three, data, geo] == scripts(src["index.html"])[:3] and
            sha(data) == old["modelJsonSha256"] and sha(ext) == meta["overlaySha256"] and
            app == (HERE / "viewer.js").read_bytes(), "base model or program changed")
    extra = json.loads(ext)
    validate_overlay(extra)
    reject(lambda: original(path), "expected exact original")
    reject(lambda: validate_overlay(dict(extra, side="L")), "overlay frame")
    reject(lambda: validate_overlay(dict(extra, profiles={**extra["profiles"], "popliteus": []})),
           "only FDL and FHL")
    wrong = json.loads(ext)
    wrong["profiles"][flexors.FHL][10]["body"] = "tibia"
    reject(lambda: validate_overlay(wrong), "guide")

    # Also compare against the original right-side motion object, independently
    # of the hashes of the packaged JSON. No data are written back to Git.
    ref = base.MOTION + ":experiments/ankle-recalibration/results/squat_frames_tripod_sup.json"
    blob = subprocess.check_output(["git", "rev-parse", ref], cwd=HERE).decode().strip()
    require(blob == base.BLOB, "wrong motion object")
    raw = subprocess.check_output(["git", "cat-file", "blob", blob], cwd=HERE)
    require(hashlib.sha1(b"blob %d\0" % len(raw) + raw).hexdigest() == blob, "motion object bytes")
    for a, b in zip(model["frames"], json.loads(raw)["frames"], strict=True):
        require((a["t"], a["holdUntil"]) == (b["t"], b.get("hold_until")) and
                a["matrices"] == [b["bones_right"][k] for k in base.BODIES], "original keys")

    summary = meta["sections"]
    table = list(csv.DictReader(io.StringIO(files["sections.csv"].decode())))
    rows = {(int(r["level_pct"]), r["version"], r["mesh"]): r for r in table}
    require(len(rows) == len(table) == 84, "3 levels x 2 versions x 14 structures")
    for cut in summary["data"]:
        for v in plate.TRACKS:
            for name in plate.PARTS:
                row = rows[cut["percent"], v, name]
                require(float(row["world_Y_m"]) == cut["worldY_m"], "slice plane")
                part = cut[v].get(name)
                if part is None:
                    require(v == "B" and name in ADDED and row["area_mm2"] == "" and
                            row["graphic_type"] == "not_modelled", "missing layer")
                else:
                    require((row["code"], row["graphic_type"], float(row["area_mm2"])) ==
                            (part["code"], part["display"], part["area_mm2"]), "CSV profile")
    return src, files, model, extra, summary["data"]


@contextmanager
def local_page(browser, files, model):
    # Only verified members are loaded. The public file tree is empty except
    # for index.html. All Playwright requests other than this URL are denied.
    with TemporaryDirectory() as root:
        for name in ("index.html", "serve.py", "manifest.json"):
            (Path(root) / name).write_bytes(files[name])
        proc = subprocess.Popen([sys.executable, "-B", "serve.py", "--no-browser"], cwd=root,
                                stdout=subprocess.PIPE, text=True)
        page = browser.new_page(viewport={"width": 390, "height": 740})
        try:
            url = proc.stdout.readline().strip()
            require(url.startswith("http://127.0.0.1:") and url.endswith("/index.html"), "loopback")
            try:
                urlopen(url.replace("index.html", "manifest.json"), timeout=4)
            except HTTPError as error:
                require(error.code == 404, "only index.html should be served")
            else:
                raise AssertionError("exposed manifest")
            errors = []

            def restrict(route):
                if route.request.url == url:
                    route.continue_()
                else:
                    errors.append("unexpected request " + route.request.resource_type)
                    route.abort()

            page.on("pageerror", lambda e: errors.append(str(e)[:160]))
            page.on("console", lambda m: errors.append(m.text[:160]) if m.type == "error" else None)
            page.route("**/*", restrict)
            page.set_default_timeout(60000)
            page.goto(url)
            page.locator("#loading").wait_for(state="hidden")
            require(page.evaluate("getMuscle04BoneHashes()") ==
                    {m["id"]: m["sha256"] for m in model["meshes"]}, "rendered bones")
            yield page
            drain(page)
            require(not errors, "browser errors " + str(errors[:4]))
        finally:
            page.close()
            proc.terminate()
            proc.wait()


def samples(frames, quick):
    # Keep both the last descent key (2 s) and first moving half-step after
    # the 2.5 s release. The stationary part is checked separately in the UI.
    if quick:
        yield (0, False, "start", 0)
        for i in (0, 76, 153, 154, 230, 307):
            a, b = frames[i:i+2]
            yield (i, True, "seek", ((a["holdUntil"] or a["t"]) + b["t"]) / 2)
            yield (i+1, False, "next", b["t"])
        return
    for i, a in enumerate(frames):
        yield (i, False, "next" if i else "start", a["t"])
        if i+1 < len(frames):
            yield (i, True, "seek", ((a["holdUntil"] or a["t"]) + frames[i+1]["t"]) / 2)


def read(page, sample, source=False, meshes=False):
    i, mid, action, t = sample
    return page.evaluate(READ, dict(action=action, time=t, source=source, meshes=meshes,
                                    first=not i and not mid))


def series(page, model, quick, source=False, meshes=False):
    page.locator("#all").evaluate("(el)=>el.click()")
    require(state(page)["time"] == 0, "start at zero")
    for n, sample in enumerate(samples(model["frames"], quick)):
        if n % 8 == 0:
            drain(page)
        if n % 50 == 0:
            print("Source B" if source else "B and B+", "sample", n, flush=True)
        yield sample, read(page, sample, source=source, meshes=meshes)


def matrix(column):
    return np.reshape(column, (4, 4), order="F")


def halfway(left, right):
    # Independent polar rotation halfway along a short arc, preserving the
    # source's per-column scales and linear translation.
    if left == right:
        return matrix(left)
    a, b = matrix(left), matrix(right)
    sa, sb = (np.linalg.norm(m[:3, :3], axis=0) for m in (a, b))
    u, d, vt = np.linalg.svd((a[:3, :3] / sa + b[:3, :3] / sb) / 2)
    require(d.min() > .99, "rotation midpoint")
    mean = (a+b)/2
    mean[:3, :3] = (u @ vt) * ((sa+sb)/2)
    return mean


def xyz(buf, fmt):
    return np.frombuffer(b64decode(buf, validate=True), fmt).reshape(-1, 3)


def transform(points, m):
    return points @ m[:3, :3].T + m[:3, 3]


def check_cuts(data, model, world, faces, sheet):
    groups = ET.fromstring(sheet).findall("{*}g[@data-track]")
    require(len(groups) == 6, "panel total")
    pts, ix = dict(world), dict(faces)
    for row in model["meshes"][:2]:
        vertices, ix[row["mesh"]] = base.unpack(row)
        col = model["frames"][0]["matrices"][base.BODIES.index(row["body"])]
        pts[row["mesh"]] = transform(vertices, matrix(col))
    knee = np.asarray(model["knee0"])
    ty = pts["tibia"][:, 1]
    count = 0
    for j, cut in enumerate(data):
        y = ty.max() - .25*(j+1)*np.ptp(ty)
        require(y == cut["worldY_m"], "actual cut height")
        for k, v in enumerate(plate.TRACKS):
            group = groups[2*j+k]
            require((group.get("data-track"), int(group.get("data-level"))) ==
                    (v, cut["percent"]), "panel order")
            actual = {p.get("data-part"): (p.get("data-kind"), p.get("d"))
                      for p in group.findall("{*}path[@data-part]")}
            drawn = {}
            for name, d in cut[v].items():
                contours = plate.section(pts[name].astype(float), ix[name], y, knee)
                require(round(plate.area(contours), 5) == d["area_mm2"], "browser area " + name)
                if contours:
                    drawn[d["code"]] = (d["display"], plate.outline(contours))
                    count += 1
            require(actual == drawn, "SVG shapes do not match browser buffers")
    return count


def sweep(page, model, extra, cuts, sheet, baseline, quick, overlap):
    # The original orientation and topology proof runs separately from
    # comparisons of the actual rendered buffers. Add only the two profiles
    # to the test's own copy of the input, without modifying either player.
    test = (BASE / "surfaces.js").read_text()
    marker = "const T=window.THREE"
    require(test.count(marker) == 1, "original surface proof")
    test = test.replace(marker, "Object.assign(layer.profiles,JSON.parse("
                        "document.getElementById('flexors').textContent).profiles);\n  " + marker)
    geometry = page.evaluate(test)
    require(tuple(r["name"] for r in geometry) == LAYER_IDS and
            not any(r["folded"] or r["zeroArea"] for r in geometry), "surface orientation")

    local = {k: np.array([p for row in rows for p in row.get("ring", [row["local"]])])
             for k, rows in extra["profiles"].items()}
    frames = model["frames"]
    slots = [base.BODIES.index(r["body"]) for r in model["meshes"]]
    result = dict(newSurfaces=geometry[-2:], keys=0, midpoints=0, maxMidpointAbs=0.,
                  maxVertexResidualM=0., maxHalfStepMm={k: 0. for k in ADDED})
    prev = None
    scan = None
    for sample, obs in series(page, model, quick, meshes=overlap):
        i, mid, _, t = sample
        require(obs["baseline"] == baseline[sample], "source B mismatch at sample " + str(i))
        require(obs["index"] == i and abs(obs["time"] - t) < 1e-14 and not obs["playing"] and
                abs(obs["alpha"] - (.5 if mid else 0)) < 1e-10, "sample clock " + str(i))
        require(tuple(obs["names"]) == LAYER_IDS and obs["meshIds"] ==
                [r["id"] for r in model["meshes"]], "browser inventory")
        poses = {r["body"]: matrix(col) for r, col in zip(model["meshes"], obs["matrices"], strict=True)}
        if mid:
            result["midpoints"] += 1
            targets = [halfway(a, b) for a, b in zip(frames[i]["matrices"],
                       frames[i+1]["matrices"], strict=True)]
            for h, column in zip(slots, obs["matrices"], strict=True):
                err = np.max(abs(targets[h] - matrix(column)))
                result["maxMidpointAbs"] = max(result["maxMidpointAbs"], float(err))
                require(err < 1e-11, "midpoint matrix " + str(i))
        else:
            result["keys"] += 1
            require(obs["time"] == t and obs["alpha"] == 0 and
                    obs["matrices"] == [frames[i]["matrices"][h] for h in slots],
                    "exact key " + str(i))

        world = {k: xyz(v, "<f4") for k, v in zip(LAYER_IDS, obs["xyz"], strict=True) if v}
        if prev is None:
            topology, start = obs["topology"], obs["positions"]
            faces = {k: xyz(v, "<u2") for k, v in zip(LAYER_IDS, obs["faces"], strict=True)}
            result["nonemptyPaths"] = check_cuts(cuts, model, world, faces, sheet)
            if overlap:
                from overlap import Screen
                scan = Screen(model, faces, world)
        require(obs["topology"] == topology, "changing triangle connectivity")
        for name in ADDED:
            expected = transform(local[name], poses[flexors.BODIES[name]])
            residual = np.max(abs(world[name] - expected))
            result["maxVertexResidualM"] = max(result["maxVertexResidualM"], float(residual))
            require(np.array_equal(expected.astype("<f4"), world[name]), "incorrect bone frame " + name)
            if not quick and prev is not None:
                step = np.linalg.norm(world[name].astype(float) - prev[name], axis=1).max()
                result["maxHalfStepMm"][name] = max(result["maxHalfStepMm"][name], float(step*1000))
        if scan:
            scan.sample(mid, poses, world)
        prev = world
    require(obs["positions"] == start and obs["time"] == 4.5, "return to identical vertices")
    require(result["keys"] + result["midpoints"] == len(baseline) and
            (result["keys"], result["midpoints"]) == ((7, 6) if quick else (309, 308)), "sample count")
    if quick:
        del result["maxHalfStepMm"]
    if scan:
        result["screen"] = scan.summary()
    return result


def launch(pw):
    return pw.chromium.launch(executable_path=os.getenv("CHROMIUM", "/usr/bin/chromium"),
                              args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader"])


def verify(args):
    src, files, model, extra, cuts = inspect(args.archive, args.original)
    result = dict(archiveSha256=sha(args.archive.read_bytes()), quick=args.quick)
    print("CRC, exact rebuild, 309 right poses, source digests and negative controls passed", flush=True)
    with sync_playwright() as pw:
        browser = launch(pw)
        result["browser"] = browser.version
        with local_page(browser, src, model) as page:
            baseline = dict(series(page, model, args.quick, source=True))
        with local_page(browser, files, model) as page:
            result["comparison"] = sweep(page, model, extra, cuts, files["SECTIONS.svg"],
                                         baseline, args.quick, args.overlap)
        browser.close()
    print(json.dumps(result, indent=2))
    if args.overlap:
        require(not result["comparison"]["screen"]["boneHits"], "bone intersection or nesting")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original", type=Path)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--overlap", action="store_true", help="VTK, new shells against bones and neighbors")
    parser.add_argument("--quick", action="store_true", help="smoke test of 13 samples only")
    os.umask(0o077)
    verify(parser.parse_args())
