"""Inspect retained/direct test boundaries using only the actual saved poses and pass logs."""
import numpy as np

from grid53 import GM, GL, HEADS, require
from motion52 import history
from events_full import local_probes, pre_state
from effect53 import parts
from attribution52 import projection
from separation import signed


def point(x, kind, probe):
    if kind == "vertex":
        return x.V[probe].astype(float), [probe]
    require(kind == "facet", "forward-kind")
    f, sub = divmod(probe, 4)
    ids = x.F[f]
    a, b, c = x.V[ids].astype(float)
    # The producer assigns a request to every eligible corner even for an edge-midpoint probe.
    return ((a+b)/2, (b+c)/2, (c+a)/2, (a+b+c)/3)[sub], ids.tolist()


def record(q, s, k, it, master):
    rows = [p for p in q.data[q.reps[s]][2]["passes"]
            if (p["mesh"], p["iteration"], p["master"]) == (k, it, master)]
    require(len(rows) <= 1, "duplicate-pass")
    return rows[0] if rows else None


def forward(q, s, k, it, master, kind, probe):
    p = record(q, s, k, it, master)
    if p is None:
        return None
    data = p[kind]["inside"]
    rows = data[data[:, 0] == probe]
    require(len(rows) <= 1, "duplicate-probe")
    return rows[0] if len(rows) else None


def at_gate(q, s, k, event, tc):
    it, master = event["iteration"], event["master"]
    kind, probe = event["kind"], event["probe"]
    test = forward(q, s, k, it, master, kind, probe)
    surface = pre_state(q, s, k, it)
    target = q.states[s]["F64"][master]
    v, assigned = point(surface, kind, probe)
    fid = int(test[1])
    candidate = projection(v, target.V[target.F[fid]].astype(float))
    distance = np.linalg.norm(candidate-v)*1000
    whole = signed(tc, v, target)
    # Keep included, terminal-filtered and below-band decisions distinct.
    require(bool(test[3]) == (not test[4] and test[2] > tc.ON_SURFACE*1000), "retention")
    ids, values = record(q, s, k, it, master)["before_reverse"]
    prior = dict(zip(ids, values, strict=True))
    stages = history(q, s, k)
    need = stages[it-1][1][0] if len(stages) >= it else np.zeros(len(surface.V))
    return dict(face=fid, logged_mm=test[2], retained=bool(test[3]), terminal=bool(test[4]), assigned=assigned,
                projection_mm=distance, all_triangles=whole, discrepancy_mm=test[2]-whole["unsigned_mm"],
                before_reverse=[prior.get(j, 0.) for j in assigned], need=need[assigned].tolist())


def common_switch(q, old, common, index, k, event):
    """Check if this probe already crosses the same retention boundary on saved v5.2 times."""
    it, master, kind, p = (event[f] for f in ("iteration", "master", "kind", "probe"))
    seq, identical = [], []
    for s in common[index]:
        x, y = (forward(model, s, k, it, master, kind, p) for model in (old, q))
        identical.append((x is None and y is None) or
                         (x is not None and y is not None and np.array_equal(x, y)))
        seq.append((s, x))
    hits = []
    for (a, x), (b, y) in zip(seq, seq[1:]):
        if x is None or y is None or x[4] or y[4] or x[3] == y[3]:
            continue
        hits.append(dict(pair=[a, b], faces=[int(x[1]), int(y[1])], mm=[x[2], y[2]]))
    return dict(times=len(seq), identical=sum(identical), previous=hits)


def affected(q, old, common, index, pair, k, idx, tc):
    a, b = pair
    info = parts(q, a, b, k, idx, True)
    gates = []
    for event in info["local_probe_changes"]:
        x, y = event["left"], event["right"]
        if event["kind"] == "reverse" or x is None or y is None or x["excluded"] or y["excluded"]:
            continue
        if x["retained"] == y["retained"]:
            continue
        endpoints = [at_gate(q, s, k, event, tc) for s in pair]
        which = event["iteration"]-1
        peaks = [e["largest_id"] for e in info["stencil"] if e["iteration"] == which+1]
        gates.append(dict(observation=event, endpoints=endpoints, same_face=x["face"] == y["face"],
                          contains_largest=bool(peaks and peaks[0] in endpoints[0]["assigned"]),
                          prior=common_switch(q, old, common, index, k, event)))
    return dict(head=k, id=idx, mm=info["total_mm"], signed_mm=info["signed_mm"],
                stencils=info["stencil"], gates=gates)


def local_transfer(q, pair, j):
    """GL's retained forward queries against GM. An association, not a counterfactual cause."""
    a, b = pair
    logs = [record(q, s, GL, 1, GM) for s in pair]
    if any(x is None for x in logs):
        return []
    steps = np.linalg.norm(q.local[b][GM]-q.local[a][GM], axis=1)
    results = []
    for kind in ("vertex", "facet"):
        def take(row):
            return {int(hit[0]): hit for hit in row[kind]["inside"] if hit[3]}
        left, right = [take(log) for log in logs]
        for i in sorted(left.keys() & right.keys()):
            if kind == "vertex" and j != i:
                continue
            if kind == "facet" and j not in q.source[a][GL].F[i//4]:
                continue
            x, y = left[i], right[i]
            f, g = int(x[1]), int(y[1])
            ids = np.union1d(*q.source[a][GM].F[[f, g]])
            v = int(ids[steps[ids].argmax()])
            need_before = []
            for row in logs:
                inds, vals = row["before_reverse"]
                need_before.append(dict(zip(inds, vals, strict=True)).get(j, 0.))
            results.append(dict(kind=kind, probe=i, faces=[f, g], depths_mm=[x[2], y[2]],
                                motion_mm=steps[v], gm_vertex=v, before_reverse=need_before))
    return sorted(results, key=lambda r: -abs(r["depths_mm"][1]-r["depths_mm"][0]))


def observe(q, old, common, run, tc):
    out = {}
    for name, spec in run["tracks"].items():
        k, j, i = spec["head"], spec["id"], spec["index"]
        pair = run["paths"][name][-1]["pair"]
        a, b = pair
        obs = out[name] = dict(pair=pair, target=affected(q, old, common, i, pair, k, j, tc), peaks={})
        for head in HEADS:
            step = np.linalg.norm(q.local[b][head]-q.local[a][head], axis=1)
            idx = int(step.argmax())
            obs["peaks"][head] = (obs["target"] if (head, idx) == (k, j) else
                                  affected(q, old, common, i, pair, head, idx, tc))
        if k == GL:
            obs["forward_from_GM"] = local_transfer(q, pair, j)
    return out
