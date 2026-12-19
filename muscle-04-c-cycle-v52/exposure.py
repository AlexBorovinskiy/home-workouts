"""Centroid occlusion in a synchronized 31-mesh scene. This is a screen, not Play or perceptibility."""
from contextlib import contextmanager
import ctypes as ct
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np

from base52 import HEADS, HERE, ci, require, sha, world
from visibility51 import ATTRIBUTION_MM, nearest
from views5 import projection
from geometry import mm
from audit52 import canonical

EYES = dict(lateral=[0, 0, 1], posterolateral=[-1, 0, 1],
            posterior=[-1, 0, 0], posteromedial=[-1, 0, -1], medial=[0, 0, -1],
            anteromedial=[1, 0, -1], anterior=[1, 0, 0], anterolateral=[1, 0, 1])


@contextmanager
def kernel():
    with TemporaryDirectory() as tmp:
        path = Path(tmp)/"rays.so"
        subprocess.run(["gcc", "-O3", "-ffp-contract=off", "-shared", "-fPIC",
                        "-o", str(path), str(HERE/"rays.c"), "-lm"], check=True)
        so = ct.CDLL(str(path))
        so.rays.restype = ct.c_int
        arr = np.ctypeslib.ndpointer(dtype=np.float64, flags="C_CONTIGUOUS")
        so.rays.argtypes = [ct.c_int, ct.c_int, arr, arr, arr,
                            np.ctypeslib.ndpointer(dtype=np.int32, flags="C_CONTIGUOUS")]
        yield so


def fronts(so, probes, triangles):
    p = np.ascontiguousarray(probes, dtype=float)
    t = np.ascontiguousarray(triangles, dtype=float)
    require(p.shape == (len(p), 3) and t.shape == (len(t), 3, 3)
            and np.isfinite(p).all() and np.isfinite(t).all(), "ray-format")
    z, i = np.empty(len(p)), np.empty(len(p), np.int32)
    require(so.rays(len(p), len(t), p, t, z, i) == 0, "ray-grid")
    return z, i


def scene(q, sid):
    state = q.states[sid]["F64"]
    models = {**{k: state[k] for k in HEADS}, **state, **world(q, sid)}
    require(len(models) == 31, "scene-count")
    return models


def screen(q, sid, so, reference=False):
    models = scene(q, sid)
    lengths = [len(x.F) for x in models.values()]
    n = sum(lengths[:2])
    require(lengths[:2] == [5120, 5120], "head-layout")
    vertices = np.vstack([mm(x) for x in models.values()])
    offsets = np.r_[0, np.cumsum([len(x.V) for x in models.values()])[:-1]]
    faces = np.vstack([obj.F+i for obj, i in zip(models.values(), offsets, strict=True)])
    tags = []
    for eye in EYES.values():
        triangles = (vertices @ projection(eye))[faces]
        p = triangles[:n].mean(axis=1)
        z, pos = fronts(so, p, triangles)
        if reference:
            for i in np.linspace(0, n-1, 13, dtype=int):
                require(nearest(p[i], triangles) == z[i], "ray-reference")
        winners = np.searchsorted(np.cumsum(lengths), pos, side="right")+1
        visible = (z <= p[:, 2]+ATTRIBUTION_MM)
        unknown = (z < p[:, 2]-ATTRIBUTION_MM)
        tags.append(np.where(unknown, 255, np.where(visible, 0, winners)).astype("u1"))
    return np.stack(tags).reshape(len(EYES), 2, -1)


def eligible(q, sid, tags):
    """A vertex is a candidate if a centroid of at least one incident face is exposed."""
    out = {}
    for j, k in enumerate(HEADS):
        obj = q.source[sid][k]
        flags = np.zeros((len(EYES), len(obj.V)), bool)
        for mask, occlusion in zip(flags, tags[:, j], strict=True):
            mask[obj.F[occlusion == 0]] = True
        out[k] = np.packbits(flags, axis=0, bitorder="little")[0]
    return out


def all_views(q):
    folder = q.root/"visibility"
    folder.mkdir(mode=0o700, exist_ok=True)
    cache = {}
    with kernel() as so:
        for i, sid in enumerate(q.unique.values()):
            models = scene(q, sid)
            binding = dict(meshes=[[k, sha(v.F.tobytes()), sha(v.V.tobytes())] for k, v in models.items()],
                           angles=list(EYES.items()), attr=ATTRIBUTION_MM,
                           observer=[sha((HERE/n).read_bytes()) for n in ("rays.c", "exposure.py")])
            name = folder/(sid+"-"+sha(canonical(binding))+".bin")
            if not name.exists():
                raw = screen(q, sid, so, sid in ("k154", "k000", "m091")).tobytes()
                with name.open("xb") as f:
                    f.write(bytes.fromhex(sha(raw))+raw)
            blob = name.read_bytes()
            require(sha(blob[32:]) == blob[:32].hex(), "ray-digest")
            tags = np.frombuffer(blob[32:], "u1").reshape(len(EYES), 2, 5120)
            cache[sid] = dict(visible=eligible(q, sid, tags), tags=tags, digest=sha(blob))
            if i % 100 == 0:
                print("views", i, sid, flush=True)
    return {s: cache[q.reps[s]] for s in q.poses}
