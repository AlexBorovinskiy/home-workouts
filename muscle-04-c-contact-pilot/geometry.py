"""Unmasked diagnostics in mm on the actual stored Float32 display arrays."""
from itertools import combinations
import numpy as np
from scipy.spatial import cKDTree

from adapter import ci, require


PAIRS = tuple(combinations(ci.BELLIES, 2))
MARGIN = 1e-6  # dimensionless strict edge / triangle parameters, as in QA #7850866996


def mm(s):
    return s.V.astype(np.float64) * 1000


def dot(a, b):
    return np.einsum("...i,...i->...", a, b)


def distance_to_surface(points, triangles):
    """Minimum to ALL triangles. Compare plane projections in closed faces and all edges."""
    a, b, c = triangles.transpose(1, 0, 2)
    normal = np.cross(b - a, c - a)
    norm2 = dot(normal, normal)
    edges = []
    for u, v in ((a, b), (b, c), (c, a)):
        e = v - u
        edges.append((u, e, dot(e, e), np.cross(normal, e)))
    result = []
    for p in points:
        within = norm2 > 0
        best = np.full(len(a), np.inf)
        for u, e, len2, inward in edges:
            d = p - u
            within &= dot(d, inward) >= 0
            t = np.divide(dot(d, e), len2, out=np.zeros_like(len2), where=len2 > 0)
            q = d - np.clip(t, 0, 1)[:, None] * e
            best = np.minimum(best, dot(q, q))
        plane = dot(p - a, normal)
        best[within] = np.minimum(best[within], plane[within]**2 / norm2[within])
        result.append(np.sqrt(best.min()))
    return np.asarray(result)


def directions(surfaces, winding, on_surface_m):
    """All vertices, both ways, one frozen pose. No radius or junction prefilter."""
    result = {}
    points = {k: mm(surfaces[k]) for k in ci.BELLIES}
    for target in ci.BELLIES:
        f = surfaces[target].F
        v = points[target]
        tri = v[f]
        for source in ci.BELLIES:
            if source == target:
                continue
            p = points[source]
            wn = winding(p, v, f)
            require(np.isfinite(wn).all(), "winding")
            idx = np.flatnonzero(wn > 0.5)
            d = distance_to_surface(p[idx], tri)
            require(np.isfinite(d).all(), "distance")
            inside = d > 1000 * on_surface_m
            s = surfaces[source]
            result[f"{source}_in_{target}"] = dict(
                vertices=len(p), above_surface_band=int(inside.sum()),
                above_0_01_mm=int((d > 0.01).sum()),
                max_mm=float(d.max(initial=0)),
                junction_max_mm=float(d[s.junction[idx]].max(initial=0)),
                cap_max_mm=float(d[s.cap[idx]].max(initial=0)),
                rim_max_mm=float(d[s.fixed_rim[idx]].max(initial=0)))
    return result


def transition(s):
    return s.junction[s.F].all(1) & ~s.cap[s.F].all(1)


def box_pairs(a, b):
    """Conservative Chebyshev ball search followed by exact axis-aligned box overlap."""
    if not len(a) or not len(b):
        return np.empty((0, 2), dtype=np.intp)
    lo, hi = a.min(axis=1), a.max(axis=1)
    low, high = b.min(axis=1), b.max(axis=1)
    left, right = (hi + lo) / 2, (high + low) / 2
    radius = ((hi - lo).max(axis=1) + (high - low).max()) / 2
    # Guard only the broad phase against rounding box centres/radii.
    pad = 16 * np.finfo(float).eps * max(1, abs(a).max(), abs(b).max())
    nearby = cKDTree(right).query_ball_point(left, radius + pad, p=np.inf, return_sorted=True)
    i = np.repeat(np.arange(len(a)), [len(x) for x in nearby])
    j = np.concatenate(nearby).astype(np.intp)
    keep = (lo[i] <= high[j]).all(1) & (hi[i] >= low[j]).all(1)
    return np.column_stack((i[keep], j[keep]))


def hits(a, b):
    """Does an open edge of triangle a pierce the strict interior of b?"""
    origin, e1, e2 = b[:, 0], b[:, 1] - b[:, 0], b[:, 2] - b[:, 0]
    hit = np.zeros(len(a), dtype=bool)
    for k in range(3):
        start = a[:, k]
        direction = a[:, (k + 1) % 3] - start
        cross = np.cross(direction, e2)
        det = dot(e1, cross)
        scale = np.sqrt(dot(e1, e1) * dot(e2, e2) * dot(direction, direction))
        valid = np.abs(det) > 32 * np.finfo(float).eps * scale
        inv = np.divide(1., det, out=np.zeros_like(det), where=valid)
        delta = start - origin
        q = np.cross(delta, e1)
        u, v, t = dot(delta, cross) * inv, dot(direction, q) * inv, dot(e2, q) * inv
        hit |= (valid & (u > MARGIN) & (v > MARGIN) & (1 - u - v > MARGIN)
                & (t > MARGIN) & (t < 1 - MARGIN))
    return hit


def crossings(a, b, *, self_faces=None):
    """One result per triangle pair, even when both directions hit."""
    candidates = box_pairs(a, b)
    if self_faces is not None:
        i, j = candidates.T
        shared = (self_faces[i, :, None] == self_faces[j, None, :]).any(axis=(1, 2))
        candidates = candidates[(i < j) & ~shared]
    i, j = candidates.T
    left, right = a[i], b[j]
    return candidates[hits(left, right) | hits(right, left)]


def transition_only(surfaces):
    triangles = {name: mm(s)[s.F[transition(s)]] for name, s in surfaces.items()
                 if name in ci.BELLIES}
    require(all(len(t) == 448 for t in triangles.values()), "transition-faces")
    return [len(crossings(triangles[a], triangles[b])) for a, b in PAIRS]


def pair_diagnostics(surfaces):
    """All belly faces. Keep the two-transition subset and the remaining pairs separate."""
    result = {}
    for a, b in PAIRS:
        l, r = surfaces[a], surfaces[b]
        pairs = crossings(mm(l)[l.F], mm(r)[r.F])
        i, j = pairs.T
        both = transition(l)[i] & transition(r)[j]
        cap = l.cap[l.F[i]].all(1) | r.cap[r.F[j]].all(1)
        result[f"{a}_{b}"] = dict(total=len(pairs), both_transition=int(both.sum()),
                                  at_least_one_cap_face=int(cap.sum()))
    return result


def surface_diagnostics(before, after):
    """Self-crossing and local normal flags are diagnostics, not acceptance thresholds."""
    def face_normals(t):
        return np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])

    def volume(t):
        # Centre to reduce cancellation. mm^3 -> cm^3.
        c = t - t.mean(axis=(0, 1))
        triple = dot(c[:, 0], np.cross(c[:, 1], c[:, 2]))
        return float(triple.sum() / 6000)

    raw, final = mm(before)[before.F], mm(after)[after.F]
    n, m = face_normals(raw), face_normals(final)
    self_pairs = crossings(final, final, self_faces=after.F)
    delta = np.linalg.norm(mm(after) - mm(before), axis=1)
    changed = delta > 0
    return dict(volume_cm3=volume(final), delta_volume_rel=volume(final)/volume(raw)-1,
                changed=int(changed.sum()), moved_junction=int((changed & before.junction).sum()),
                max_displacement_mm=float(delta.max()),
                max_junction_mm=float(delta[before.junction].max()),
                degenerate_faces=int((dot(m, m) == 0).sum()),
                normal_turn_over_90=int((dot(n, m) < 0).sum()),
                self_crossings=len(self_pairs))
