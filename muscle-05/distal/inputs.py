"""Read-only R1 audit. There is no alternate source, network, builder or ZIP output."""
from __future__ import annotations

import io
import json
import math
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile

import numpy as np

from contacts import Bone, TIP, Zones, require

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from seek2 import (B_REPLAY, CAP_THIRDS, PATELLA, PINS, SEEK2, SOURCE, Seek2,
                   clock, encode, sha)
from fit import CAP, fit
from screen import closed_topology

R1 = "c9af1f2404dee1e8ba4f034b20b8d48bb908e9a7"
R1_SHA = "e643f332fcceb47ba3bfd7622811615452725d627dabe405e6c0c0f58575bd3d"
R1_BYTES = 56_160_615
LAYER = "dc7c8943db39707f8fb4a3330c0aaa1519c9913d7a08c6c40cd143d8f02f6d6f"
REGISTRY = "706246db7fbc381975ff898ee76f497c79c0ee3f27d0f6b300c4930c7acefbbf"
IDS = ("VL", "VM", "VI")
FACE_IDS = {k: CAP_THIRDS[CAP[k]][1] for k in IDS}
ROOT_FILES = ("seek2.py", "fit.py", "path.js", "section.js")
SCREEN = "858d84727f92cd838a97951cd7c9f299bfa9b76b71d1ef0fb96b4ccd79b6489f"


def agree(a, b):
    """Allow arithmetic roundoff across NumPy builds, never replace ZIP values."""
    if isinstance(a, dict):
        return isinstance(b, dict) and a.keys() == b.keys() and all(agree(v, b[k]) for k, v in a.items())
    if isinstance(a, list):
        return isinstance(b, list) and len(a) == len(b) and all(agree(x, y) for x, y in zip(a, b))
    if isinstance(a, (float, int)):
        return type(b) in (float, int) and math.isclose(a, b, rel_tol=0, abs_tol=1.e-10)
    return a == b


def check_recipe(blob, native):
    prefix = b"window.M05_PRIVATE = "
    require(blob.startswith(prefix) and blob.endswith(b";\n"), "inert R1 recipe")
    data = json.loads(blob[len(prefix):-2])
    legend = data["legend"]
    require(data["side"] == legend["side"] == "right" and
            legend["registrySha256"] == REGISTRY, "registry and side")
    rows = legend["coverage"]
    require(len(rows) == 14 and sum(r["coverage"] == "deferred" for r in rows) == 11 and
            {r["display"] for r in rows if r["coverage"] == "provisional_volume"} == set(IDS),
            "provisional structures")
    for row in rows:
        status = row["status"]
        require(all(status[k] == "UNKNOWN" for k in ("shape_source", "path_donor",
                     "proximal_attachment_donor", "distal_attachment_donor")) and
                status["force_calculation"] == "not_available" and
                status["activation_display"] == "forbidden_from_length", "provenance changed")
    recipe = data["fit"]
    require(tuple(m["id"] for m in recipe["members"]) == IDS and agree(native, recipe),
            "R1 recipe and native fit disagree")
    return recipe


def read_originals(source_path, r1_path):
    require(r1_path.is_file() and r1_path.stat().st_size == R1_BYTES, "exact R1 size required")
    raw = r1_path.read_bytes()
    require(sha(raw) == R1_SHA, "exact R1 SHA-256 required")
    # Seek2 authenticates the source before parsing, then validates B, original
    # face order, support hashes, three mask hashes and negative parent controls.
    source = Seek2(source_path)
    with ZipFile(io.BytesIO(raw)) as archive, ZipFile(io.BytesIO(source.raw)) as original:
        require(len(archive.namelist()) == len(set(archive.namelist())) == 31 and
                archive.testzip() is None, "R1 members or CRC")
        aliases = {"index.html": "seek2.html", "START-RU.txt": "seek2-START-RU.txt"}
        require(all(archive.read(aliases.get(k, k)) == original.read(k) for k in original.namelist()),
                "source and R1 content differ")
        manifest = json.loads(archive.read("m05-manifest.json"))
        require(manifest["sourceCommit"] == SOURCE and manifest["sourceSha256"] == SEEK2 and
                manifest["sourceReplayB"] == B_REPLAY and manifest["registrySha256"] == REGISTRY and
                manifest["side"] == "right" and manifest["keys"] == 571 and
                tuple(manifest["visible"]) == IDS and manifest["donorAttachments"] == "UNKNOWN",
                "R1 provenance")
        files = {k: (HERE.parent/k).read_bytes() for k in ROOT_FILES}
        require(all(sha(v) == manifest["builderFilesSha256"][k] for k, v in files.items()) and
                sha((HERE.parent/"screen.py").read_bytes()) == SCREEN, "wrong R1 module version")
        layer = archive.read("m05-layer.js")
        require(sha(layer) == LAYER and layer.startswith(files["section.js"]+b"\n"+files["path.js"]+b"\n"),
                "bundled JS origin")
        blob = archive.read("m05-recipe.js")
        require(sha(blob) == manifest["newMembers"]["m05-recipe.js"], "R1 recipe identity")
        recipe = check_recipe(blob, fit(source))
        three = original.read("three-offline.js")
        require(sha(three) == PINS["three-offline.js"], "wrong interpolation dependency")
    return source, recipe, three.decode(), sha(blob)


