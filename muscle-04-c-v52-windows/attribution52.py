"""Explain evidence at first-pass face changes, using only recorded hits and unchanged geometry."""
from collections import Counter

import numpy as np

from inputs52 import HEADS, require
from motion52 import history, stages


def projection(p, tri):
    """Project on one known triangle only. No search, stepping or model updates."""
    v, w = tri[1:]-tri[0]
    xyz = np.column_stack((v, w))
    a, b = np.linalg.solve(xyz.T @ xyz, xyz.T @ (p-tri[0]))
    if a >= 0 and b >= 0 and a+b <= 1:
        return tri[0]+a*v+b*w
    edges = np.roll(tri, -1, axis=0)-tri
    lam = ((p-tri)*edges).sum(1) / (edges*edges).sum(1)
    points = tri + np.clip(lam, 0., 1.)[:, None]*edges
    return points[np.argmin(np.linalg.norm(p-points, axis=1))]


def first_hits(q, sid, k):
    return {(r["master"], sample, i): (f, d) for r in q.data[q.reps[sid]][2]["passes"]
            if r["mesh"] == k and r["iteration"] == 1
            for sample in ("vertex", "facet", "reverse")
            for i, f, d, kept, excluded in r[sample]["inside"] if kept}


def contribution(q, sid, head, master, vertex, face, d, peak):
    """Check if the request from this logged triangle accounts for the saved min at its corners."""
    a = q.source[sid][head]
    p = q.states[sid]["F64"][master].V[vertex].astype(float)
    corners = a.F[face]
    cf = a.C[a.ids[corners, 1]].mean(0)
    u = projection(p, a.V[corners].astype(float))
    distance = float(np.linalg.norm(p-u))
    log = float(np.log(1-min(.999, (distance+1e-9)/max(np.linalg.norm(u-cf), 1e-9))))
    need = history(q, sid, head)[0][1][0]
    return dict(face=face, ids=corners.tolist(), includes_peak=bool(peak in corners),
                observed_distance_mm=d, projection_error_mm=distance*1000-d,
                log_request=log, recorded_at_peak=float(need[peak]), need_minus_log=float(need[peak]-log),
                corner_need=need[corners].tolist())


def changes(q, a, b, k, peak):
    pair = a, b
    x, y = (first_hits(q, s, k) for s in pair)
    info = {kind: Counter() for kind in ("vertex", "facet", "reverse")}
    reverse = []
    for key in sorted(set(x) | set(y)):
        master, kind, i = key
        if key not in x or key not in y:
            info[kind]["entered" if key not in x else "left"] += 1
            continue
        if x[key][0] == y[key][0]:
            info[kind]["same_face"] += 1
            continue
        info[kind]["changed_face"] += 1
        if kind == "reverse":
            vals = [contribution(q, s, k, master, i, *hits[key], peak)
                    for s, hits in zip(pair, (x, y), strict=True)]
            reverse.append(dict(master=master, vertex=i, left=vals[0], right=vals[1],
                                shared=sorted(set(vals[0]["ids"]) & set(vals[1]["ids"]))))
    decisions = []
    def raw(s):
        return {(step["master"], kind, hit[0]): hit[1:] for step in q.data[q.reps[s]][2]["passes"]
                if step["mesh"] == k and step["iteration"] == 1
                for kind in ("vertex", "facet", "reverse") for hit in step[kind]["inside"]}
    if set(x) != set(y):
        before, after = raw(a), raw(b)
        for master, kind, i in sorted(set(x) ^ set(y)):
            key = master, kind, i
            decisions.append(dict(master=master, probe=kind, index=i,
                                  left=before.get(key), right=after.get(key)))
    out = dict(peak=peak, probes=info, reverse=reverse, decisions=decisions)
    fields = [history(q, s, k) for s in pair]
    out["applied"] = [len(f) for f in fields]
    if all(fields):
        need = fields[1][0][1][0]-fields[0][0][1][0]
        j = int(np.argmax(np.abs(need)))
        out.update(first_request_peak_id=j, first_request_delta=float(need[j]),
                   direct_at_peak=[float(f[0][1][0, peak]) for f in fields],
                   spread_at_peak=[float(f[0][1][1, peak]) for f in fields])
    return out


def summarize(q, motion):
    observed, passes = {}, {}
    totals = Counter()
    for sid in q.jobs:
        counters = Counter()
        for step in q.data[sid][2]["passes"]:
            counters["reverse_clamps"] += step["reverse_clamps"]
            for kind in ("vertex", "facet", "reverse"):
                item = step[kind]
                counters[kind+"_missing_exit"] += item["no_exit"]
                counters[kind+"_floor"] += item["floor"]
                counters[kind+"_retained"] += item["retained"]
                require(item["retained"] == sum(hit[3] for hit in item["inside"]), "pass-accounting")
        totals.update(counters)
        passes[sid] = dict(tally=counters,
                           applied={k: len(history(q, sid, k)) for k in HEADS})
    for key, item in motion.items():
        if not any("/pair/" in s or "/event/" in s or "/sibling/" in s for s in item["labels"]):
            continue
        observed[key] = {k: changes(q, *item["pair"], k, item["by_version"]["F64"][k]["local"]["id"])
                         for k in HEADS}
    errors = {("v51" if prior else "v52"): max(stages(q, s, k, prior)[2] for k in HEADS
              for s in (q.grid.original if prior else q.poses)) for prior in (False, True)}
    return dict(focus=observed, passes=passes, pass_totals=totals, projection_error_mm=errors)
