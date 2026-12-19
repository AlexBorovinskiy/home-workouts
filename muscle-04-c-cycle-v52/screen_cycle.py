"""Baseline only. Whole-surface ranks precede the first new midpoint."""
from collections import defaultdict, Counter
from itertools import pairwise
import json
import os

import numpy as np

from base52 import HEADS, ci, key, location, require, sha
from timeline import mid, HALVES
from grid52 import WINDOWS, local_delta
from study import inspect_all, baseline
from audit52 import canonical
from motion52 import lengths, frame, touch, compare, precision
from study52 import VERSIONS
from switches import compare_passes, affected, validate_probes
from exposure import all_views, EYES
from drift import deviations, rank
from transfers import transfer
from geometry import mm
from views5 import normals

EARLIER = frozenset(WINDOWS.values())


def write(path, report):
    data = canonical(report)
    if not path.exists():
        with path.open("xb") as f:
            f.write(data)
    require(path.read_bytes() == data, "report-agreement")
    return sha(data)


def key_triplet(i):
    return ("h5" if i == 154 else key(i), mid(i), key(i+1))


def edges(q, include_final=False):
    groups = defaultdict(list)

    def add(label, pair):
        a, b = pair
        require(q.poses[a]["time"] < q.poses[b]["time"], "time-order")
        groups[a, b].append(label)

    for label, ids in (("old", q.old.ids), ("baseline", [s.id for s in q.initial]),
                       ("keys", [key(i) for i in range(309)])):
        for pair in pairwise(ids):
            add(label, pair)
    for i in range(308):
        for pair in pairwise(key_triplet(i)):
            add("halves", pair)
    for pair in pairwise(["k154"]+["h"+str(j) for j in range(6)]):
        add("hold", pair)
    add("closure", ("k000", "k308"))
    if include_final:
        for pair in pairwise(q.ordered()):
            add("final", pair)
    return groups


def measures(q, a, b, labels):
    versions = {}
    for v in VERSIONS:
        if all(v in q.states[s] for s in (a, b)):
            versions[v] = {k: compare(q, a, b, k, v) for k in HEADS}
    return dict(labels=labels, pair=[a, b], dt_s=q.poses[b]["time"]-q.poses[a]["time"],
                index=q.poses[a]["index"], by_version=versions,
                precision={k: precision(q, a, b, k, versions["F64"][k]["local"]["id"]) for k in HEADS},
                decisions={k: compare_passes(q, a, b, k) for k in HEADS})


def peak(values, domain):
    if not domain.any():
        return None
    idx = int(np.where(domain, values, -1.).argmax())
    return [float(values[idx]), idx]


def variation(q, s, k):
    """Local change of smooth unit point normals relative to the raw pose, dimensionless."""
    def unit(mode):
        x = q.states[s][mode][k]
        return normals(mm(x), x.F)
    return (unit("F64")-unit("C")) @ frame(q.poses[s])[0]


def signature(q, view, motion, i, k):
    triplet = key_triplet(i)
    a, mid_, b = triplet
    rotation = [q.local[s][k] for s in triplet]
    tilt = [variation(q, s, k) for s in triplet]
    masks = [touch(q, s, k) for s in triplet]
    seen = [view[s]["visible"][k] for s in triplet]
    obj = q.source[a][k]
    step, known, switch, shared = [], [], [], []
    for left, right in pairwise(triplet):
        result = motion[left+">"+right]["decisions"][k]
        known.append(result is not None)
        changed, overlap = affected(obj.F, [] if result is None else result["reverse"])
        switch.append(changed)
        shared.append(overlap)
        step.append(lengths(q.local[right][k]-q.local[left][k]))
    d0, d1 = np.diff(rotation, axis=0)
    n0, n1 = np.diff(tilt, axis=0)
    bend = lengths(d1-d0)
    shading = lengths(n1-n0)
    impact = switch[0] | switch[1]
    always = seen[0] & seen[1] & seen[2]
    ever = seen[0] | seen[1] | seen[2]
    stable = (masks[0] == masks[1]) & (masks[1] == masks[2])
    all_ids = np.ones(len(obj.V), bool)
    domains = dict(all=all_ids, stable=stable, direct=impact,
                   adjacent=impact | shared[0] | shared[1],
                   exposed=ever != 0, fixed_view=always != 0, trainer=(ever & 3) != 0,
                   direct_exposed=impact & (ever != 0), direct_trainer=impact & ((ever & 3) != 0))
    metrics = dict(bend=bend, step=np.maximum(*step), normal=shading)
    ranks = {}
    for what, values in metrics.items():
        ranks[what] = {}
        for group, subset in domains.items():
            top = peak(values, subset)
            if top is None:
                continue
            value, idx = top
            d = [float(f[idx]) for f in step]
            norm = [float(np.linalg.norm(f[idx])) for f in (n0, n1)]
            choice = norm if what == "normal" else d
            half = int(choice[1] > choice[0])
            ranks[what][group] = dict(value=value, id=idx, slot=obj.ids[idx, 1:].tolist(),
                                      half=half, steps=d, normal_steps=norm,
                                      changed=[bool(x[idx]) for x in switch],
                                      visible=[int(x[idx]) for x in seen], stable=bool(stable[idx]))
    previous = [local_delta(q.poses[s], q.states[s]["v51_64"][k].V, q.source[s][k].V)
                for s in triplet]
    old = lengths(np.diff(previous, n=2, axis=0)[0])
    return dict(index=i, phase="down" if i < 154 else "up", head=k, ids=triplet,
                original_window=i in EARLIER, covered=known, changed=int(impact.sum()),
                mask_change=int((~stable).sum()), ranks=ranks, previous_bend=peak(old, all_ids),
                old_at_peak=float(old[bend.argmax()]))


