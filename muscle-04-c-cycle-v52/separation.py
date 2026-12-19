"""Distances in mm, separate from recorded triangle choices and from seam classification."""
from collections import Counter

import numpy as np

from base52 import require
from geometry import dot, mm, distance_to_surface
from inclusive import classify_pairs


def signed(tc, point_m, target):
    """Probe to all triangles, negative inside. Winding on the surface itself has no assigned sign."""
    p = np.asarray(point_m, float)[None, :]
    d = float(distance_to_surface(p*1000, mm(target)[target.F])[0])
    w = float(tc.winding(p, target.V, target.F)[0])
    require(np.isfinite([d, w]).all(), "surface-probe")
    return dict(unsigned_mm=d, signed_mm=-d if w > .5 else d,
                winding=w, in_existing_band=d <= tc.ON_SURFACE*1000)


def point_face(p, tri):
    """One closed point/triangle distance per row. Also covers endpoint/edge and endpoint/endpoint."""
    a, b, c = tri.transpose(1, 0, 2)
    n = np.cross(b-a, c-a)
    area = dot(n, n)
    valid = area > 0
    d2 = np.full(len(p), np.inf)
    for u, v in ((a, b), (b, c), (c, a)):
        e, w = v-u, p-u
        valid &= dot(np.cross(n, e), w) >= 0
        ee = dot(e, e)
        t = np.divide(dot(e, w), ee, where=ee > 0, out=np.zeros_like(ee))
        vec = w-np.clip(t, 0, 1)[:, None]*e
        d2 = np.minimum(d2, dot(vec, vec))
    plane = dot(n, p-a)
    d2[valid] = np.minimum(d2[valid], plane[valid]**2/area[valid])
    return d2


def edge_pair(x, y, p, q):
    """Interior/interior. Endpoints and parallel minima are covered by point_face."""
    u, v, d = y-x, q-p, p-x
    axis = np.cross(u, v)
    den = dot(axis, axis)
    alpha, beta = dot(np.cross(d, v), axis), dot(np.cross(d, u), axis)
    inside = (den > 0) & (alpha > 0) & (alpha < den) & (beta > 0) & (beta < den)
    prod = dot(axis, d)
    return np.divide(prod**2, den, where=inside, out=np.full(len(x), np.inf))


def gap_between(x, y):
    """Euclidean separation of disjoint triangle pairs in floating point."""
    best = np.full(len(x), np.inf)
    for i in range(3):
        best = np.minimum(best, np.minimum(point_face(x[:, i], y), point_face(y[:, i], x)))
        for j in range(3):
            best = np.minimum(best, edge_pair(x[:, i], x[:, (i+1) % 3], y[:, j], y[:, (j+1) % 3]))
    require(np.isfinite(best).all(), "triangle-distance")
    return np.sqrt(best)


def patch(a, selected, b):
    """Minimum over an explicit local patch A and the full B surface, never a global clearance."""
    faces = np.asarray(sorted(set(selected)), int)
    require(len(faces) > 0 and faces[0] >= 0 and faces[-1] < len(a.F), "local-faces")
    x, y = a.V.astype(float)[a.F[faces]], b.V.astype(float)[b.F]
    separation = np.maximum(x.min(1)[:, None]-y.max(1)[None], y.min(1)[None]-x.max(1)[:, None])
    overlaps = np.where((separation <= 0).all(2))
    pairs = np.stack((faces[overlaps[0]], overlaps[1]), axis=1)
    hits = classify_pairs(a, b, pairs) if len(pairs) else {}
    require(not any(v[0] == "degenerate" for v in hits.values()), "degenerate-patch")
    if hits:
        i, j = min(hits)
        d = 0.
    else:
        # Distance to one available pair of vertices bounds the exact minimum from above.
        upper = np.linalg.norm(b.V.astype(float)-x[0, 0], axis=1).min()
        take = np.where((separation <= upper).all(2))
        ds = gap_between(x[take[0]]*1000, y[take[1]]*1000)
        n = int(np.argmin(ds))
        i, j, d = int(faces[take[0][n]]), int(take[1][n]), float(ds[n])
    return dict(faces=faces.tolist(), nearest=[i, j], min_mm=d, kinds=Counter(v[0] for v in hits.values()),
                on_fixed=sum(v[2] for v in hits.values()))
