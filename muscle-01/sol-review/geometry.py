"""Pinned TA review convention, extended to three unmodified right SOL buffers."""
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import zipfile

import numpy as np

ROOT = Path(__file__).resolve().parent
BASE = "af08353e9637fe28960a8a49901f4639961afc4b"
BINDINGS = "549b20319684e2c0ab9896b0785566f40f0e5c22"
ATLAS = "89238d8e1c87b0c94fe23db3c7b277b44e0b4265"
ARCHIVE = "f14ab3a97cd7adf035d8177727397bee6e1907ad86f68e03a3699db92f3fd2ba"
TRAJECTORY = "30e58d4082af49b1647e159bde86184be10ba068"
FRAME_BLOB = "32fddda70e3eb37564056fca8379eb5fd3e0b125"
BONES = ("tibia", "fibula", "calcaneus")
VIEWS = {
    # Screen right, screen up in standing coordinates. Cross product points to camera.
    "posterior": [[0, 0, 1], [0, 1, 0]],
    "medial": [[-1, 0, 0], [0, 1, 0]],
    "lateral": [[1, 0, 0], [0, 1, 0]],
    "anterior": [[0, 0, -1], [0, 1, 0]],
    "superior": [[0, 0, 1], [1, 0, 0]],
    "inferior": [[0, 0, -1], [1, 0, 0]],
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def git(*args):
    p = subprocess.run(["git", *args], cwd=ROOT, capture_output=True,
                       env={**os.environ, "GIT_NO_LAZY_FETCH": "1", "GIT_NO_REPLACE_OBJECTS": "1"})
    require(p.returncode == 0, p.stderr.decode(errors="replace").strip() + " (see README for fetch)")
    return p.stdout


def pinned(commit, path, expected):
    require(git("rev-parse", commit + ":" + path).decode().strip() == expected, "blob " + path)
    return json.loads(git("cat-file", "blob", expected))


def matrix(a):
    m = np.reshape(a, (4, 4), order="F")
    r = m[:3, :3]
    require(np.isfinite(m).all() and np.allclose(m[3], [0, 0, 0, 1]) and
            np.max(abs(r.T @ r - np.eye(3))) < 1e-7 and np.linalg.det(r) > 0, "rigid frame")
    return m


def decode(raw, bone):
    require(sha(raw) == bone["positionsF32LESha256"], "positions SHA-256")
    v = np.frombuffer(raw, "<f4").reshape(-1, 3)
    require(len(v) == bone["vertices"] and len(v) % 3 == 0 and np.isfinite(v).all(), "positions")
    buf = io.BytesIO()
    np.save(buf, v, allow_pickle=False)
    require(sha(buf.getvalue()) == bone["npySha256"], "NPY SHA-256")
    return v.reshape(-1, 3, 3)


def load():
    inv = pinned(BASE, "muscle-01/bindings/right.json", BINDINGS)
    require(inv["units"] == "m" and inv["layout"] == "column-major 4x4, column vectors", "units/layout")
    require(inv["refs"]["atlas"] == ATLAS and inv["refs"]["trajectory"] == TRAJECTORY, "refs")
    require(b"Creative Commons Attribution 4.0" in git("show", ATLAS + ":CT-SOURCE.txt"), "license")
    data = pinned(TRAJECTORY, "experiments/ankle-recalibration/results/squat_frames_tripod_sup.json", FRAME_BLOB)
    frame = data["frames"][0]
    require(data["schema"]["frame"] == inv["frame"] and frame["t"] == 0, "standing frame")
    archive = git("show", ATLAS + ":ct-ankle-atlas.zip")
    require(sha(archive) == ARCHIVE, "atlas SHA-256")
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        html = z.read("ct-ankle-atlas.html").decode()
    atlas = json.loads(html.split('id="atlas-data">')[1].split("</script>")[0])
    meshes = atlas["sides"]["r"]["meshes"]
    info, triangles = {}, {}
    for name in BONES:
        b = inv["bones"][name]
        rig = "calcn_r" if name == "calcaneus" else "tibia_r"
        require((b["mesh"], b["body"], b["rigBody"], b["side"], b["rigidProxy"]) ==
                (name.upper() + "_RIGHT.stl", name, rig, "R", False), name + " identity")
        pose = inv["bodies"][name]
        require(pose["localToStanding"] == frame["bones_right"][name], name + " standing axes")
        require(np.max(abs(matrix(pose["standingToLocal"]) @ matrix(pose["localToStanding"]) -
                           np.eye(4))) < 1e-10, name + " inverse")
        matrix(b["referenceToLocal"])
        mesh, = [m for m in meshes if m["id"] == b["mesh"]]
        require(mesh["positionsSha256"] == b["positionsF32LESha256"], name + " atlas identity")
        triangles[name] = decode(base64.b64decode(mesh["positionsF32LE"], validate=True), b)
        info[name] = dict(mesh=b["mesh"], body=name, rigBody=rig, rigidProxy=False,
                          mesh_sha256=b["positionsF32LESha256"], npySha256=b["npySha256"],
                          local=b["local"], faceCount=len(triangles[name]), **pose,
                          referenceToLocal=b["referenceToLocal"], method=b["method"],
                          approximateReference=name == "calcaneus",
                          inSampleFitMm=inv["calcaneusInSampleMm"] if name == "calcaneus" else None,
                          heldOutMm=None, uncertaintyMm=None, registration=None)
    meta = dict(schema="SOL-review/1", status="CANDIDATES_ONLY", side="R", units="m",
                indexing="zero-based, original triangle k = XYZ rows 3k,3k+1,3k+2, float32 LE",
                layout=inv["layout"], world=inv["frame"], frameIndex=0, views=VIEWS, bones=info,
                source=dict(bindingsCommit=BASE, bindingsBlob=BINDINGS, atlas=ATLAS,
                            zipSha256=ARCHIVE, trajectory=TRAJECTORY, trajectoryBlob=FRAME_BLOB,
                            credit=inv["credit"], license="https://creativecommons.org/licenses/by/4.0/",
                            dataset="https://huggingface.co/datasets/BoneHub/visible-human-3d-models"))
    return meta, triangles
