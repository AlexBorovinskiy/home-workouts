"""Matched edge, triangle, ring and cap-relative plane diagnostics on recorded surfaces."""
from dataclasses import replace

import numpy as np
from shapely import union_all

from v5_io import GL, GM, HEADS, ci, coords, require
from assess import stages
from geometry import dot, mm
from planes import frame as plane_frame
from profiles import LEVELS, cut, profile
from rings import frame

LABELS = ("C", "v4", "F64", "F32")


def states_for(source, row4, row5):
    return {"C": source, "v4": stages(row4)["F64"], **stages(row5)}


def edge_map(s):
    """Undirected edge → its two faces. Exclude edges with a pole endpoint."""
    edges = np.stack([s.F, np.roll(s.F, 1, axis=1)], axis=2).reshape(-1, 2)
    ends, inv, count = np.unique(np.sort(edges, 1), axis=0, return_inverse=True, return_counts=True)
    require((count == 2).all(), "closed-head")
    faces = (np.argsort(inv, kind="stable") // 3).reshape(-1, 2)
    ok = (s.ids[ends, 2] >= 0).all(axis=1)
    require(ok.sum() == 7616, "nonpolar-edges")
    return ends[ok], faces[ok]


def degrees(x, y):
    return np.rad2deg(np.arctan2(np.linalg.norm(np.cross(x, y), axis=-1), dot(x, y)))


def normals(s):
    a, b, c = mm(s)[s.F].transpose(1, 0, 2)
    n = np.cross(b-a, c-a)
    lengths = np.linalg.norm(n, axis=1)
    require((lengths > 0).all(), "zero-area-face")
    return n / lengths[:, None], lengths/2


def ring_area(s, ref):
    """Same centre-based fan area in mm² as the pinned method. No plane cut."""
    idx, center = ref[:2]
    r = s.V[idx].astype(float)-center
    return .5e6 * np.linalg.norm(np.cross(r, np.roll(r, -1, 1)), axis=2).sum(1)


def observe(raw, s, ref, geometry):
    ends, faces = geometry
    n0, a0 = normals(raw)
    n, a = normals(s)
    u, v = faces.T
    angle = degrees(n[u], n[v])
    base = degrees(n0[u], n0[v])
    inc = angle - base
    new = (angle > 90.) & (base <= 90.)
    polar = (s.ids[ends, 1] == 80).any(1)
    window = ((s.ids[ends, 1] >= 70) & (s.ids[ends, 1] <= 76)
              & (s.ids[ends, 2] >= 16) & (s.ids[ends, 2] <= 19)).all(1)
    turn = degrees(n0, n)
    changed = mm(s)-mm(raw)
    i, j = ends.T
    diff = np.linalg.norm(changed[i]-changed[j], axis=1)
    length = np.linalg.norm(mm(raw)[i]-mm(raw)[j], axis=1)
    ratio = diff/length
    fan = ring_area(s, ref)
    area_rel = fan/ring_area(raw, ref)-1
    idx, center = ref[:2]
    dr = (np.linalg.norm(s.V[idx].astype(float)-center, axis=2)-ref[3])*1000

    def edge(i):
        return dict(slots=ends[i].tolist(), labels=s.ids[ends[i], 1:].tolist(), faces=faces[i].tolist(),
                    angle_deg=float(angle[i]), before_deg=float(base[i]), increase_deg=float(inc[i]),
                    relative_motion=float(ratio[i]), delta_mm=float(diff[i]),
                    face_area_ratio=(a[faces[i]]/a0[faces[i]]).tolist())

    def face(i):
        return dict(index=int(i), slots=s.F[i].tolist(), labels=s.ids[s.F[i], 1:].tolist(),
                    turn_deg=float(turn[i]), area_mm2=float(a[i]), area_ratio=float(a[i]/a0[i]))

    filters = np.flatnonzero(new)
    return dict(edges=len(angle), max_angle=edge(angle.argmax()), max_increase=edge(inc.argmax()),
                max_relative_motion=edge(ratio.argmax()), max_difference=edge(diff.argmax()),
                newly_sharp=int(new.sum()), newly_at_terminal=int((new & polar).sum()),
                newly_in_window=int((new & window).sum()), sharp_edges=[edge(i) for i in filters],
                max_window_deg=float(angle[window].max()), above_90=int((angle > 90).sum()),
                max_turn=face(turn.argmax()), min_area_ratio=face((a/a0).argmin()),
                max_area_ratio=face((a/a0).argmax()), turned=np.flatnonzero(turn > 90).tolist(),
                minimum_face_mm2=float(a.min()), angle_percentiles=np.percentile(angle, [50, 95, 99]).tolist(),
                ring_area_mm2=fan.tolist(), ring_delta_rel=area_rel.tolist(),
                radial_mm=[float(dr.min()), float(dr.max())],
                radial_extreme_slots=[int(idx.ravel()[i]) for i in (dr.argmin(), dr.argmax())],
                max_motion_mm=float(np.linalg.norm(changed, axis=1).max())), angle


def shape(source, states, row):
    summary = {}
    for k in HEADS:
        s = source[k]
        ref, geometry = frame(s), edge_map(s)
        rec = summary[k] = dict(stages={}, steps=[], matched=[])
        angles = {}
        for stage in LABELS:
            rec["stages"][stage], angles[stage] = observe(s, states[stage][k], ref, geometry)
        # Use the v4 maximum and largest change and the v5 maximum and largest
        # change, then every edge crossing the descriptive bin in either result.
        ends, faces = geometry
        chosen = set()
        for label in ("v4", "F64"):
            a = angles[label]
            chosen |= {int(a.argmax()), int((a-angles["C"]).argmax())}
            chosen.update(np.flatnonzero((a > 90) & (angles["C"] <= 90)))
        for i in sorted(chosen):
            rec["matched"].append(dict(slots=ends[i].tolist(), labels=s.ids[ends[i], 1:].tolist(),
                                       angles_deg={name: float(a[i]) for name, a in angles.items()}))
        for step, need, logs in row[2]:
            if step["mesh"] != k:
                continue
            for phase, lu in zip(("spread", "area", "global"), logs, strict=True):
                now = replace(s, V=coords(s, lu))
                result, a = observe(s, now, ref, geometry)
                rec["steps"].append(dict(iteration=step["iteration"], phase=phase,
                                         tracked_deg=[float(a[i]) for i in sorted(chosen)],
                                         **{key: result[key] for key in (
                                             "max_angle", "max_increase", "max_relative_motion", "turned",
                                             "newly_sharp", "newly_in_window", "max_turn", "min_area_ratio",
                                             "max_area_ratio", "radial_mm")}))
    return summary


def polygons(states, h, frame):
    center, basis = frame
    out = {}
    for name, values in states.items():
        out[name] = {k: cut((mm(values[k])-center) @ basis, values[k], h)[1] for k in ci.BELLIES}
    return out


def compare_planes(source, states, control):
    result, _ = profile(source, {k: states[k] for k in LABELS[1:]})
    frame = plane_frame(source[ci.ACH])
    for h in LEVELS:
        polys = polygons(states, h, frame)
        unions = {k: union_all(list(pp.values())) for k, pp in polys.items() if None not in pp.values()}
        for label in LABELS:
            row = result[label][str(h)]
            if label in ("C", "v4"):
                old = control["C" if label == "C" else "F64"][str(h)]
                require(ci.canonical(row) == ci.canonical(old), "v4-section-control")
            if label not in unions or "C" not in unions:
                row["union"] = None
                continue
            u, base = unions[label], unions["C"]
            gain = u.difference(base).area
            loss = base.difference(u).area
            total = sum(p.area for p in polys[label].values())
            delta = u.area - base.area
            row["union"] = dict(area_mm2=u.area, sum_mm2=total, gain_mm2=gain, loss_mm2=loss,
                                net_mm2=delta, net_rel=delta/base.area,
                                balance_error_mm2=abs(gain-loss-delta),
                                excess_error_mm2=abs(total-u.area-row["overlap"]["excess_mm2"]))
    return result


def compare(batch, rows, control):
    b4, rows4, report4 = control
    require(ci.canonical(b4.manifest) == ci.canonical(batch.manifest), "control-C")
    result = {}
    for sid in ci.POSES:
        source = batch.surfaces[sid]
        states = states_for(source, rows4[sid], rows[sid])
        planes = compare_planes(source, states, report4["poses"][sid]["profiles"])
        result[sid] = dict(planes=planes, shape=shape(source, states, rows[sid]))
    require(result["key154"] == result["hold154"], "hold-shape")
    return result
