"""Trace radial assignments and ring order in input-derived planes through the stored result."""
import numpy as np
from shapely import Point, Polygon

from v4_io import GM, HEADS, SOL, contact_mask, replay, require


def cross2(a, b):
    return a[..., 0]*b[..., 1]-a[..., 1]*b[..., 0]


def frame(s):
    idx = np.flatnonzero(contact_mask(s)).reshape(-1, 32)
    require(np.array_equal(s.ids[idx, 1], np.broadcast_to(np.arange(1, s.count-1)[:, None], idx.shape))
            and np.array_equal(s.ids[idx, 2], np.broadcast_to(np.arange(32), idx.shape)), "ring-order")
    center = s.C[s.ids[idx[:, 0], 1]][:, None]
    base = s.V[idx].astype(float)-center
    basis = np.linalg.svd(base-base.mean(1, keepdims=True), full_matrices=False)[2][:, :2].copy()
    projected = base @ basis.transpose(0, 2, 1)
    orientation = np.sign(cross2(projected, np.roll(projected, -1, axis=1)).sum(1))
    require(np.all(orientation != 0), "ring-plane")
    basis[:, 1] *= orientation[:, None]
    length = np.linalg.norm(base, axis=2)
    require(np.all(length > 0), "input-zero-radius")
    return idx, center, basis.transpose(0, 2, 1), length, base/length[..., None]


def ring_state(v, ref):
    idx, center, projection, start, unit = ref
    radius = v[idx].astype(float)-center
    norm = np.linalg.norm(radius, axis=2)
    fraction = norm/start
    signed = np.einsum("ijk,ijk->ij", radius, unit)
    lateral = np.linalg.norm(radius-signed[..., None]*unit, axis=2)*1000
    p = radius @ projection
    q = np.roll(p, -1, axis=1)
    defined = (np.linalg.norm(p, axis=2) > 0) & (np.linalg.norm(q, axis=2) > 0)
    angle = np.rad2deg(np.arctan2(cross2(p, q), np.einsum("ijk,ijk->ij", p, q)))
    origin = Point(0., 0.)
    simple, contains = [], []
    for xy in p:
        polygon = Polygon(xy)
        simple.append(polygon.is_valid)
        contains.append(polygon.is_valid and polygon.contains(origin))
    return dict(rings=len(idx), slots=idx.size, min_fraction=float(fraction.min()),
                max_fraction=float(fraction.max()), min_slot=int(idx.ravel()[fraction.argmin()]),
                min_radius_mm=float(norm.min()*1000), zero_slots=idx[norm == 0].tolist(),
                nonpositive_projection_slots=idx[signed <= 0].tolist(),
                max_off_axis_mm=float(lateral.max()), undefined_angles=idx[~defined].tolist(),
                nonpositive_steps=idx[(angle <= 0) & defined].tolist(),
                min_degrees=float(angle[defined].min()) if defined.any() else None,
                non_simple=[i+1 for i, x in enumerate(simple) if not x],
                center_outside=[i+1 for i, x in enumerate(contains) if not x],
                per_ring_min_degrees=[float(a[m].min()) if m.any() else None
                                      for a, m in zip(angle, defined, strict=True)],
                per_ring_min_fraction=fraction.min(1).tolist())


def pass_summary(source, events, stats):
    """An invalid facet centre becomes t=0. A failed vertex centre invokes fallback."""
    passes = stats["passes"]
    require(stats["calls"] == list(HEADS), "radial-calls")
    expected = []
    for k in HEADS:
        for it in range(1, max(p["iteration"] for p in passes if p["mesh"] == k)+1):
            expected += [(k, it, master) for master in ((SOL,) if k == GM else (SOL, GM))]
    def key(p):
        return p["mesh"], p["iteration"], p["master"]
    require([key(p) for p in passes] == expected, "pass-order")
    require(max(p["iteration"] for p in passes) == stats["last_iteration_index"]+1, "iterations")
    require(all(p["mixed"] == 64 and p["sampled_faces"] == 5056 for p in passes), "mixed-coverage")
    require({key(p): p["fallback"] for p in passes if p["fallback"]} ==
            {key(e): a.tolist() for e, a, _ in events if e["phase"] == "fallback"}, "fallback-log")
    require(all(contact_mask(source[p["mesh"]])[p["fallback"]].all() for p in passes), "fallback-slots")
    scalar = ("vertex_tests", "facet_tests", "mixed_inside", "reverse")
    arrays = ("fallback", "facet_no_exit", "reverse_clamps")
    return dict(passes=len(passes), **{k: sum(p[k] for p in passes) for k in scalar},
                **{k: sum(len(p[k]) for p in passes) for k in arrays},
                shrink_to_zero=sum(t == 1 for e, _, _ in events if e["phase"] == "shrink"
                                   for t in e["fractions"]))


def trace(source, row):
    current, heads, events, stats = row
    refs = {k: frame(source[k]) for k in HEADS}
    report = dict(passes=pass_summary(source, events, stats), stages={}, writes=[])
    for step, idx, before, after in replay(source, heads, events):
        state = ring_state(after, refs[step["mesh"]])
        report["writes"].append(dict(mesh=step["mesh"], master=step["master"],
                                     phase=step["phase"], iteration=step["iteration"], state=state))
    for stage, v in (("C", {k: source[k].V for k in HEADS}),
                     ("F64", {k: heads[k].V64 for k in HEADS}),
                     ("F32", {k: current[k].V for k in HEADS})):
        report["stages"][stage] = {k: ring_state(v[k], refs[k]) for k in HEADS}
    return report
