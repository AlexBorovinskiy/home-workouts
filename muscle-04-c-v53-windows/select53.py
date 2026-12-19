"""All-ID scan of the sealed first grid, followed by an immutable shortlist."""
from itertools import pairwise
import json
import os

import numpy as np

from grid53 import HEADS, HERE, LEVELS, WINDOWS, ci, key, location, require, sha
from saved53 import read
from motion52 import changes, touch, precision
from grid52 import local_delta
from switches import compare_passes, validate_probes
from screen_cycle import write


def deviation(delta):
    """Neighbour prediction along the time dimension. Both end intervals use their only neighbour."""
    require(len(delta) >= 3, "short-sequence")
    expect = np.empty_like(delta)
    expect[1:-1] = (delta[:-2]+delta[2:])/2.
    expect[0], expect[-1] = delta[1], delta[-2]
    return np.linalg.norm(delta-expect, axis=2)


def peak(array):
    i, j = np.unravel_index(array.argmax(), array.shape)
    return int(i), int(j), float(array[i, j])


def sequences(q, i):
    return [q.grid.by_tick[i][tick] for tick in sorted(q.grid.by_tick[i])]


def point(q, s, k, mode):
    if mode == "F64":
        return q.local[s][k]
    return local_delta(q.poses[s], q.states[s][mode][k].V, q.source[s][k].V)


def pick(i, k, ids, mode, q):
    delta = np.diff([point(q, s, k, mode) for s in ids], axis=0)
    result = {}
    stable = np.diff(np.stack([touch(q, s, k).astype(bool) for s in ids]), axis=0) == 0
    for label, values in (("deviation", deviation(delta)), ("norm", np.linalg.norm(delta, axis=2))):
        j, idx, value = peak(values)
        u, v, best = peak(np.where(stable, values, -1.))
        result[label] = dict(index=i, head=k, id=idx, pair=ids[j:j+2], score_mm=value,
                             step_mm=float(np.linalg.norm(delta[j, idx])), unchanged=bool(stable[j, idx]),
                             stable=dict(pair=ids[u:u+2], id=v, score_mm=best))
    return result


def edge(q, a, b, k):
    src, dst = q.source[a][k], q.source[b][k]
    require(ci.identical(src.ids, dst.ids) and ci.identical(src.F, dst.F), "noncorrespondence")
    old, new = (touch(q, s, k).astype(bool) for s in (a, b))
    stable = old == new
    record = dict(pair=[a, b], dt_s=q.poses[b]["time"]-q.poses[a]["time"],
                  entered=int((~old & new).sum()), left=int((old & ~new).sum()),
                  decisions=compare_passes(q, a, b, k))
    require(record["dt_s"] > 0, "nonpositive-step")
    for mode in ("F64", "F32"):
        left, right = (q.states[s][mode][k].V for s in (a, b))
        by_space = record[mode] = {}
        for space in ("local", "world"):
            d, raw, total = changes(q.poses[a], q.poses[b], left, right, src.V, dst.V, space == "local")
            j, p = int(d.argmax()), int(np.where(stable, d, -1).argmax())
            by_space[space] = dict(id=j, step_mm=d[j], unchanged=bool(stable[j]),
                                   source_mm=raw[j], output_mm=total[j],
                                   peak_source_mm=raw.max(), peak_output_mm=total.max(),
                                   stable_id=p, stable_mm=d[p])
    return record


def corner_candidates(q, k, row):
    a, b = row["pair"]
    reverse = row["decisions"]["reverse"]
    if not reverse:
        return
    F = q.source[a][k].F
    steps = np.linalg.norm(q.local[b][k]-q.local[a][k], axis=1)
    for r in reverse:
        u, v = F[r[3]], F[r[4]]
        union = np.union1d(u, v)
        idx = int(union[steps[union].argmax()])
        yield dict(head=k, pair=[a, b], id=idx, probe=r[:3], faces=r[3:5],
                   shared=idx in u and idx in v, step_mm=float(steps[idx]))


def scan(q):
    require(len(q.poses) == 525, "only-baseline")
    records = {s: validate_probes(q, s) for s in q.jobs}
    require(all(records.values()), "missing-logs")
    grid, tracks = {}, {}
    for i in WINDOWS:
        ids = q.grid.uniform[i]
        other = sequences(q, i)
        require(ids[0] == key(i) and ids[-1] == key(i+1) and
                np.ptp(np.diff([q.poses[s]["time"] for s in ids])) < 2.e-14, "nonuniform")
        data = grid[str(i)] = {}
        reverse = []
        for k in HEADS:
            entries = {a+">"+b: edge(q, a, b, k) for a, b in
                       dict.fromkeys((*pairwise(ids), *pairwise(other)))}
            scores = {mode: pick(i, k, ids, mode, q) for mode in ("F64", "F32")}
            data[k] = dict(edges=entries, scores=scores)
            sel = scores["F64"]["deviation"]
            tracks[f"{i:03d}_{k}"] = dict(index=i, head=k, id=sel["id"], pair=sel["pair"],
                                          probe=None, signal="local", selection="deviation",
                                          criterion_mm=sel["score_mm"])
            for a, b in pairwise(ids):
                reverse.extend(corner_candidates(q, k, entries[a+">"+b]))
        # Ties prefer earlier time, then original head and observation order.
        reverse.sort(key=lambda r: (-r["step_mm"], q.poses[r["pair"][0]]["time"]))
        data["candidates"] = reverse
        if reverse:
            r = reverse[0]
            tracks[f"{i:03d}_reverse"] = dict(index=i, head=r["head"], id=r["id"], pair=r["pair"],
                                              probe=r["probe"], signal="local", selection="corner",
                                              criterion_mm=r["step_mm"])
        print(i, "switches", len(reverse), "scores",
              [(data[k]["scores"]["F64"]["deviation"]["id"],
                round(data[k]["scores"]["F64"]["deviation"]["score_mm"], 6)) for k in HEADS],
              reverse[:1], flush=True)
    return dict(validation=records, windows=grid), tracks


def lock(root):
    q = read(root)
    screen, tracks = scan(q)
    doc = dict(screen=write(root/"screen.json", screen), binding=sha(ci.canonical(q.binding())),
               splits=LEVELS, tracks=tracks)
    digest = write(root/"selection.json", doc)
    print("selection", len(tracks), digest, flush=True)


def selection(root):
    data = (root/"selection.json").read_bytes()
    doc = json.loads(data)
    require(sha(data) == (HERE/"selection.sha256").read_text().strip()
            and doc["screen"] == sha((root/"screen.json").read_bytes())
            and doc["splits"] == LEVELS and 20 <= len(doc["tracks"]) <= 30, "selection-integrity")
    for i in WINDOWS:
        items = [r for r in doc["tracks"].values() if r["index"] == i]
        require(sorted(t["head"] for t in items if t["probe"] is None) == sorted(HEADS)
                and 2 <= len(items) <= 3, "selection-scope")
    require(all(t["index"] in WINDOWS and t["head"] in HEADS and t["signal"] == "local"
                for t in doc["tracks"].values()), "selection-limits")
    return doc


if __name__ == "__main__":
    os.umask(0o077)
    lock(location())
