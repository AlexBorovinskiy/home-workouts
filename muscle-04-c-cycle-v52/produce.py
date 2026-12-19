"""Single-use rows, driven by the exact v5.2 worker and adapter of the windows branch."""
from concurrent.futures import ProcessPoolExecutor
import json
import multiprocessing as mp
import os

from base52 import Study, ci, require, sha, location, HEADS
import run52
from producer52 import preflight, producer
from rows52 import saved, check_row

PLAN = "46efcf21cd9b1afa4a6c2b87e915a511ee5dd7c1"


def seal(file, doc):
    raw = ci.canonical(doc)
    if not file.exists():
        with file.open("xb") as out:
            out.write(raw)
    require(file.read_bytes() == raw, "changed-checkpoint")
    return sha(raw)


def receipt(q, sid):
    directory = q.root/"rows"
    p = q.poses[sid]
    require((directory/(sid+".begun")).read_text() == p["input_sha256"], "claim")
    item = json.loads((directory/(sid+".json")).read_bytes())
    require(item["id"] == sid and item["input"] == p["input_sha256"] and
            item["output"] == sha((directory/(sid+".zip")).read_bytes()), "row-receipt")
    return item


def execute(q, tc, batch, targets, name):
    directory = q.root/"rows"
    directory.mkdir(mode=0o700, exist_ok=True)
    preflight(tc, batch)
    require(len(set(targets)) == len(targets) and
            all(s in q.jobs and q.poses[s]["input_sha256"] not in q.window_hashes
                and s not in q.w.poses and s in batch.surfaces and q.reps[s] == s
                for s in targets), "blocked-reuse")
    items = set(f.stem for f in directory.glob("*.begun"))
    require(items <= set(q.jobs) and all((directory/(s+".json")).is_file()
            for s in items), "interrupted-row")
    binding = seal(q.root/(name+".schedule"), dict(plan=PLAN, targets=targets, **q.signature()))
    print(name, "grid", len(q.poses), "new", len(targets), "binding", binding, flush=True)
    run52._state = directory, tc, q.poses, q.source
    try:
        if targets:
            with ProcessPoolExecutor(max_workers=4, mp_context=mp.get_context("fork")) as pool:
                list(pool.map(run52.worker, targets))
    finally:
        run52._state = None
    origins = {}
    for s in targets:
        origins[s] = receipt(q, s)
        check_row(q.source[s], saved(directory, s, q.poses[s]))
    token = seal(q.root/(name+".json"), dict(plan=PLAN, schedule=binding, receipts=origins))
    print(name, "confirmed", len(origins), token, flush=True)


def first(root):
    require(not (root/"baseline.json").exists(), "already-solved")
    q = Study(root)
    require(q.w.verify() == 247, "prior-delivery")
    batch = q.batch(q.initial)
    require(len(q.jobs) == 483 and len(q.unique) == 714, "initial-work")
    require(len(set(q.jobs) & set(q.w.ids)) == 0, "window-exclusion")
    for s in q.w.ids:
        for k in HEADS:
            for mode in ("F64", "F32"):
                x, y = (q.w.surface(i, k, mode) for i in (s, q.reps[s]))
                require(all(ci.identical(x[f], y[f]) for f in ("V", "touched")), "prior-alias")
    with producer(q.cap.rim) as tc:
        execute(q, tc, batch, list(q.jobs), "baseline")


if __name__ == "__main__":
    os.umask(0o077)
    first(location())