def rank_triplets(records, metric="bend", domain="all", phase="down", head=HEADS[0], outside=True):
    rows = []
    for r in records:
        if r["head"] != head or r["phase"] != phase or (outside and r["original_window"]):
            continue
        top = r["ranks"][metric].get(domain)
        if top:
            rows.append(dict(index=r["index"], **top))
    return sorted(rows, key=lambda x: (-x["value"], x["index"]))


def show(records):
    for phase, indices in HALVES:
        for k in HEADS:
            for what, group in (("bend", "all"), ("step", "all"), ("bend", "direct"),
                                ("bend", "exposed"), ("bend", "trainer"), ("normal", "exposed"),
                                ("normal", "trainer")):
                rows = rank_triplets(records, what, group, phase, k)
                print(phase, k[-3:], what, group, [(r["index"], r["id"], round(r["value"], 6))
                                                   for r in rows[:5]], flush=True)


def screen(q):
    require(len(q.poses) == 927 and len(q.jobs) == 483, "baseline-size")
    probes = {s: validate_probes(q, s) for s in q.unique.values()}
    require(all(ob is not None for s, ob in probes.items() if s in q.jobs), "missing-new-logs")
    print("probe logs", sum(v is not None for v in probes.values()), flush=True)
    view = all_views(q)
    coverage = {s: dict(sha256=r["digest"], visible=(r["tags"] == 0).sum(2).tolist(),
                        unknown=(r["tags"] == 255).sum(2).tolist()) for s, r in view.items()}
    motion = {}
    for i, ((a, b), labels) in enumerate(edges(q).items()):
        motion[a+">"+b] = measures(q, a, b, labels)
        if i % 250 == 0:
            print("edge", i, a, b, flush=True)
    counts = Counter(label for r in motion.values() for label in r["labels"])
    require(counts == dict(old=750, baseline=926, halves=616, keys=308, hold=6, closure=1),
            "time-coverage")
    records = [signature(q, view, motion, i, k) for i in range(308) for k in HEADS]
    drift = list(deviations(q, motion, view, key_triplet, variation, EARLIER))
    require(len(drift) == 1232, "half-ranks")
    full = list(deviations(q, motion, view, key_triplet, variation, EARLIER, True))
    require(len(full) == 1840, "full-ranks")
    transfers = list(transfer(q, motion, view, EARLIER))
    doc = dict(drift=drift, full_drift=full, transfer=transfers, signature=sha(ci.canonical(q.signature())), counts=counts, probes=probes,
               cameras=list(EYES.items()), visibility=coverage, motion=motion, ranks=records)
    print("screen", len(records), write(q.root/"screen.json", doc), flush=True)
    show(records)
    for k in HEADS:
        for name, scope in (("local","all"), ("local","direct"), ("local","exposed"),
                            ("local","trainer"), ("normal","exposed"), ("normal","trainer")):
            rows = rank(drift, name, scope, "down", k)
            print("drift", k[-3:], name, scope,
                  [(x["index"], x["half"], x["id"], round(x["value"], 6)) for x in rows[:8]])


if __name__ == "__main__":
    os.umask(0o077)
    screen(inspect_all(baseline(location())))
