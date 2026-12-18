"""Matched cap-relative sections. Never fix an invalid loop or assign an area to it."""
from itertools import combinations

import numpy as np
from shapely import LineString
from shapely.ops import polygonize

from v4_io import HEADS, ci, require
from geometry import mm
from planes import contour, frame, measures
from sections import section

LEVELS = (15, 20, 25, 30, 35, 40, 45, 50, 55, 60, 80, 100)


def cut(v, s, h):
    """Compare the topology walk with a second polygonization of sorted edge cuts."""
    ids, seg = section(v, s.F, h)
    try:
        p = contour(v, s, h, ids) if len(ids) else None
    except ci.Rejected as exc:
        if str(exc) not in ("cut-degree", "cut-components"):
            raise
        p = None
    info = dict(valid=False, area_mm2=None, centroid_mm=None, num_segments=len(ids))
    if p is None or not p.is_valid or not p.exterior.is_simple:
        return info, None, seg
    f = s.F[ids]
    edges = np.stack([f, np.roll(f, 1, axis=1)], axis=-1)
    sides = v[edges, 1] < h
    i, j = np.sort(edges[sides[:, :, 0] != sides[:, :, 1]], axis=1).T
    ratio = (h-v[i, 1])/(v[j, 1]-v[i, 1])
    pts = (v[i]+ratio[:, None]*(v[j]-v[i]))[:, [2, 0]].reshape(-1, 2, 2)
    loops = list(polygonize([LineString(x) for x in pts]))
    require(len(loops) == 1, "polygonize")
    x, y = np.asarray(p.exterior.coords).T
    area = abs(np.dot(x[1:], y[:-1])-np.dot(x[:-1], y[1:]))/2
    info.update(valid=True, area_mm2=p.area, centroid_mm=list(p.centroid.coords[0]),
                shoelace_error_mm2=float(abs(p.area-area)),
                polygonize_error_mm2=p.symmetric_difference(loops[0]).area)
    return info, p, seg


def profile(source, stages, pictures=False):
    center, basis = frame(source[ci.ACH])
    report, picture = {}, {}
    for name, state in {"C": source, **stages}.items():
        world = {k: (mm(state[k])-center) @ basis for k in ci.BELLIES}
        row = report[name] = {}
        picture[name] = {}
        for h in LEVELS:
            metrics, polygons, lines = {}, {}, {}
            for k in ci.BELLIES:
                m, p, lines[k] = cut(world[k], state[k], h)
                metrics[k] = m
                if p is not None:
                    polygons[k] = p
                m.update(delta_rel=None, centroid_shift_mm=None)
                if name != "C" and m["valid"]:
                    raw = report["C"][str(h)]["muscles"][k]
                    if raw["valid"]:
                        m["delta_rel"] = m["area_mm2"]/raw["area_mm2"]-1
                        m["centroid_shift_mm"] = float(np.linalg.norm(np.subtract(
                            m["centroid_mm"], raw["centroid_mm"])))
            if len(polygons) == len(ci.BELLIES):
                overlaps = measures(polygons)
            else:
                overlaps = dict(invalid=[k for k in ci.BELLIES if k not in polygons],
                                pairs_mm2={a+"_"+b: polygons[a].intersection(polygons[b]).area
                                           for a, b in combinations(polygons, 2)},
                                excess_mm2=None, triple_mm2=None)
            row[str(h)] = dict(muscles=metrics, overlap=overlaps)
            if pictures:
                picture[name][h] = lines
    return report, picture


def extremes(data, state="F64"):
    result = {}
    for k in HEADS:
        measured = [(m["muscles"][k]["delta_rel"], int(h)) for h, m in data[state].items()
                    if m["muscles"][k]["delta_rel"] is not None]
        result[k] = dict(minimum=list(min(measured)) if measured else None,
                         maximum=list(max(measured)) if measured else None, valid=len(measured))
    return result


def distribution(data):
    """Union change distinguishes local outline loss from the raw double count."""
    result = {}
    for stage, levels in data.items():
        by_level = result[stage] = {}
        for h, sample in levels.items():
            def union(q):
                if q["overlap"]["invalid"]:
                    return None
                return sum(q["muscles"][k]["area_mm2"] for k in sorted(q["muscles"]))-q["overlap"]["excess_mm2"]
            start, end = union(data["C"][h]), union(sample)
            by_level[h] = dict(union_mm2=end, net_change_mm2=None, delta_rel=None)
            if start is not None and end is not None:
                by_level[h].update(net_change_mm2=end-start, delta_rel=end/start-1)
    return result


def outline(s, ctr, basis, h):
    """Describe visible GL notches. Convexity is not required and this is not a depth test."""
    from shapely import Point
    from shapely.ops import nearest_points
    v = (mm(s)-ctr) @ basis
    ids, _ = section(v, s.F, h)
    p = contour(v, s, h, ids)
    if not p.is_valid:
        return None
    hull = p.convex_hull
    ring = hull.exterior
    offset, vertex = max((ring.distance(Point(x)), x) for x in list(p.exterior.coords)[:-1])
    nearest = nearest_points(Point(vertex), ring)[1]
    return dict(inset_mm=offset, vertex=list(vertex), on_hull=list(nearest.coords[0]),
                hull_minus_area_mm2=hull.area-p.area)


def bend(raw, state):
    """Peak angle between normals of two lateral faces sharing an edge, caps and poles excluded."""
    from inclusive import zones
    from trace_gl import neighbors, normals
    n = neighbors(raw.F)
    i, j = np.array([(i, j) for i, js in enumerate(n) for j in js if i < j]).T
    sides = ~np.isin(zones(raw), ("cap", "pole"))
    good = sides[i] & sides[j]
    i, j = i[good], j[good]

    def angles(s):
        unit = normals(mm(s)[s.F])
        unit /= np.linalg.norm(unit, axis=1)[:, None]
        return np.rad2deg(np.arccos(np.clip((unit[i]*unit[j]).sum(1), -1., 1.)))
    a, b = angles(raw), angles(state)
    peak = b.argmax()
    shared = sorted(map(int, set(raw.F[i[peak]]) & set(raw.F[j[peak]])))
    edge = mm(state)[shared]
    return dict(faces=[int(i[peak]), int(j[peak])], shared=shared,
                edge_mm=float(np.linalg.norm(edge[1]-edge[0])), peak_deg=float(b[peak]),
                before_deg=float(a[peak]), largest_increase_deg=float((b-a).max()))


def shape_notes(source, state):
    from v4_io import GL
    ctr, basis = frame(source[ci.ACH])
    bends = {k: bend(source[k], state[k]) for k in HEADS}
    for k, values in bends.items():
        values["axis_mm"] = ((mm(state[k])[values["shared"]]-ctr) @ basis[:, 1]).tolist()
    return dict(bend=bends,
                gl={str(h): {name: outline(s[GL], ctr, basis, h)
                             for name, s in (("C", source), ("F64", state))}
                    for h in (30, 35, 40, 60)})
