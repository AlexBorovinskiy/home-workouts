"""Measure the registered time brackets at the same IDs. No variation or mesh updates."""
import numpy as np

from cycle_io import GM, GL, HEADS, ci, m, require
from geometry import mm
from motion_cycle import peak_step
from shape5 import degrees, normals
from timeline import HALVES
from visibility51 import ATTRIBUTION_MM, nearest
from views5 import projection, unit


def local_step(study, sid, k, vertex):
    src = study.batch.surfaces[sid][k]
    ring, slot = map(int, src.ids[vertex, 1:])
    require(1 <= ring <= 79 and 0 <= slot < 32, "local-id")
    radius = float(1000*np.linalg.norm(src.V[vertex].astype(float)-src.C[ring]))
    events, _ = study.history[study.principal[sid]]
    trace = []
    for step, need, logs in events:
        if step["mesh"] != k:
            continue
        base = m.weights(logs[0])
        block = (logs[0, 1:-1] < 0).reshape(-1, 32)
        signed = (np.exp(logs[:, vertex])-1)*radius
        trace.append(dict(iteration=step["iteration"], request=float(need[vertex]),
                          spread_mm=float(signed[0]), area_mm=float(signed[1]),
                          final_mm=float(signed[2]), weight=float(base[ring-1, slot]),
                          excluded=np.flatnonzero(block[ring-1]).tolist(),
                          multiplier=step["global"], amplitude=dict(step["rings"]).get(ring)))
    return dict(radius_mm=radius, trace=trace, signed_mm=trace[-1]["final_mm"] if trace else 0.,
                touched=bool(study.heads[sid][k].contact[vertex]))


def sight(state, k, faces, at, eye):
    basis = projection(eye)
    triangles = {name: ((mm(obj)-at) @ basis)[obj.F] for name, obj in state.items()}
    centers = triangles[k][faces].mean(1)
    blockers = []
    standalone = 0
    for p in centers:
        depth = {name: nearest(p, tri) for name, tri in triangles.items()}
        require(depth[k] >= p[2]-ATTRIBUTION_MM, "ray-missed-own-face")
        inside = depth[k] <= p[2]+ATTRIBUTION_MM
        standalone += int(inside)
        winner = max(depth, key=depth.get)
        blockers.append("" if depth[winner] <= p[2]+ATTRIBUTION_MM else winner)
    return dict(isolated=standalone, assembled=blockers.count(""), blockers=blockers)


def camera(study, a, b, k, slot):
    raw = [study.states[sid]["C"][k] for sid in (a, b)]
    ctr = [1000*s.C[s.ids[slot, 1]] for s in raw]
    points = [mm(s)[slot] for s in raw]
    return np.mean(points, 0), unit(np.mean(np.asarray(points)-ctr, 0))


def focus(study, step):
    a, b, k, slot = (step[name] for name in ("left", "right", "head", "peak_change_id"))
    source = study.batch.surfaces[a][k]
    face = np.flatnonzero((source.F == slot).any(1))
    at, eye = camera(study, a, b, k, slot)
    result = dict(step=step, faces=face.tolist(), eye=eye.tolist(), modes={},
                  left=local_step(study, a, k, slot), right=local_step(study, b, k, slot))
    for tag in ("C", "F64", "F32"):
        states = [study.states[sid][tag] for sid in (a, b)]
        (n0, a0), (n1, a1) = [normals(v[k]) for v in states]
        ratios = a1[face]/a0[face]
        result["modes"][tag] = dict(
            angle_deg=float(degrees(n0[face], n1[face]).max()),
            min_area_ratio=float(ratios.min()), max_area_ratio=float(ratios.max()),
            visibility=[sight(v, k, face, at, eye) for v in states] if tag != "F32" else [])
    return result


def diagnose(study):
    return {kind: {phase+"_"+k: focus(study, peak_step(study.temporal["F64"][kind], phase, k))
                   for phase, _ in HALVES for k in HEADS} for kind in ("keys", "samples")}


def rounds(study):
    """Re-evaluate the measured brackets selected at every refinement, not new samples."""
    from motion_cycle import steps
    out = {phase+"_"+k: [] for phase, _ in HALVES for k in HEADS}
    for i, group in enumerate(study.trace["refinements"]):
        for name, (a, b, mid, peak) in group.items():
            k = name.split("_", 1)[1]
            x, y = study.heads[a][k], study.heads[b][k]
            va, vb = study.batch.surfaces[a][k], study.batch.surfaces[b][k]
            step = steps(study.poses[a], study.poses[b], k, va.V, vb.V, x.V64, y.V64,
                         x.contact, y.contact)
            require(peak == step["peak_change_mm"], "bracket-peak")
            step["label"] = va.ids[step["peak_change_id"], 1:].tolist()
            out[name].append(dict(round=i+1, split=mid, **step))
    for phase, _ in HALVES:
        for k in HEADS:
            out[phase+"_"+k].append(dict(round=None, split=None,
                **peak_step(study.temporal["F64"]["samples"], phase, k)))
    return out


def matched_rays(study, detailed, bones, skins):
    """Scene, four-part assembly, and isolated visibility of the same incident centroids."""
    from scene_cycle import bone_world
    rays = {}
    for scope in ("keys", "samples"):
        rays[scope] = {}
        for tag, item in detailed[scope].items():
            step = item["step"]
            a, b, k, i = (step[x] for x in ("left", "right", "head", "peak_change_id"))
            at, eye = camera(study, a, b, k, i)
            probes = {"radial": eye, "posterior": [-1., 0., 0.], "lateral": [0., 0., 1.],
                      "posterolateral": [-1., 0., 1.]}
            out = rays[scope][tag] = {}
            for sid in (a, b):
                present = {m: bone_world(obj, study.poses[sid]) for m, obj in bones.items()}
                present.update(skins[sid])
                out[sid] = {}
                for label, angle in probes.items():
                    s = study.states[sid]["F64"]
                    centers = ((mm(s[k])-at) @ projection(angle))[s[k].F[item["faces"]]].mean(1)
                    targets = dict(s)
                    for name, obj in present.items():
                        uv = ((mm(obj)-at) @ projection(angle))[:, :2]
                        if not ((uv.max(0) < centers[:, :2].min(0)).any()
                                or (uv.min(0) > centers[:, :2].max(0)).any()):
                            targets[name] = obj
                    out[sid][label] = dict(four=sight(s, k, item["faces"], at, angle),
                                           scene=sight(targets, k, item["faces"], at, angle))
    return rays
