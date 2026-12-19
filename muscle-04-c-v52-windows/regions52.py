"""Descriptive area checks in original face order. Reference region follows #7859011864."""
import numpy as np

from inputs52 import HEADS, GM, GL, require
from grid52 import TARGETS
from shape5 import normals, degrees

FACE = {GM: 4513, GL: 4698}


def components(faces, take):
    """Components connected through an edge, not just a common vertex."""
    edges, adj = {}, {}
    for i in np.flatnonzero(take).tolist():
        adj[i] = set()
        a, b, c = map(int, faces[i])
        for v, w in ((a, b), (b, c), (c, a)):
            key = min(v, w), max(v, w)
            if key in edges:
                j = edges[key]
                adj[i].add(j)
                adj[j].add(i)
            edges[key] = i
    groups, unseen = [], set(adj)
    while unseen:
        pending, group = [min(unseen)], set()
        while pending:
            j = pending.pop()
            if j in unseen:
                unseen.remove(j)
                group.add(j)
                pending.extend(adj[j]-group)
        groups.append(sorted(group))
    return groups


def describe(obj, group, area, baseline):
    if not group:
        return dict(faces=0, span_mm=0., ratio=None, ids=[])
    rings = obj.ids[obj.F[group], 1]
    a, b = int(rings.min()), int(rings.max())
    span = np.linalg.norm(np.diff(obj.C[a:b+1], axis=0), axis=1).sum()*1000
    return dict(faces=len(group), span_mm=float(span), ratio=float(area[group].sum()/baseline[group].sum()),
                ids=group, ring_limits=[a, b])


def by_area(q, sid, k):
    return {mode: normals(states[k]) for mode, states in q.states[sid].items()}


def bottom(q, k):
    obj = q.source["k154"][k]
    items = by_area(q, "k154", k)
    base = items["C"][1]
    allowed = ~obj.cap[obj.F].any(1)
    out = {}
    for mode, (_, areas) in items.items():
        if mode == "C":
            continue
        groups = components(obj.F, allowed & (areas/base < .5))
        largest = max(groups, key=lambda g: (len(g), base[g].sum()))
        out[mode] = describe(obj, largest, areas, base)
    return out


def measurements(q, k, sid, fields, fixed):
    obj = q.source[sid][k]
    ref_n, base = fields["C"]
    near = np.flatnonzero((obj.F == TARGETS[k][0]).any(1))
    require(len(near) == 6 and FACE[k] in near, "local-patch")
    allowed = ~obj.cap[obj.F].any(1)
    out = {}
    for mode, (n, area) in fields.items():
        ratios = area/base
        groups = components(obj.F, allowed & (ratios < .5))
        group = max(groups, key=lambda g: (len(set(g) & set(fixed)), base[g].sum()), default=[])
        out[mode] = dict(fixed_ratio=float(area[fixed].sum()/base[fixed].sum()),
                         tracking_faces=len(group), overlap=len(set(group) & set(fixed)),
                         near_area_mm2=float(area[near].sum()), face_ratio=float(ratios[FACE[k]]),
                         max_rotation_deg=float(degrees(ref_n, n).max()))
    if "v51_64" in fields:
        a, b = fields["v51_64"], fields["F64"]
        ratios = (b[1]-a[1])/base
        v, w = [q.states[sid][m][k].V for m in ("v51_64", "F64")]
        motion = np.linalg.norm(w-v, axis=1)*1000
        out["v52_vs_v51"] = dict(max_area_ratio_change=float(np.abs(ratios).max()),
                                 face=int(np.abs(ratios).argmax()), max_motion_mm=float(motion.max()),
                                 vertex=int(motion.argmax()), max_rotation_deg=float(degrees(a[0], b[0]).max()))
    return out


def edge(q, k, a, b, v, fixed, rows):
    face = q.source[a][k].F
    near = np.flatnonzero((face == v).any(1))
    out = {}
    for mode, (n, area) in rows[a].items():
        if mode not in rows[b]:
            continue
        m, new = rows[b][mode]
        delta = new/rows[b]["C"][1]-area/rows[a]["C"][1]
        j = int(np.argmax(np.abs(delta)))
        out[mode] = dict(near_mm2=[float(t[near].sum()) for t in (area, new)],
                         delta_face=float(delta[FACE[k]]), peak_ratio_change=float(delta[j]), at=j,
                         max_normal_change_deg=float(degrees(n, m).max()),
                         near_normal_change_deg=float(degrees(n[near], m[near]).max()),
                         patch_overlap=len(set(near) & set(fixed)))
    return out


def study(q, motion):
    out = {}
    for k in HEADS:
        patches = bottom(q, k)
        fixed = patches["v51_64"]["ids"]
        rows = {s: by_area(q, s, k) for s in q.poses}
        records = {s: measurements(q, k, s, fields, fixed) for s, fields in rows.items()}
        cases = {}
        for name, item in motion.items():
            if not any("/event/" in tag or "/pair/" in tag or "/sibling/" in tag for tag in item["labels"]):
                continue
            peak = item["by_version"]["F64"][k]["local"]["id"]
            cases[name] = {str(i): edge(q, k, *item["pair"], i, fixed, rows)
                           for i in dict.fromkeys([TARGETS[k][0], peak])}
        out[k] = dict(patches=patches, records=records, cases=cases)
    return out
