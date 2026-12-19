"""Paired increments. All clocks and ID correspondences are original or bound to the source player."""
from collections import defaultdict
from itertools import pairwise

import numpy as np

from inputs52 import require, ci, HEADS, m
from grid52 import TARGETS, WINDOWS, local_delta
from study52 import VERSIONS


def endpoints(q):
    """Index each actual edge once, even if several tests use it."""
    edges = defaultdict(list)

    def add(label, pair):
        a, b = pair
        require(a in q.poses and b in q.poses and q.poses[a]["time"] < q.poses[b]["time"], "pair")
        edges[a, b].append(label)

    def successive(label, ids):
        for i, pair in enumerate(pairwise(ids)):
            add(label+"/"+str(i), pair)

    for name, case in q.small.events.items():
        add(name+"/keys", case["keys"])
        for key in ("adjacent_keys", "adjacent_halves"):
            for side, pair in enumerate(case[key]):
                add(f"{name}/{key}/{side}", pair)
        for record in case["levels"]:
            for kind in ("event", "control"):
                add(f"{name}/{kind}/{record['level']}", record[kind])
        successive(name+"/original", case["window"])
        points = q.grid.by_tick[WINDOWS[name]]
        successive(name+"/all", [points[i] for i in sorted(points)])

    for name, track in q.grid.tracks.items():
        for i, edge in enumerate(track):
            add(f"{name}/grid/{i}", q.grid.pair(edge))
    for name, path in q.grid.paths.items():
        for item in path:
            for kind in ("pair", "sibling"):
                if kind in item:
                    add(f"{name}/{kind}/{item['level']}", item[kind])

    successive("bottom", ["m153", "k154", *(f"h{i}" for i in range(6)), "m154"])
    add("hold", ["k154", "h2"])
    add("closure", ["k000", "k308"])
    require(set(v for t in edges for v in t) == set(q.poses), "temporal-coverage")
    return edges


def frame(p):
    mat = np.reshape(p["body_to_world"]["tibia"], (4, 4), order="F")
    return mat[:3, :3], mat[:3, 3]


def body(p, v):
    r, t = frame(p)
    return (v.astype(float)-t) @ r


def touch(q, sid, k, prior=False):
    if prior:
        return q.old.surface(sid, k, "F64")["touched"].astype(bool)
    return q.data[q.reps[sid]][0][k]["touched"]


def lengths(x):
    return np.linalg.norm(x, axis=1)


def changes(left, right, out_a, out_b, src_a, src_b, local=False):
    a, b = out_a.astype(float), out_b.astype(float)
    if local:
        d = local_delta(right, b, src_b) - local_delta(left, a, src_a)
        raw = (body(right, src_b)-body(left, src_a))*1000
        final = (body(right, b)-body(left, a))*1000
    else:
        d = (b-src_b)*1000 - (a-src_a)*1000
        raw, final = (src_b.astype(float)-src_a)*1000, (b-a)*1000
    return lengths(d), lengths(raw), lengths(final)


def summarize(values, unchanged, target):
    step, raw, corrected = values
    i, j = int(step.argmax()), int(corrected.argmax())
    same = int(np.where(unchanged, step, -1).argmax())
    require(unchanged[same], "empty-mask")
    return dict(peak=float(step[i]), id=i, unchanged=bool(unchanged[i]),
                stable_peak=float(step[same]), stable_id=same, p99=float(np.percentile(step, 99)),
                rms=float(np.sqrt(np.mean(step**2))), raw_peak=float(raw.max()),
                corrected_peak=float(corrected[j]), corrected_id=j,
                raw_at_peak=float(raw[i]), corrected_at_peak=float(corrected[i]),
                target=float(step[target]), target_unchanged=bool(unchanged[target]),
                raw_target=float(raw[target]), corrected_target=float(corrected[target]))


def compare(q, a, b, k, version):
    p, r = q.poses[a], q.poses[b]
    old = version.startswith("v51")
    x, y = (touch(q, s, k, old) for s in (a, b))
    va, vb = (q.states[s][version][k].V for s in (a, b))
    sa, sb = (q.source[s][k] for s in (a, b))
    require(ci.identical(sa.ids, sb.ids) and ci.identical(sa.F, sb.F), "correspondence")
    out = dict(entered=int((~x & y).sum()), left=int((x & ~y).sum()))
    for space in ("world", "local"):
        values = changes(p, r, va, vb, sa.V, sb.V, space == "local")
        out[space] = summarize(values, x == y, TARGETS[k][0])
    if version == "F64":
        require(out["local"]["peak"] == q.delta(k, a, b), "sampling-agreement")
    return out


