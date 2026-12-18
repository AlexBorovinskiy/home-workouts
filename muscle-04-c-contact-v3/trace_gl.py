"""Actual GL substeps only. Local warning signs and non-neighbour pairs are distinct."""
from collections import Counter
from dataclasses import replace

import numpy as np

from v3_io import GL, replay, require
from geometry import dot
from inclusive import POSITIVE, positive, scan, zones


def normals(t):
    return np.cross(t[:, 1]-t[:, 0], t[:, 2]-t[:, 0])


def edge_max(t):
    return np.linalg.norm(t-np.roll(t, 1, axis=1), axis=2).max(axis=1)


def scales(before, after):
    """Before/after triangle arrays in mm. h is not a displacement limit."""
    old, new = normals(before), normals(after)
    old2 = dot(old, old)
    require(np.all(old2 > 0), "zero-area-before")
    h = np.sqrt(old2)/edge_max(before)
    return h, edge_max(after-before)/h, dot(old, new)/old2, old, new


def neighbors(faces):
    edges = {}
    for i, f in enumerate(faces):
        for j in range(3):
            key = tuple(sorted((f[j], f[j-1])))
            edges.setdefault(key, []).append(i)
    result = [[] for _ in faces]
    for i, j in edges.values():  # closed triangulation
        result[i].append(j)
        result[j].append(i)
    return result


def min_cosine(i, n, adjacent):
    a, b = n[i], n[adjacent[i]]
    den = np.linalg.norm(a)*np.linalg.norm(b, axis=1)
    return float((b @ a/den).min()) if np.all(den > 0) else None


def by_zone(indices, zone):
    return dict(Counter(str(zone[i]) for i in indices))


def face_info(i, data, adjacent, zone):
    h, displacement, ratio, old, new = data
    return dict(face=int(i), zone=str(zone[i]), height_mm=float(h[i]),
                relative=float(displacement[i]), area_projection=float(ratio[i]),
                min_neighbor_cosine_before=min_cosine(i, old, adjacent),
                min_neighbor_cosine_after=min_cosine(i, new, adjacent))


def step_report(step, data, adjacent, zone):
    h, rel, ratio, old, new = data
    return dict(step=step, minimum_area=face_info(ratio.argmin(), data, adjacent, zone),
                maximum_relative=face_info(rel.argmax(), data, adjacent, zone),
                nonpositive_by_zone=by_zone(np.flatnonzero(ratio <= 0), zone),
                degenerate=int((dot(new, new) == 0).sum()))


def track(source, current, heads, events, final_summary):
    """Check all GL states, including transient and surviving intersections before storage."""
    s = source[GL]
    zone = zones(s)
    adjacent = neighbors(s.F)
    final = {(i, j) for i, j, kind, *_ in final_summary["pairs"] if kind in POSITIVE}
    initial = scan(s)
    start = positive(initial)
    previous = start
    ever = start.copy()
    report = dict(initial_kinds=dict(Counter(x[0] for x in initial.values())),
                  initial_positive=len(start), first_nonpositive=None, first_new=None,
                  first_also_in_final=None, updates=[])
    for ordinal, (step, before, after) in enumerate(replay(source, events, heads), 1):
        if step["mesh"] != GL:
            continue
        data = scales(before[s.F]*1000, after[s.F]*1000)
        row = step_report(dict(step, write=ordinal, gl_write=len(report["updates"])+1),
                          data, adjacent, zone)
        state = scan(replace(s, V=after))
        active = positive(state)
        newly = active-previous
        row.update(positive=len(active), new=len(newly), gone=len(previous-active),
                   common_with_final=len(active & final),
                   outside=sum(1 for i, j in active if zone[i] == zone[j] == "outside"))
        report["updates"].append(row)
        if row["nonpositive_by_zone"] and report["first_nonpositive"] is None:
            report["first_nonpositive"] = row
        for name, subset in (("first_new", newly), ("first_also_in_final", newly & final)):
            if subset and report[name] is None:
                # All new pair IDs are kept privately. Detail the longest chord in this group.
                pair = max(sorted(subset), key=lambda p: state[p][1])
                report[name] = dict(event=row, new_pairs=sorted(map(list, subset)),
                                    kind=state[pair][0], measure=state[pair][1],
                                    faces=[face_info(i, data, adjacent, zone) for i in pair])
        ever |= active
        previous = active
    report.update(ever=len(ever), absent_from_f32=len(ever-final), final_f64=len(previous),
                  f32_new=len(final-previous), f32_gone=len(previous-final),
                  f32_only_pairs=sorted(map(list, final-previous)))
    if report["updates"]:
        report["storage"] = step_report(
            dict(phase="store-f32"),
            scales(heads[GL].V64[s.F]*1000, current[GL].V[s.F].astype(float)*1000),
            adjacent, zone)
    return report
