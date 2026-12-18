"""Compare stored C/v4/v5 with the one cf56ccc output. All ratios are geometric."""
from dataclasses import replace

import numpy as np

from v51_io import GL, GM, HEADS, ci, coords, require
from assess import stages
from geometry import mm
from measure51 import TARGETS
from rings import frame
from shape5 import edge_map, normals, observe

STATES = ("C", "v4", "v5", "F64", "F32")
# name, mesh, first and last ring, first and last angular slot
WINDOWS = {"GM": (GM, 67, 75, 1, 2), "GL_in": (GL, 70, 76, 16, 19), "GL_out": (GL, 67, 79, 30, 31)}


def states_for(source, row4, row5, row):
    return {"C": source, "v4": stages(row4)["F64"], "v5": stages(row5)["F64"], **stages(row)}


def mask(s, window):
    k, lo, hi, first, last = WINDOWS[window]
    require(k == s.mesh, "head-window")
    r, j = s.ids[:, 1:].T
    return (r >= lo) & (r <= hi) & (j >= first) & (j <= last)


def stretches(before, after):
    """Per-triangle 3×2 map from an orthonormal basis of the original face."""
    x = (before[:, 1:] - before[:, :1]).transpose(0, 2, 1)
    y = (after[:, 1:] - after[:, :1]).transpose(0, 2, 1)
    g = x.transpose(0, 2, 1) @ x
    l = np.linalg.cholesky(g)
    gradient = np.linalg.solve(l, y.transpose(0, 2, 1)).transpose(0, 2, 1)
    values = np.linalg.svd(gradient, compute_uv=False)
    require(np.isfinite(values).all() and (values > 0).all(), "stretch-finite")
    return values[:, 0], values[:, 1]


def ratios(s, now):
    idx = np.flatnonzero(~s.cap[s.F].any(1))
    require(len(idx) == 5024, "nonterminal-faces")
    large, small = stretches(mm(s)[s.F[idx]], mm(now)[s.F[idx]])
    ratio = normals(now)[1][idx]/normals(s)[1][idx]
    discrepancy = np.abs(ratio-large*small)
    require(np.allclose(ratio, large*small, rtol=1e-11, atol=1e-12), "area-product")
    k = s.mesh
    tracked = int(np.flatnonzero(idx == TARGETS[k]).item())

    def details(i):
        return dict(face=int(idx[i]), labels=s.ids[s.F[idx[i]], 1:].tolist(),
                    large=float(large[i]), small=float(small[i]), area_ratio=float(ratio[i]))
    return dict(count=len(idx), target=details(tracked), minimum=details(small.argmin()),
                maximum=details(large.argmax()), p99_large=float(np.percentile(large, 99)),
                min_area=details(ratio.argmin()), max_area=details(ratio.argmax()),
                product_error=float(discrepancy.max()))


def relative_radius(s, state, selected):
    ctr = s.C[s.ids[selected, 1]]
    return 1000*(np.linalg.norm(state.V[selected].astype(float)-ctr, axis=1)
                 - np.linalg.norm(s.V[selected].astype(float)-ctr, axis=1))


def anchors(raw, s, edges, angles, base_angles):
    """Same slots and same edges in every state, including the previously flagged edge."""
    ends = edges[0]
    result = {}
    for label, (k, *_) in WINDOWS.items():
        if raw.mesh != k:
            continue
        select = mask(raw, label)
        scope = select[ends].all(1)
        dr = relative_radius(raw, s, select)
        result[label] = dict(radial_mm=dr.tolist(), min_mm=float(dr.min()), max_mm=float(dr.max()),
                             angle_deg=float(angles[scope].max()),
                             newly_sharp=int((scope & (angles > 90) & (base_angles <= 90)).sum()))
    if raw.mesh == GM:
        idx = ((raw.ids[ends, 2] == 2).all(1) & (raw.ids[ends, 1] == [70, 71]).all(1))
        result["GM"]["edge_deg"] = float(angles[idx].item())
        target = (raw.ids[:, 1] == 71) & np.isin(raw.ids[:, 2], (1, 2))
        result["GM"]["row71_mm"] = relative_radius(raw, s, target).tolist()
    return result


def shape(source, states, row):
    result = {}
    for k in HEADS:
        raw = source[k]
        ref, edges = frame(raw), edge_map(raw)
        rec = result[k] = dict(stages={}, steps=[])
        for mode in STATES:
            s = states[mode][k]
            a, angles = observe(raw, s, ref, edges)
            if mode == "C":
                base_angles = angles
            a["windows"] = anchors(raw, s, edges, angles, base_angles)
            a["distortion"] = ratios(raw, s)
            a["radial_peak_label"] = raw.ids[a["radial_extreme_slots"][1], 1:].tolist()
            rec["stages"][mode] = a
        for event, need, logs in row[2]:
            if event["mesh"] != k:
                continue
            for phase, lu in zip(("spread", "area", "global"), logs, strict=True):
                s = replace(raw, V=coords(raw, lu))
                a, angles = observe(raw, s, ref, edges)
                rec["steps"].append(dict(phase=phase, iteration=event["iteration"],
                                         windows=anchors(raw, s, edges, angles, base_angles),
                                         newly_sharp=a["newly_sharp"], terminal=a["newly_at_terminal"],
                                         turned=a["turned"], target=ratios(raw, s)["target"]))
    return result
