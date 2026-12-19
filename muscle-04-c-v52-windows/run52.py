"""One finite invocation series. A begun input without a committed result blocks automatic retries."""
from concurrent.futures import ProcessPoolExecutor
import json
import multiprocessing as mp
import os
from time import monotonic

import numpy as np

from inputs52 import Inputs, ci, location, m, require, sha
from grid52 import DEPTH
from producer52 import once, preflight, producer
from rows52 import encode, saved, check_row


def worker(sid):
    directory, tc, pmap, sources = _state
    p = pmap[sid]
    receipt = directory/(sid+".json")
    start = monotonic()
    if not receipt.exists():
        with (directory/(sid+".begun")).open("x") as token:
            token.write(p["input_sha256"])
        result = once(tc, sources[sid], p)
        data = encode(p, *result)
        m.publish(data, directory/(sid+".zip"))
        with receipt.open("xb") as f:
            f.write(ci.canonical(dict(id=sid, input=p["input_sha256"], output=sha(data))))
    row = saved(directory, sid, p)
    print("saved", sid, "events", len(row[1]), "seconds", round(monotonic()-start, 2), flush=True)


def apply(root, tc, q, samples, label):
    global _state
    if not samples:
        return
    batch, jobs = q.acquire(samples)
    preflight(tc, batch)
    directory = root/"rows"
    print("window", label, "times", len(samples), "new candidates", len(jobs), flush=True)
    _state = directory, tc, q.poses, q.source
    try:
        if jobs:
            with ProcessPoolExecutor(max_workers=4, mp_context=mp.get_context("fork")) as pool:
                list(pool.map(worker, jobs))
    finally:
        _state = None
    for sample in samples:
        s = sample.id
        row = saved(directory, q.reps[s], q.poses[s])
        q.record(s, check_row(q.source[s], row))
    snapshot = root/(label+".json")
    raw = ci.canonical(q.bindings())
    if not snapshot.exists():
        with snapshot.open("xb") as f:
            f.write(raw)
    require(snapshot.read_bytes() == raw, "checkpoint-agreement")


def execute(root):
    require(not (root/"run.json").exists(), "already-complete")
    folder = root/"rows"
    folder.mkdir(mode=0o700, exist_ok=True)
    q = Inputs()
    with producer(q.cap.rim) as tc:
        apply(root, tc, q, q.grid.initial, "fixed")
        for level in range(DEPTH+1):
            additions = q.grid.refine(level, q.delta)
            apply(root, tc, q, additions, f"refine{level}")
    for a, b in (("k154", "h2"), ("k000", "k308")):
        require(q.reps[a] != q.reps[b], "repeat-not-executed")
        x, y = [saved(folder, s, q.poses[s]) for s in (a, b)]
        require(encode(q.poses[a], *x) == encode(q.poses[a], *y), "repeat-fields")
    doc = dict(q.bindings(), receipts={s: json.loads((folder/(s+".json")).read_bytes()) for s in q.jobs})
    require(len(q.poses) == len({p["time"] for p in q.poses.values()})
            and len(q.jobs) == len(list(folder.glob("*.begun"))) == len(q.unique)+2, "scope")
    with (root/"run.json").open("xb") as file:
        file.write(ci.canonical(doc))
    print("complete", len(q.poses), "records", len(q.unique), "distinct", len(q.jobs),
          "evaluations", sha(ci.canonical(doc)), flush=True)


if __name__ == "__main__":
    os.umask(0o077)
    execute(location())
