"""Orthographic visibility of paired face centroids, plus a posterior outline comparison."""
from collections import Counter
import numpy as np

from v51_io import GL, ci, require
from geometry import mm
from shape51 import WINDOWS, mask
from views5 import projection, unit

ATTRIBUTION_MM = 1e-4
DRAW = ("C", "v4", "v5", "F64")


def camera(source, name):
    k = WINDOWS[name][0]
    s = source[k]
    idx = mask(s, name)
    pts = mm(s)[idx]
    delta = pts - 1000*s.C[s.ids[idx, 1]]
    return pts.mean(0), unit(delta.mean(0)), np.flatnonzero(idx[s.F].all(1))


def nearest(p, triangles):
    """Highest z above the same projected (x,y) station, observer at positive infinity."""
    u, v = p[:2]
    a, b, c = triangles.transpose(1, 0, 2)
    keep = ((np.minimum(np.minimum(a[:, 0], b[:, 0]), c[:, 0]) <= u)
            & (np.maximum(np.maximum(a[:, 0], b[:, 0]), c[:, 0]) >= u)
            & (np.minimum(np.minimum(a[:, 1], b[:, 1]), c[:, 1]) <= v)
            & (np.maximum(np.maximum(a[:, 1], b[:, 1]), c[:, 1]) >= v))
    if not keep.any():
        return -np.inf
    a, b, c = a[keep], b[keep], c[keep]
    x, y, z = b-a, c-a, p-a
    det = x[:, 0]*y[:, 1]-x[:, 1]*y[:, 0]
    valid = det != 0
    r = np.divide(z[:, 0]*y[:, 1]-z[:, 1]*y[:, 0], det, where=valid, out=np.zeros_like(det))
    s = np.divide(x[:, 0]*z[:, 1]-x[:, 1]*z[:, 0], det, where=valid, out=np.zeros_like(det))
    hit = valid & (r >= 0) & (s >= 0) & (r+s <= 1)
    return (a[:, 2]+r*x[:, 2]+s*y[:, 2])[hit].max(initial=-np.inf)


def visible(states, label):
    k = WINDOWS[label][0]
    at, direction, faces = camera(states["C"], label)
    basis = projection(direction)
    result = dict(eye=direction.tolist(), faces=faces.tolist(), stages={})
    for mode in DRAW:
        tris = {mesh: ((mm(s)-at) @ basis)[s.F] for mesh, s in states[mode].items()}
        counts = Counter()
        blockers = []
        for p in tris[k][faces].mean(axis=1):
            depth = {name: nearest(p, tri) for name, tri in tris.items()}
            require(depth[k] >= p[2]-ATTRIBUTION_MM, "ray-missed-own-face")
            solo = depth[k] <= p[2]+ATTRIBUTION_MM
            name = max(depth, key=depth.get)
            assembled = depth[name] <= p[2]+ATTRIBUTION_MM
            blocker = "" if assembled else name
            counts["isolated"] += int(solo)
            counts["assembled"] += int(assembled)
            blockers.append(blocker)
        result["stages"][mode] = dict(counts, blockers=blockers)
    return result


def lateral_outline(s, levels):
    """Rightmost projected point seen from posterior (-X) at fixed world heights."""
    edges = np.stack([s.F, np.roll(s.F, -1, axis=1)], axis=2).reshape(-1, 2)
    v = mm(s)
    a, b = v[edges[:, 0]], v[edges[:, 1]]
    out = []
    for h in levels:
        take = (a[:, 1] < h) != (b[:, 1] < h)
        if not take.any():
            out.append(-np.inf)
            continue
        p, q = a[take], b[take]
        z = p[:, 2]+(q[:, 2]-p[:, 2])*(h-p[:, 1])/(q[:, 1]-p[:, 1])
        out.append(float(z.max()))
    return np.asarray(out)


def outline(states):
    levels = 1000*states["C"][GL].C[67:80, 1]
    result = {}
    for mode in DRAW:
        values = np.vstack([lateral_outline(states[mode][k], levels) for k in ci.NAMES])
        outer = values.max(0)
        solo = values[ci.NAMES.index(GL)]
        require(np.isfinite(solo).all(), "outline-levels")
        if mode == "C":
            raw, gl = outer, solo
        result[mode] = dict(assembled_mm=(outer-raw).tolist(), isolated_mm=(solo-gl).tolist(),
                            defining_mesh=[ci.NAMES[i] for i in values.argmax(0)])
    return result


def compare(states):
    return dict(windows={name: visible(states, name) for name in WINDOWS}, outline=outline(states))
