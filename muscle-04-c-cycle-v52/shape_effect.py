"""Localize shape and projection changes on the same stored endpoint IDs."""
import numpy as np

from base52 import require
from exposure import EYES
from motion52 import frame, lengths
from geometry import mm
from views5 import projection, normals


def field(q, s, k, mode):
    obj = q.states[s][mode][k]
    v = mm(obj)
    a, b, c = v[obj.F].transpose(1, 0, 2)
    area = .5*lengths(np.cross(b-a, c-a))
    n = normals(v, obj.F) @ frame(q.poses[s])[0]
    require(np.isfinite(area).all() and (area > 0).all(), "nondegenerate")
    return v, area, n


def peak(series, valid):
    if not valid.any():
        return None
    idx = int(np.argmax(np.where(valid, series, -1.)))
    return [float(series[idx]), idx]


def compare_shape(q, t, pair, version="F64"):
    k, j = t["head"], t["id"]
    o = q.source[pair[0]][k]
    noncap = ~o.cap[o.F].any(1)
    incident = (o.F == j).any(1)
    states = [field(q, s, k, "C") for s in pair]
    outputs = [field(q, s, k, version) for s in pair]
    area = [w[1]/x[1] for x, w in zip(states, outputs, strict=True)]
    normal = [w[2]-x[2] for x, w in zip(states, outputs, strict=True)]
    world = [w[0]-x[0] for x, w in zip(states, outputs, strict=True)]
    n = lengths(normal[1]-normal[0])
    v = world[1]-world[0]
    angular = np.abs(area[1]-area[0])
    proj = {}
    for name, eye in EYES.items():
        measure = lengths(v @ projection(eye)[:, :2])
        proj[name] = dict(target_mm=float(measure[j]), maximum_mm=float(measure.max()),
                          maximum_id=int(measure.argmax()))
    return dict(normals=dict(target=float(n[j]), maximum=float(n.max()), maximum_id=int(n.argmax())),
                face_ratio_step=dict(incident=peak(angular, incident), outside_cap=peak(angular, noncap)),
                incident_area_mm2={mode: [float(rec[1][incident].sum()) for rec in data]
                                   for mode, data in (("C", states), (version, outputs))},
                world_correction_projection=proj)


def study(q, plan, cycle):
    records = {}
    for name, t in plan["tracks"].items():
        steps = cycle["paths"][name]
        samples = {"coarse": steps[0]["pair"], "event": steps[-1]["pair"], "sibling": steps[-1]["sibling"]}
        item = records[name] = {}
        for role, pair in samples.items():
            item[role] = {v: compare_shape(q, t, pair, v) for v in q.states[pair[0]]
                          if v in q.states[pair[1]] and v != "C"}
    return records
