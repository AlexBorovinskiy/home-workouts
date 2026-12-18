"""Localize newly detected non-incident self crossings without any further solve."""
from dataclasses import replace
import numpy as np

from adapter import ci, require
from geometry import crossings, mm, transition


def normal(t):
    n = np.cross(t[1] - t[0], t[2] - t[0])
    return n / np.linalg.norm(n)


def chord_interval(t, plane_origin, plane_normal, axis):
    """Project the section of t by the opposite plane onto the line of intersection."""
    distances = (t - plane_origin) @ plane_normal
    points = []
    for k in range(3):
        a, b = k, (k + 1) % 3
        da, db = distances[a], distances[b]
        if da == 0:
            points.append(t[a])
        if da * db < 0:
            points.append(t[a] + (t[b] - t[a]) * (da / (da - db)))
    if len(points) < 2:
        return None
    x = np.asarray(points) @ axis
    return x.min(), x.max()


def common_chord(a, b):
    """Plane clipping independent of the Möller–Trumbore detection predicate."""
    na, nb = normal(a), normal(b)
    axis = np.cross(na, nb)
    scale = np.linalg.norm(axis)
    if not scale:
        return 0.
    axis /= scale
    u, v = chord_interval(a, b[0], nb, axis), chord_interval(b, a[0], na, axis)
    if u is None or v is None:
        return 0.
    return float(max(0., min(u[1], v[1]) - max(u[0], v[0])))


def inspect_fold(source, out, expected):
    s = out.surface
    t = mm(s)[s.F]
    pairs = crossings(t, t, self_faces=s.F)
    require(len(pairs) == expected, "self-crossing-count")
    chords = np.array([common_chord(t[i], t[j]) for i, j in pairs])
    require(np.all(chords > 0), "unconfirmed-self-crossing")
    t64 = mm(replace(s, V=out.V64))[s.F]
    before_cast = crossings(t64, t64, self_faces=s.F)
    persistent = set(map(tuple, before_cast)) & set(map(tuple, pairs))
    def normals(tris):
        n = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
        return n / np.linalg.norm(n, axis=1, keepdims=True)

    facing = (normals(mm(source)[s.F]) * normals(t)).sum(axis=1)
    worst = float(np.degrees(np.arccos(np.clip(facing.min(), -1, 1))))
    rings = s.ids[s.F[pairs], 1]
    return dict(pairs=pairs.tolist(), unique_faces=len(np.unique(pairs)),
                f64_count=len(before_cast), retained_after_cast=len(persistent),
                by_transition_faces=np.bincount(transition(s)[pairs].sum(1), minlength=3).tolist(),
                rings=[int(rings.min()), int(rings.max())],
                max_normal_turn_degrees=worst,
                max_chord_mm=float(chords.max()), median_chord_mm=float(np.median(chords)),
                longest_chord_pair=pairs[chords.argmax()].tolist())


def inspect_all(batch, results, audit):
    report = {}
    for sid in ci.POSES:
        cases = report[sid] = {}
        for stage, rec in audit["poses"][sid].items():
            for name, metrics in rec["mesh"].items():
                n = metrics["self_crossings"]
                if n:
                    out = results[stage][sid][name]
                    cases[f"{stage}/{name}"] = inspect_fold(batch.surfaces[sid][name], out, n)
    require(report["key154"] == report["hold154"], "hold-folds")
    return report
