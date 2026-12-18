"""Cap-relative C/v3 comparisons. No smoothing, contour repair, or mesh changes."""
from itertools import combinations

import numpy as np
from shapely import Polygon, unary_union

from v3_io import GL, ci, require
from geometry import mm
from inclusive import POSITIVE
from sections import section, section_folds


def frame(ach):
    ring = mm(ach)[ach.ids[:, 1] == 1]
    require(len(ring) == 32, "ach-ring")
    center = ring.mean(0)
    prox = np.linalg.svd(ring-center, full_matrices=False)[2][-1]
    if prox @ (ach.C[1]-ach.C[2]) < 0:
        prox = -prox
    ant = np.array([1., 0., 0.]) - prox[0]*prox
    ant /= np.linalg.norm(ant)
    lat = np.cross(ant, prox)
    require(prox @ (ach.C[1]-ach.C[2]) > 0 and lat[2] > 0, "ach-frame")
    return center, np.column_stack((ant, prox, lat))


def contour(v, s, level, ids):
    """Walk the section by topology. A cut edge is identified by the original slot pair."""
    edges = {}
    coords = {}
    for f in s.F[ids]:
        cuts = []
        for a, b in zip(f, np.roll(f, 1), strict=True):
            i, j = sorted((int(a), int(b)))
            if (v[i, 1] < level) == (v[j, 1] < level):
                continue
            t = (level-v[i, 1])/(v[j, 1]-v[i, 1])
            coords[i, j] = (v[i] + t*(v[j]-v[i]))[[2, 0]]
            cuts.append((i, j))
        a, b = cuts
        edges.setdefault(a, []).append(b)
        edges.setdefault(b, []).append(a)
    require(len(edges) == len(ids) and all(len(n) == 2 for n in edges.values()), "cut-degree")
    start = name = min(edges)
    seen, path = set(), []
    while name not in seen:
        seen.add(name)
        path.append(coords[name])
        a, b = edges[name]
        name = a if a not in seen else b
        if len(seen) == len(edges) and start in (a, b):
            name = start
    require(name == start and len(seen) == len(edges), "cut-components")
    return Polygon(path)


def measures(polygons):
    invalid = [k for k, p in polygons.items() if not p.is_valid]
    result = dict(invalid=invalid, pairs_mm2={}, excess_mm2=None, triple_mm2=None)
    for a, b in combinations(ci.BELLIES, 2):
        if a not in invalid and b not in invalid:
            result["pairs_mm2"][f"{a}_{b}"] = polygons[a].intersection(polygons[b]).area
    if not invalid:
        a, b, c = polygons.values()
        result["triple_mm2"] = a.intersection(b).intersection(c).area
        result["excess_mm2"] = sum(p.area for p in polygons.values()) - unary_union([a, b, c]).area
        require(abs(sum(result["pairs_mm2"].values())-result["triple_mm2"]-
                    result["excess_mm2"]) < 1e-7, "section-identity")
    return result


def panel(surfaces, center, axes, level, gl_pairs):
    polygons, cuts = {}, {}
    for name in ci.BELLIES:
        s = surfaces[name]
        v = (mm(s) - center) @ axes
        ids, cuts[name] = section(v, s.F, level)
        polygons[name] = contour(v, s, level, ids)
        if name == GL:
            points = section_folds(ids, cuts[name], gl_pairs)
    stats = measures(polygons)
    stats["gl_strict_section_points"] = len(points)
    return stats, (cuts, points)


def panels(batch, rows, records):
    data, pictures = {}, {}
    for sid, (current, *_) in rows.items():
        source = batch.surfaces[sid]
        center, axes = frame(source[ci.ACH])
        final_pairs = [(i, j) for i, j, kind, *_ in records[sid]["self"][GL]["pairs"]
                       if kind in POSITIVE]
        require(not records[sid]["history"]["initial_positive"], "input-folds")
        data[sid], pictures[sid] = {}, []
        for level in (40, 60):
            for group, surfaces, pairs in (("C", source, []), ("v3", current, final_pairs)):
                q, plot = panel(surfaces, center, axes, level, pairs)
                data[sid][f"{group}_{level}"] = q
                pictures[sid].append(plot)
    require(data["key154"] == data["hold154"], "hold-panels")
    return data, pictures