def precision(q, a, b, k, peak):
    """Observe rounding of the result separately from the spacing of the only available input."""
    x, y = [q.source[s][k].V for s in (a, b)]
    identical = x.view("<u4") == y.view("<u4")
    ulp = np.maximum(np.spacing(np.abs(x)), np.spacing(np.abs(y))).astype(float)*1000
    errors = []
    for s in (a, b):
        precise, rounded = q.states[s]["F64"][k].V, q.states[s]["F32"][k].V
        errors.append(local_delta(q.poses[s], rounded, precise))
    effect = lengths(errors[1]-errors[0])
    return dict(unchanged_components=int(identical.sum()), unchanged_vertices=int(identical.all(1).sum()),
                max_input_spacing_mm=float(ulp.max()), at_peak_spacing_mm=ulp[peak].tolist(),
                same_components_at_peak=int(identical[peak].sum()), rounded_step_error_mm=float(effect[peak]),
                worst_step_rounding_mm=float(effect.max()), worst_step_rounding_id=int(effect.argmax()))


def temporal(q):
    data = {}
    for (a, b), names in endpoints(q).items():
        versions = {}
        for version in VERSIONS:
            if all(version in q.states[s] for s in (a, b)):
                versions[version] = {k: compare(q, a, b, k, version) for k in HEADS}
        data[a+">"+b] = dict(labels=names, pair=[a, b], dt_s=q.poses[b]["time"]-q.poses[a]["time"],
                              by_version=versions, precision={k: precision(q, a, b, k, versions["F64"][k]["local"]["id"])
                                                             for k in HEADS})
    return data


def history(q, sid, k, prior=False):
    if not prior:
        return [(meta, f) for meta, f in q.data[q.reps[sid]][1] if meta["mesh"] == k]
    record = q.old.report["history"][q.old.poses[sid]["representative"]]
    return [(meta, q.old.array("trace/fields")[record["offset"]+j])
            for j, meta in enumerate(record["steps"]) if meta["mesh"] == k]


def signed_increments(radius, previous, fields):
    factors = np.exp(np.vstack([previous, fields[1:4]]))
    return radius*np.diff(factors, axis=0)


def stages(q, sid, k, prior=False):
    """Observed radial contributions per vertex, signed outwards in mm. No counterfactual passes."""
    surface = q.source[sid][k]
    center = surface.C[surface.ids[:, 1]]
    basis = surface.V.astype(float)-center
    radius = lengths(basis)*1000
    previous = np.zeros_like(radius)
    pieces = []
    for meta, fields in history(q, sid, k, prior):
        pieces.append(signed_increments(radius, previous, fields))
        previous = fields[3]
    v = q.states[sid]["v51_64" if prior else "F64"][k].V
    require(ci.identical(m.coords(surface, previous), v), "historic-trace")
    total = sum(pieces, np.zeros((3, len(radius))))
    direction = basis/np.where(radius > 0, radius/1000, 1.)[:, None]
    projected = np.sum(direction*(v-surface.V), axis=1)*1000
    return total, pieces, float(np.max(np.abs(projected-total.sum(axis=0))))


def stage_record(q, sid, k, ids, prior=False):
    total, pieces, error = stages(q, sid, k, prior)
    passed = []
    for (meta, f), effects in zip(history(q, sid, k, prior), pieces, strict=True):
        passed.append(dict(iteration=meta["iteration"], signed=effects[:, ids].T.tolist(),
                           fields=f[:, ids].T.tolist(), requests=int((f[0] < 0).sum())))
    return dict(passes=passed, signed=total[:, ids].T.tolist(), projection_error_mm=error)


def differences(q, a, b, k, item, prior=False):
    local = item["local"]
    ids = list(dict.fromkeys([TARGETS[k][0], local["id"], local["stable_id"], item["world"]["id"]]))
    left, right = (stage_record(q, s, k, ids, prior) for s in (a, b))
    signed = np.subtract(right["signed"], left["signed"])
    return dict(ids=ids, left=left, right=right, increments=signed.tolist())


def focus(q, motion):
    out = {}
    for key, record in motion.items():
        if not any("/event/" in name or "/control/" in name or "/pair/" in name or
                   "/sibling/" in name or "/adjacent_" in name for name in record["labels"]):
            continue
        out[key] = {v: {k: differences(q, *record["pair"], k, vals[k], v == "v51_64") for k in HEADS}
                    for v, vals in record["by_version"].items() if v in ("F64", "v51_64")}
    return out