def plan(frames):
    times = clock(frames)
    rows = [(f["t"], "key") for f in frames]
    rows += [((a.get("holdUntil", a["t"])+b["t"])/2, "midpoint")
             for a, b in zip(frames, frames[1:])]
    rows += [(2.25, "hold"), (2.5, "hold")]
    require(len(rows) == len(set(t for t, _ in rows)) == 1143, "clock coverage")
    result = []
    for t, kind in sorted(rows):
        i = int(times.searchsorted(t, side="right"))-1
        a, b = frames[i], frames[min(i+1, 570)]
        leave = a.get("holdUntil", a["t"])
        u = 0 if t <= leave else (t-leave)/(b["t"]-leave)
        require(0 <= u < 1 and (kind != "midpoint" or abs(u-.5) < 1.e-10), "hold-aware midpoint")
        phase = "stance" if t == 0 else "descent" if t < 2 else "hold" if t <= 2.5 else \
                "ascent" if t < 4.5 else "return"
        def interp(k):
            return a[k]+u*(b[k]-a[k])
        result.append(dict(kind=kind, t=t, i=i, alpha=u, phase=phase,
                           knee=interp("kneeFlexDeg"), depth=interp("pelvisDropMm")))
    return result


def emit(recipe, frames, rows, three, patella: Bone, ids):
    require(patella.closed and len(rows), "closed patella and times required")
    payload = dict(recipe=recipe, frames=frames, times=[p["t"] for p in rows], three=three,
                   faceIds=ids, obstacle=dict(points=patella.points.tolist(),
                   triangles=patella.faces.tolist(), closed=True))
    run = subprocess.run(["node", str(HERE/"emit.cjs")], input=encode(payload),
                         capture_output=True, timeout=600)
    require(run.returncode == 0, "Node loft, projection or input contract failed")
    data = io.BytesIO(run.stdout)
    header = json.loads(data.readline())
    require((header["count"], header["sides"], header["rings"]) == (len(rows), 24, 67),
            "loft sizes")
    zones = Zones.of(closed_topology(header["index"], TIP+1))

    def array(dtype, shape):
        count = np.dtype(dtype).itemsize*math.prod(shape)
        p = np.frombuffer(data.read(count), dtype=dtype).reshape(shape)
        require(np.isfinite(p).all(), "nonfinite JS output")
        return p

    for row in rows:
        header = json.loads(data.readline())
        expected = {k: v for k, v in row.items() if k != "kind"}
        require(agree(expected, header["clock"]), "time, phase, angle or depth changed")
        poses = array("<f8", (160, 4, 4)).swapaxes(-1, -2)
        if not row["alpha"]:
            require(np.array_equal(poses.swapaxes(-1, -2).reshape(160, 16),
                                   frames[row["i"]]["matrices"]), "saved skeleton pose changed")
        require(np.all(poses[:, 3] == [0, 0, 0, 1]), "skeleton matrix layout")
        stats = header["stats"]
        require(len(stats) == 3 and stats[0]["reason"] == "control only", "VL changed")
        baseline = [array("<f4", (TIP+1, 3)) for _ in IDS]
        draft = [array("<f4", (TIP+1, 3)) if not s["reason"] else None for s in stats]
        require(draft[0] is None, "VL must be a control")
        yield row, poses, zones, baseline, draft, stats
    require(not data.read(1), "unexpected JS bytes")
