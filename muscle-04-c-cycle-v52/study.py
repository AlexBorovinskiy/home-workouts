"""Read verified observations. Stored C windows take precedence, including in a reverse phase."""
import json
import os
from pathlib import Path

import numpy as np

from base52 import (Study, Sample, ci, HEADS, require, sha, location, prior_state)
from produce import receipt, PLAN
from rows52 import decode, saved, check_row, states
from study52 import check_repeat


def restore_group(q, label, samples):
    doc = json.loads((q.root/(label+".schedule")).read_bytes())
    start = len(q.jobs)
    q.batch(samples)
    added = q.jobs[start:]
    expected = dict(plan=PLAN, targets=added, **q.signature())
    require(ci.canonical(doc) == ci.canonical(expected), "saved-schedule")
    index = json.loads((q.root/(label+".json")).read_bytes())
    require(index["plan"] == PLAN and index["schedule"] == sha(ci.canonical(doc))
            and set(index["receipts"]) == set(added), "saved-index")
    for s in added:
        require(index["receipts"][s] == receipt(q, s), "changed-receipt")
    return added


def baseline(root):
    q = Study(root)
    restore_group(q, "baseline", q.initial)
    return q


def restored(root):
    q = baseline(root)
    path = root/"cycle.json"
    if path.exists():
        run = json.loads(path.read_bytes())
        for label in run["layers"]:
            group = json.loads((root/(label+".schedule")).read_bytes())
            samples = [Sample(**{k: p[k] for k in Sample.__annotations__})
                       for p in group["samples"] if p["id"] not in q.poses]
            restore_group(q, label, samples)
        require(run["signature"] == sha(ci.canonical(q.signature())), "cycle-binding")
    return q


def stored_row(q, sid, full=False):
    """The portable package holds all arrays. Optional exact earlier logs add probe IDs."""
    w = q.w
    rep = w.run["representatives"][sid]
    values, events = {}, []
    for k in HEADS:
        source = w.surface(sid, k, "F64")
        values[k] = dict(V64=source["V"], touched=source["touched"])
        events.extend(w.stages(sid, k))
    info = dict(passes=[])
    if full:
        if not hasattr(q, "archived_probes"):
            q.archived_probes = json.loads(w.files["probes.json"])
        info["passes"] = q.archived_probes.get(rep, [])
        folder = os.environ.get("W52")
        if folder and (Path(folder)/"rows"/(rep+".zip")).is_file():
            data = (Path(folder)/"rows"/(rep+".zip")).read_bytes()
            raw, logs, info = decode(data, rep, q.poses[sid]["input_sha256"],
                                     w.run["receipts"][rep]["output"])
            for k in HEADS:
                for name in ("V64", "touched"):
                    require(ci.identical(raw[k][name], values[k][name]), "window-result")
            for (u, a), (v, b) in zip(events, logs, strict=True):
                require(u == v and ci.identical(a, b), "window-logs")
        info["available"] = bool(info["passes"])
    return values, events, info


def load_result(q, sid, full=False):
    p = q.poses[sid]
    if sid in q.w.poses:
        row = stored_row(q, sid, full)
    else:
        row = saved(q.root/"rows", sid, p)
        row[2]["available"] = True
    check_row(q.source[sid], row)
    return row


def compact(row):
    """Store integer IDs as exact small integers in F64 rows, to limit memory during a whole scan."""
    for obs in row[2]["passes"]:
        for group in ("vertex", "facet", "reverse"):
            values = obs[group]["inside"]
            obs[group]["inside"] = np.asarray(values, dtype="<f8").reshape(-1, 5)
    return row


def attach(q, sid, full=False):
    r = q.reps[sid]
    if r not in q.data:
        q.data[r] = compact(load_result(q, r, full))
    row = q.data[r]
    current = q.states[sid] = states(q.source[sid], row[0])
    if sid in q.old.poses:
        for mode in ("F64", "F32"):
            current["v51_"+mode[1:]] = prior_state(q.old, sid, q.source[sid], mode)
    if sid in q.w.poses:
        for k in HEADS:
            for mode in ("F64", "F32"):
                obj = q.w.surface(sid, k, mode)
                require(ci.identical(obj["V"], current[mode][k].V)
                        and ci.identical(obj["touched"], row[0][k]["touched"]), "window-reuse")
    q.record(sid, row[0])


def inspect_all(q):
    for sid in q.ordered():
        if sid not in q.states:
            attach(q, sid, True)
    require(check_repeat(q) == 7, "hold-return")
    return q


if __name__ == "__main__":
    q = inspect_all(restored(location()))
    print("verified", len(q.poses), "inputs", len(q.unique), "new calls", len(q.jobs))
