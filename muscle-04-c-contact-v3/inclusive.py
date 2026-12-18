"""Closed triangle intersections for the actual binary coordinates. No distance epsilon.

On finite binary inputs we work on a common dyadic integer grid. Plane signs are
integer determinants. Line intervals and coplanar polygon clipping use rationals.
Only lengths/areas for reporting are converted back to floating point.
"""
from collections import Counter
from fractions import Fraction as Q
from math import hypot

import numpy as np

from v3_io import require
from geometry import box_pairs, hits


KINDS = ("segment", "point", "coplanar_edge", "coplanar_point", "coplanar_area", "degenerate")
LINES = ("segment", "coplanar_edge")
POSITIVE = (*LINES, "coplanar_area")


def grid(*arrays):
    """Exact power-of-two scaling, including binary64 after a solver update."""
    low = 0
    for a in arrays:
        require(np.isfinite(a).all(), "non-finite-coordinates")
        low = min(low, int(np.frexp(a)[1].min(initial=0)))
    exponent = 53 - low
    step = 1 << exponent
    points = []
    for a in arrays:
        data = np.ldexp(a.astype(np.float64), exponent)
        points.append([tuple(map(int, row)) for row in data])
    return step, points


def sub(p, q):
    return p[0]-q[0], p[1]-q[1], p[2]-q[2]


def normal(t):
    return cross(sub(t[1], t[0]), sub(t[2], t[0]))


def cross(p, q):
    a, b, c = p
    x, y, z = q
    return b*z-c*y, c*x-a*z, a*y-b*x


def distances(tri, origin, n):
    x, y, z = n
    offset = x*origin[0] + y*origin[1] + z*origin[2]
    return tuple(x*a + y*b + z*c - offset for a, b, c in tri)


def interval(t, d, axis, fixed):
    """Intersection of a triangle and the other plane, projected on the line's main axis."""
    points = []
    for i in range(3):
        j = (i+1) % 3
        a, b = d[i], d[j]
        if a == 0:
            points.append((t[i][axis], bool(fixed[i])))
        elif a*b < 0:
            x = Q(a*t[j][axis] - b*t[i][axis], a-b)
            points.append((x, bool(fixed[i] and fixed[j])))
    return min(points), max(points)


def terminal_cut(span, lo, hi):
    """True only if the entire interval is on the face's fixed cap support."""
    (a, fa), (b, fb) = span
    return (fa and fb) or (lo == hi and ((lo == a and fa) or (lo == b and fb)))


def side(p, q, x):
    return (q[0]-p[0]) * (x[1]-p[1]) - (q[1]-p[1]) * (x[0]-p[0])


def clip(polygon, a, b):
    result = []
    for i, p in enumerate(polygon):
        q = polygon[i-1]
        dp, dq = side(a, b, p), side(a, b, q)
        if dp*dq < 0:
            t = Q(dp, dp-dq)
            result.append((p[0]+t*(q[0]-p[0]), p[1]+t*(q[1]-p[1])))
        if dp >= 0:
            result.append(p)
    return result


def on_fixed(points, tri, fixed):
    cap = [p for p, yes in zip(tri, fixed, strict=True) if yes]
    if not cap:
        return False
    if len(cap) == 3:
        return True
    if len(cap) == 1:
        return all(p == cap[0] for p in points)
    a, b = cap
    return all(side(a, b, p) == 0 and all(min(a[k], b[k]) <= p[k] <= max(a[k], b[k])
                                           for k in (0, 1)) for p in points)


def coplanar(a, b, n, fa, fb, step):
    drop = max(range(3), key=lambda k: abs(n[k]))
    i, j = (drop + 1) % 3, (drop + 2) % 3
    left, right = [[(p[i], p[j]) for p in tri] for tri in (a, b)]
    poly = left
    window = right if side(*right) > 0 else right[::-1]
    for k in range(3):
        poly = clip(poly, window[k-1], window[k])
        if not poly:
            return None
    seam = on_fixed(poly, left, fa) and on_fixed(poly, right, fb)
    area2 = abs(sum(side((0, 0), poly[k-1], p) for k, p in enumerate(poly)))
    if area2:
        area = float(Q(area2, 2*step*step)) * hypot(*n) / abs(n[drop])
        return "coplanar_area", area*1e6, seam
    p, q = min(poly), max(poly)
    if p == q:
        return "coplanar_point", 0., seam
    dx, dy = p[0]-q[0], p[1]-q[1]
    dz = -Q(n[i]*dx + n[j]*dy, n[drop])
    return "coplanar_edge", hypot(dx, dy, dz)*1000/step, seam


