"""Offline POP author checks, using the source B+ page and both delivered tracks."""
import argparse
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import numpy as np
from playwright.sync_api import sync_playwright

from build_pop import (HERE, LAYERS, PIN, POP, ORIGINAL, assembly, original, bp, base, panels,
                       popliteus, require, scripts, sha, standing_bones)
from check import reject, drain, state, shown
from verify import local_page, launch, samples, xyz, matrix, halfway, transform
from interaction import GL

READ = (HERE/"buffers.js").read_text()
BINDING = (HERE/"binding.js").read_text()
BEFORE, AFTER = panels.TRACKS
DEEP = ("tibialis_post", *bp.flexors.ADDED, POP)


def inspect(source, target):
    src, old, model, _ = original(source)
    files = assembly(source)
    with ZipFile(target) as z:
        require(z.namelist() == list(files) and z.testzip() is None, "members and CRC")
        for name, raw in files.items():
            require(raw == z.read(name), "rebuilt file differs " + name)
    meta = json.loads(files["manifest.json"])
    require(meta["membersSHA256"] == {k: sha(v) for k, v in files.items() if k != "manifest.json"},
            "member hashes")
    require(meta["original"]["commit"] == PIN and meta["original"]["archiveSha256"] == ORIGINAL and
            meta["original"]["track"] == BEFORE and tuple(meta["tracks"][BEFORE]) == bp.LAYER_IDS and
            tuple(meta["tracks"][AFTER]) == LAYERS, "manifest inventory")
    code = scripts(files["index.html"])
    require(code[:4] == scripts(src["index.html"])[:4] and
            sha(code[4]) == meta["popliteusSha256"] and code[5] == (HERE/"viewer.js").read_bytes(),
            "unmodified renderer, model, FDL/FHL, geometry and expected POP")
    for key in ("clock", "shared", "skeleton", "pathIds", "trajectory", "c06", "blob", "septum", "transition"):
        require(meta[key] == old[key], "source field " + key)
    require(all(meta["structures"][k] == v for k, v in old["structures"].items()), "old layer status")
    extra = json.loads(code[4])
    popliteus.validate(extra)
    reject(lambda: original(target), "expected exact B+ ZIP")
    reject(lambda: popliteus.validate(dict(extra, side="L")), "POP frame")
    reject(lambda: popliteus.validate(dict(extra, profiles={**extra["profiles"], "soleus": []})), "only POP")
    for field, value in (("body", "fibula"), ("tint", 1)):
        wrong = json.loads(code[4])
        wrong["profiles"][POP][7][field] = value
        reject(lambda: popliteus.validate(wrong), "POP guide")
    wrong = json.loads(code[4])
    wrong["status"][POP]["pathIds"] = ["x"]
    reject(lambda: popliteus.validate(wrong), "POP status")

    ref = base.MOTION + ":experiments/ankle-recalibration/results/squat_frames_tripod_sup.json"
    blob = subprocess.check_output(["git", "rev-parse", ref], cwd=HERE).decode().strip()
    require(blob == base.BLOB, "wrong motion object")
    raw = subprocess.check_output(["git", "cat-file", "blob", blob], cwd=HERE)
    require(hashlib.sha1(b"blob %d\0" % len(raw) + raw).hexdigest() == blob, "motion content")
    for a, b in zip(model["frames"], json.loads(raw)["frames"], strict=True):
        require((a["t"], a["holdUntil"]) == (b["t"], b.get("hold_until")) and
                a["knee"] == b["joints"]["knee_flex_deg"] and a["phase"] == b["direction"] and
                a["matrices"] == [b["bones_right"][k] for k in base.BODIES], "original movement")

    cuts = meta["sections"]["data"]
    table = list(csv.DictReader(io.StringIO(files["sections.csv"].decode())))
    rows = {(int(r["level_pct"]), r["version"], r["mesh"]): r for r in table}
    require(len(rows) == len(table) == 120, "4 levels x 2 versions x 15 structures")
    for cut, pct in zip(cuts, (10, 25, 50, 75), strict=True):
        require(cut["percent"] == pct and cut["additional"] == (pct == 10), "slice order")
        require(cut[BEFORE] == {k: v for k, v in cut[AFTER].items() if k != POP}, "old layers in cuts")
        require(cut[AFTER][POP]["display"] == ("belly" if pct == 10 else "absent"), "POP extent")
        for v in panels.TRACKS:
            for name in panels.PARTS:
                row = rows[pct, v, name]
                require(float(row["world_Y_m"]) == cut["worldY_m"], "slice plane")
                part = cut[v].get(name)
                if part is None:
                    require(v == BEFORE and name == POP and row["area_mm2"] == "" and
                            row["graphic_type"] == "not_modelled", "missing layer")
                else:
                    require((row["code"], row["graphic_type"], float(row["area_mm2"])) ==
                            (part["code"], part["display"], part["area_mm2"]), "CSV profile")
    return src, files, model, extra, cuts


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
            print("B+ source" if source else "B+ vs B+POP", "sample", n, flush=True)
        yield sample, read(page, sample, source=source, meshes=meshes)


