"""A single constrained campaign. No legacy solver, no automatic retries for claimed inputs."""
from concurrent.futures import ProcessPoolExecutor
import json
import multiprocessing as mp
import os
from time import monotonic

from grid53 import (CONTRACT, HEADS, LEVELS, ci, require, location, m, sha)
from producer53 import producer, preflight, once
from rows53 import encode, saved, verify
from source53 import Study
from produce import seal, receipt

BASE_SHA = "de5291990c24cbb57c64659d8799fbac3475d1a669fe782331f56d9b37870819"


def worker(sid):
    q, tc = _state
    root = q.root/"rows"
    t0 = monotonic()
    p = q.poses[sid]
    if not (root/(sid+".json")).exists():
        with (root/(sid+".begun")).open("x") as out:
            out.write(p["input_sha256"])
        row = once(tc, q.source[sid], p)
        data = encode(p, *row)
        m.publish(data, root/(sid+".zip"))
        seal(root/(sid+".json"), dict(id=sid, input=p["input_sha256"], output=sha(data)))
    receipt(q, sid)
    row = verify(q.source[sid], saved(root, sid, p))
    print("confirmed", sid, len(row[1]), round(monotonic()-t0, 2), flush=True)


def save_group(q, label, group, workers=4, included=()):
    directory = q.root/"rows"
    directory.mkdir(mode=0o700, exist_ok=True)
    items = set(f.stem for f in directory.glob("*.begun"))
    require(items <= set(q.jobs) and all((directory/(s+".json")).is_file() for s in items), "open-claim")
    require(len(set(group)) == len(group) and set(group) <= set(q.jobs)
            and len(q.jobs) == len(q.unique) <= 485+30*LEVELS
            and all(q.reps[s] == s for s in group), "restricted-scope")
    print(label, "inputs", len(q.jobs), "targets", len(group), flush=True)
    if group:
        with ProcessPoolExecutor(max_workers=workers, mp_context=mp.get_context("fork")) as pool:
            list(pool.map(worker, group))
    records = {s: receipt(q, s) for s in (*included, *group)}
    token = seal(q.root/(label+".json"), dict(contract=CONTRACT, receipts=records,
                                              inputs=sha(ci.canonical(q.binding()))))
    print(label, "complete", token, flush=True)


def execute(q, tc, label, batch, group, first=False):
    global _state
    preflight(tc, batch)
    require(set(group) <= set(batch.surfaces), "preflight-domain")
    _state = q, tc
    try:
        if first:
            # An actual scheduled row with three applied GL passes verifies the observer before pooling.
            # It will never be submitted to the worker pool as well.
            s = "c076_0716800"
            require(s in group and not (q.root/"base.json").exists(), "closed")
            (q.root/"rows").mkdir(mode=0o700, exist_ok=True)
            worker(s)
            save_group(q, label, [i for i in group if i != s], included=(s,))
        else:
            save_group(q, label, group)
    finally:
        _state = None


def fixed(root, check=False):
    q = Study(root)
    batch = q.baseline()
    require(len(q.jobs) == 485 and len(q.poses) == 525 and sha(ci.canonical(q.binding())) == BASE_SHA,
            "base-identity")
    with producer(q.cap.rim) as tc:
        if check:
            preflight(tc, batch)
            print("preflight", len(q.jobs), "first", q.reps["c076_0716800"], flush=True)
        else:
            execute(q, tc, "base", batch, q.jobs, True)


if __name__ == "__main__":
    import argparse
    args = argparse.ArgumentParser()
    args.add_argument("--check-only", action="store_true")
    fixed(location(), args.parse_args().check_only)