def classify(a, b, step, fa=(False,)*3, fb=(False,)*3):
    """Return kind, length in mm or area in mm², and support on both fixed caps."""
    na = normal(a)
    db = distances(b, a[0], na)
    if min(db) > 0 or max(db) < 0:
        return None
    nb = normal(b)
    da = distances(a, b[0], nb)
    if min(da) > 0 or max(da) < 0:
        return None
    if not any(na) or not any(nb):
        return "degenerate", 0., False
    direction = cross(na, nb)
    if not any(direction):
        return coplanar(a, b, na, fa, fb, step) if not any(da) else None
    axis = max(range(3), key=lambda k: abs(direction[k]))
    x, y = interval(a, da, axis, fa), interval(b, db, axis, fb)
    lo, hi = max(x[0][0], y[0][0]), min(x[1][0], y[1][0])
    if hi < lo:
        return None
    seam = terminal_cut(x, lo, hi) and terminal_cut(y, lo, hi)
    if hi == lo:
        return "point", 0., seam
    length = float(Q(hi-lo, step))*hypot(*direction)/abs(direction[axis])
    return "segment", length*1000, seam


def mixed(s):
    """Last movable to first fixed ring. Exclude the actual cap and poles."""
    return s.cap[s.F].any(1) & ~s.cap[s.F].all(1) & (s.ids[s.F, 2] >= 0).all(1)


def zones(s):
    """Keep different meanings of mixed separate: inlet of junction vs fixed ring."""
    j = s.junction[s.F]
    z = np.full(len(s.F), "outside", dtype="<U16")
    z[j.any(1)] = "inlet"
    z[j.all(1)] = "transition"
    z[mixed(s)] = "mixed_fixed"
    z[(s.ids[s.F, 2] < 0).any(1)] = "pole"
    z[s.cap[s.F].all(1)] = "cap"
    return z


def candidate_pairs(a, b, own):
    candidates = box_pairs(a.V.astype(float)[a.F], b.V.astype(float)[b.F])
    if not own:
        return candidates
    i, j = candidates.T
    shared = (a.F[i, :, None] == a.F[j, None, :]).any(axis=(1, 2))
    return candidates[(i < j) & ~shared]


def classify_pairs(a, b, pairs):
    step, (va, vb) = grid(a.V, b.V)
    fa, fb = a.F, b.F
    ca, cb = a.cap[fa], b.cap[fb]
    result = {}
    for i, j in pairs.tolist():
        tri_a = tuple(va[k] for k in fa[i])
        tri_b = tuple(vb[k] for k in fb[j])
        collision = classify(tri_a, tri_b, step, ca[i], cb[j])
        if collision is not None:
            result[(i, j)] = collision
    return result


def scan(a, b=None):
    own = b is None
    b = a if own else b
    pairs = candidate_pairs(a, b, own)
    return classify_pairs(a, b, pairs)


def positive(results):
    return {pair for pair, (kind, value, fixed) in results.items() if kind in POSITIVE}


def strict(a, b, pairs):
    """The former pilot's unmodified proper crossing predicate, same margin and units."""
    if not len(pairs):
        return set()
    i, j = pairs.T
    x = (a.V.astype(float)*1000)[a.F[i]]
    y = (b.V.astype(float)*1000)[b.F[j]]
    return set(map(tuple, pairs[hits(x, y) | hits(y, x)].tolist()))


def summary(a, b=None):
    own = b is None
    b = a if own else b
    pairs = candidate_pairs(a, b, own)
    results = classify_pairs(a, b, pairs)
    proper = strict(a, b, pairs)
    lines = positive(results)
    left, right = zones(a), zones(b)
    counts = Counter(v[0] for v in results.values())
    mm = [v[1] for v in results.values() if v[0] in LINES]
    area = [v[1] for v in results.values() if v[0] == "coplanar_area"]
    terminal = [v[0] for v in results.values() if v[2]]
    inner = sorted((i, j) for i, j in lines if not a.cap[a.F[i]].any()
                   and not b.cap[b.F[j]].any() and left[i] != "pole" and right[j] != "pole")
    mixed_hits = [(i, j) for i, j in lines if "mixed_fixed" in (left[i], right[j])
                  and left[i] not in ("pole", "cap") and right[j] not in ("pole", "cap")]
    outside = sum(left[i] == right[j] == "outside" for i, j in lines)
    return dict(kinds={k: counts[k] for k in KINDS}, positive=len(lines),
                strictly_inside=len(proper), inclusive_only=len(lines-proper),
                strict_only=len(proper-lines), interior_positive=len(inner),
                fixed_mixed_positive=len(mixed_hits), both_outside=int(outside),
                max_length_mm=max(mm, default=0.), total_overlap_area_mm2=sum(area),
                both_fixed_support=dict(Counter(terminal)),
                # Preserve private witnesses, including isolated contacts and degeneracies.
                pairs=[[i, j, kind, v, bool(fixed), (i, j) in proper]
                       for (i, j), (kind, v, fixed) in sorted(results.items())])