def check_cuts(data, model, world, faces, sheet):
    groups = ET.fromstring(sheet).findall("{*}g[@data-track]")
    require(len(groups) == 8, "panel total")
    shapes = {k: (world[k].astype(float), faces[k]) for k in world}
    shapes.update(standing_bones(model))
    knee = np.asarray(model["knee0"])
    ty = shapes["tibia"][0][:, 1]
    count, retained = 0, 0
    for j, cut in enumerate(data):
        y = ty.max() - (.10, .25, .50, .75)[j]*np.ptp(ty)
        require(y == cut["worldY_m"], "actual cut height")
        for k, v in enumerate(panels.TRACKS):
            group = groups[2*j+k]
            require((group.get("data-track"), int(group.get("data-level"))) ==
                    (v, cut["percent"]), "panel order")
            actual = {p.get("data-part"): (p.get("data-kind"), p.get("d"))
                      for p in group.findall("{*}path[@data-part]")}
            drawn = {}
            for name, d in cut[v].items():
                contours = panels.section(*shapes[name], y, knee)
                require(round(panels.area(contours), 5) == d["area_mm2"], "browser area " + name)
                if contours:
                    drawn[d["code"]] = (d["display"], panels.outline(contours))
                    count += 1
                    retained += int(v == BEFORE and j > 0)
            require(actual == drawn, "SVG shapes differ from browser buffers")
    require(count == 87 and retained == 36, "standing path inventory")
    return dict(totalPaths=count, retainedAtOriginalLevels=retained)


def topology(ix, size):
    # Consistent, two-sided, closed manifold boundary, Euler characteristic 2.
    ends = np.column_stack((ix.ravel(), np.roll(ix, -1, axis=1).ravel())).astype(int)
    edges, n = np.unique(ends, axis=0, return_counts=True)
    reverse, _ = np.unique(ends[:, ::-1], axis=0, return_counts=True)
    require(n.max() == 1 and np.array_equal(edges, reverse) and
            size - len(edges)//2 + len(ix) == 2, "POP topology")


def shape(points, ix):
    """Check the actual Float32 drawing at every sample, not a smooth substitute."""
    v = points.astype(float)
    rings = v[1:-1].reshape(-1, 32, 3)
    axis = np.vstack([v[0], np.repeat(rings.mean(axis=1), 32, axis=0), v[-1]])
    a, b, c = (v[q] for q in ix.T)
    normal = np.cross(b-a, c-a)
    radial = (v-axis)[ix].sum(axis=1)
    require((np.einsum("ij,ij->i", radial, normal) > 0).all(), "POP fold or collapsed triangle")
    volume = float(np.einsum("ij,ij->", a-v[0], normal)/6)
    require(volume > 0 and np.isfinite(volume), "POP winding")


def sweep(page, model, extra, cuts, sheet, baseline, quick, overlap):
    local = np.array([p for row in extra["profiles"][POP] for p in row.get("ring", [row["local"]])])
    frames = model["frames"]
    slots = [base.BODIES.index(r["body"]) for r in model["meshes"]]
    result = dict(binding=page.evaluate(BINDING), keys=0, midpoints=0, maxMidpointAbs=0.,
                  maxVertexResidualM=0., maxHalfStepMm=0.)
    prev, scan = None, None
    for sample, obs in series(page, model, quick, meshes=overlap):
        i, mid, _, t = sample
        require(obs["baseline"] == baseline[sample], "source B+ mismatch at sample " + str(i))
        require(obs["index"] == i and abs(obs["time"] - t) < 1e-14 and not obs["playing"] and
                abs(obs["alpha"] - (.5 if mid else 0)) < 1e-10, "sample clock " + str(i))
        require(tuple(obs["names"]) == LAYERS and obs["meshIds"] ==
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
        world = {k: xyz(v, "<f4") for k, v in zip(LAYERS, obs["xyz"], strict=True) if v}
        if prev is None:
            indices, start = obs["topology"], obs["positions"]
            faces = {k: xyz(v, "<u2") for k, v in zip(LAYERS, obs["faces"], strict=True)}
            result["cuts"] = check_cuts(cuts, model, world, faces, sheet)
            topology(faces[POP], len(local))
            result["popTriangles"] = len(faces[POP])
            if overlap:
                from new_pairs import Screen
                scan = Screen(model, faces, world)
        require(obs["topology"] == indices, "changing triangle connectivity")
        expected = transform(local, poses["tibia"])
        residual = np.max(abs(world[POP] - expected))
        result["maxVertexResidualM"] = max(result["maxVertexResidualM"], float(residual))
        require(np.array_equal(expected.astype("<f4"), world[POP]), "POP frame or vertices")
        shape(world[POP], faces[POP])
        if not quick and prev is not None:
            step = np.linalg.norm(world[POP].astype(float) - prev, axis=1).max()
            result["maxHalfStepMm"] = max(result["maxHalfStepMm"], float(step*1000))
        if scan:
            scan.sample(mid, poses, world)
        prev = world[POP]
    require(obs["positions"] == start and obs["time"] == 4.5, "return to identical vertices")
    require(result["keys"] + result["midpoints"] == len(baseline) and
            (result["keys"], result["midpoints"]) == ((7, 6) if quick else (309, 308)), "sample count")
    if quick:
        del result["maxHalfStepMm"]
    if scan:
        result["screen"] = scan.summary()
    return result


def verify(args):
    src, files, model, extra, cuts = inspect(args.original, args.archive)
    result = dict(archiveSha256=sha(args.archive.read_bytes()), quick=args.quick)
    print("Verified CRC, rebuild, all 309 motion keys, members and negative controls", flush=True)
    with sync_playwright() as pw:
        browser = launch(pw)
        result["browser"] = browser.version
        with local_page(browser, src, model) as page:
            baseline = dict(series(page, model, args.quick, source=True))
        with local_page(browser, files, model) as page:
            result["gl"] = page.evaluate(GL)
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
    parser.add_argument("--overlap", action="store_true", help="VTK, POP against bones and neighbors")
    parser.add_argument("--quick", action="store_true", help="smoke test of 13 samples only")
    os.umask(0o077)
    verify(parser.parse_args())
