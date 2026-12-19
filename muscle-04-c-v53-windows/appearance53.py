"""Descriptive local witnesses on the bottom and largest paired shape differences. No new poses."""
from types import SimpleNamespace

import numpy as np

from grid53 import HEADS, require
from exposure import EYES, kernel, screen
from shape5 import normals, degrees


def tags(q, old, s, so):
    out = {}
    for tag, model, mode in (("C", q, "C"), ("v52", old, "F64"), ("v53", q, "F64")):
        actual = SimpleNamespace(poses=q.poses, neighbours=q.neighbours, bones=q.bones,
                                 states={s: dict(F64=model.states[s][mode])})
        out[tag] = screen(actual, s, so, reference=s == "k154")
    return out


def adjacent(faces):
    """Opposite face on each edge of a closed triangulation."""
    links = np.full(faces.shape, -1)
    pending = {}
    for i, corners in enumerate(faces.tolist()):
        for j in range(3):
            key = tuple(sorted([corners[j], corners[(j+1) % 3]]))
            if key in pending:
                r, t = pending.pop(key)
                links[r, t], links[i, j] = i, r
            else:
                pending[key] = i, j
    require(not pending and (links >= 0).all(), "edge-layout")
    return links


def evidence(q, old, s, k, visibility, adjacency):
    src = q.source[s][k]
    index = HEADS.index(k)
    models = {"C": src, "v52": old.states[s]["F64"][k], "v53": q.states[s]["F64"][k]}
    nf = {name: normals(obj) for name, obj in models.items()}
    d = np.linalg.norm(q.local[s][k]-old.local[s][k], axis=1)
    turn = degrees(nf["v52"][0], nf["v53"][0])
    change = (nf["v53"][1]-nf["v52"][1])/nf["C"][1]
    sight = {mode: vis[:, index, :] for mode, vis in visibility.items()}
    exposed = np.logical_or((sight["v52"] == 0).any(0), (sight["v53"] == 0).any(0))
    require(exposed.any(), "no-visible-centroid")
    focus = dict(area=int(np.argmax(np.abs(change))), normal=int(turn.argmax()),
                 visible_area=int(np.where(exposed, np.abs(change), -1.).argmax()),
                 visible_normal=int(np.where(exposed, turn, -1.).argmax()))
    near = np.flatnonzero((src.F == d.argmax()).any(1)).tolist()
    faces = {}
    for i in sorted(set(near) | set(focus.values())):
        by_model = {}
        for tag, (normal, area) in nf.items():
            by_model[tag] = dict(area_mm2=area[i], area_ratio=area[i]/nf["C"][1][i],
                                 turn_from_C_deg=degrees(normal[i], nf["C"][0][i]),
                                 edge_deg=degrees(normal[i], normal[adjacency[i]]).tolist(),
                                 visible=[name for j, name in enumerate(EYES) if sight[tag][j, i] == 0],
                                 unknown=int(np.count_nonzero(sight[tag][:, i] == 255)))
        faces[str(i)] = dict(delta_ratio=change[i], normal_step_deg=turn[i], vertices=src.F[i].tolist(),
                             max_vertex_delta_mm=d[src.F[i]].max(), by_model=by_model)
    return dict(focus=focus, faces=faces, displacement_mm=d.max(), vertex=int(d.argmax()),
                incident=near, any_open=int(exposed.sum()), unknown=sum(int((x == 255).sum()) for x in sight.values()))


def witnesses(q, old, region):
    # Maxima refer to differences between versions at the SAME instant, never temporal jumps.
    points = {"k154"}
    for k in HEADS:
        records = region[k]["common"]
        for attr in ("peak_ratio_change", "peak_turn_deg"):
            points.add(max(records, key=lambda s: records[s]["by_mode"]["F64"][attr]))
    require(points <= set(q.grid.common) and len(points) <= 5, "witness-scope")
    result = {}
    adjacency = {k: adjacent(q.source["k154"][k].F) for k in HEADS}
    with kernel() as so:
        for s in sorted(points):
            visibility = tags(q, old, s, so)
            result[s] = {k: evidence(q, old, s, k, visibility, adjacency[k]) for k in HEADS}
    return result
