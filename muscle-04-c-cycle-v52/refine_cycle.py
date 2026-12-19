"""One finite set of nested brackets. The probe and vertex are fixed before any new sampling."""
from itertools import pairwise
import json
import os

import numpy as np

from base52 import HEADS, HERE, at, ci, key, location, require, sha
from study import inspect_all, attach, baseline, restore_group
from produce import execute, seal
from producer52 import producer
from switches import observations
from screen_cycle import EARLIER, variation

UNITS = 1 << 21


def slot(q, i, sid):
    if sid == key(i+1):
        return UNITS
    p = q.poses[sid]
    require(p["index"] == i and (p["kind"] != "hold" or sid == "h5"), "bracket-clock")
    tick = int(round(p["alpha"]*UNITS))
    # Only map the known dyadic source slots. Keep their exact saved times, including midpoint rounding.
    start, end = q.cap.clock[i][1] or q.cap.clock[i][0], q.cap.clock[i+1][0]
    t = start + (end-start)*(tick/UNITS)
    require(0 <= tick < UNITS and abs(p["time"]-t) <= 8*np.spacing(end), "not-dyadic")
    return tick


def midpoint(q, i, pair):
    require(0 <= i < 308 and i not in EARLIER, "old-window")
    a, b = pair
    x, y = slot(q, i, a), slot(q, i, b)
    require(x < y and (x+y) % 2 == 0, "exhausted-clock")
    tick = (x+y)//2
    present = [s for s, p in q.poses.items() if p["index"] == i and p["kind"] == "interpolated"
               and slot(q, i, s) == tick]
    if present:
        require(len(present) == 1, "duplicate-mid")
        return present[0], None
    start, end = q.cap.clock[i][1] or q.cap.clock[i][0], q.cap.clock[i+1][0]
    sid = f"c{i:03d}_{tick:07d}"
    p = at(q.cap.clock, i, start+(end-start)*(tick/UNITS), sid)
    require(sid not in q.poses and p.time not in q.active_times and
            q.poses[a]["time"] < p.time < q.poses[b]["time"], "unmatched-slot")
    return sid, p


def observed(q, sid, track):
    k, idx = track["head"], track["id"]
    if track["signal"] == "normal":
        return variation(q, sid, k)[idx]
    return q.local[sid][k][idx]


def face(q, sid, track):
    if track.get("probe") is None:
        return None
    it, master, idx = track["probe"]
    logs = observations(q, sid, track["head"])
    require(logs is not None, "missing-probe-log")
    arr = logs.get((it, master, "reverse"))
    if arr is None:
        return None
    rows = arr[(arr[:, 0] == idx) & (arr[:, 3] == 1)]
    require(len(rows) <= 1, "duplicate-probe")
    return int(rows[0, 1]) if len(rows) else None


def branch(faces, magnitudes):
    """Keep the changed triangle if the same retained master probe uniquely brackets it."""
    a, m, b = faces
    if None not in faces and a != b and m in (a, b):
        return int(a == m), "reverse"
    return int(magnitudes[1] > magnitudes[0]), "fixed-id"


def advance(q, track, a, middle, b):
    sequence = (a, middle, b)
    v = [observed(q, s, track) for s in sequence]
    values = [float(np.linalg.norm(y-x)) for x, y in pairwise(v)]
    faces = [face(q, s, track) for s in sequence]
    j, reason = branch(faces, values)
    edges = [[a, middle], [middle, b]]
    return dict(triplet=list(sequence), pair=edges[j], sibling=edges[1-j], faces=faces,
                magnitudes=values, reason=reason, index=j)


def selection(root):
    raw = (root/"selection.json").read_bytes()
    doc = json.loads(raw)
    require(sha(raw) == (HERE/"selection.sha256").read_text().strip()
            and doc["screen"] == sha((root/"screen.json").read_bytes()), "locked-selection")
    require(doc["splits"] in range(1, 12) and doc["tracks"]
            and all(t["index"] not in EARLIER and t["head"] in HEADS
                    and t["signal"] in ("local", "normal") for t in doc["tracks"].values()), "limits")
    return doc


def campaign(root):
    require(not (root/"cycle.json").exists(), "complete")
    plan = selection(root)
    q = inspect_all(baseline(root))
    require(sha(ci.canonical(q.signature())) == plan["signature"], "selection-grid")
    tracks = plan["tracks"]
    paths = {name: [dict(pair=item["pair"])] for name, item in tracks.items()}
    levels, logs = [], []
    with producer(q.cap.rim) as tc:
        for i in range(plan["splits"]):
            fresh, mids = {}, {}
            for name, track in tracks.items():
                mid, item = midpoint(q, track["index"], paths[name][-1]["pair"])
                mids[name] = mid
                if item is not None:
                    require(fresh.setdefault(mid, item) == item, "clock-conflict")
            label = f"detail{i+1:02d}"
            samples = sorted(fresh.values(), key=lambda p: p.time)
            start = len(q.jobs)
            if samples:
                if (root/(label+".json")).exists():
                    restore_group(q, label, samples)
                else:
                    batch = q.batch(samples, check_cache=True)
                    execute(q, tc, batch, q.jobs[start:], label)
                levels.append(label)
                for p in samples:
                    attach(q, p.id, True)
            for name, track in tracks.items():
                a, b = paths[name][-1]["pair"]
                paths[name].append(advance(q, track, a, mids[name], b))
            code = seal(root/(label+".paths"), paths)
            logs.append(dict(label=label, digest=code, fresh=len(fresh), new=len(q.jobs)-start))
            print("level", i+1, "new", len(q.jobs)-start, "total", len(q.poses), code, flush=True)
    for ext in ("begun", "json", "zip"):
        require({p.stem for p in (root/"rows").glob("*."+ext)} == set(q.jobs), "single-use-records")
    doc = dict(layers=levels, logs=logs, paths=paths, selection=sha((root/"selection.json").read_bytes()),
               signature=sha(ci.canonical(q.signature())), samples=len(q.poses), distinct=len(q.unique),
               new_calls=len(q.jobs))
    print("complete", len(q.poses), len(q.jobs), seal(root/"cycle.json", doc), flush=True)


if __name__ == "__main__":
    os.umask(0o077)
    campaign(location())
