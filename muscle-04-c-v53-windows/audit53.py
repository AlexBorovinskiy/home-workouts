"""Inclusive geometry and shape checks of existing v5.3 rows. No deformation calculation."""
from concurrent.futures import ProcessPoolExecutor
import argparse
import json
import multiprocessing as mp
import os
from time import monotonic

from grid53 import HEADS, HERE, ci, location, sha, world, require
from saved53 import Study, attach, read
from producer53 import producer
from produce import receipt
from geometry52 import measure, neighbour_topology
from stars_cycle import topology
from audit52 import canonical


def link(q, s):
    return dict(input=q.poses[s]["input_sha256"], result=receipt(q, s)["output"],
                scene=sha((q.root/"scene"/(s+".zip")).read_bytes()),
                geometry=sha((HERE.parent/"muscle-04-c-v52-windows"/"geometry52.py").read_bytes()))


def load(q, s):
    record = json.loads((q.root/"audit"/(s+".json")).read_bytes())
    row = record["evidence"]
    require(record["binding"] == link(q, s) and record["digest"] == sha(canonical(row))
            and row["input_sha256"] == record["binding"]["input"], "geometry-receipt")
    return row


def worker(s):
    q, tc, layout = _context
    path = q.root/"audit"/(s+".json")
    if not path.exists():
        start = monotonic()
        attach(q, s)
        result = measure(q, s, tc, layout)
        doc = dict(binding=link(q, s), digest=sha(canonical(result)), evidence=result)
        with path.open("xb") as stream:
            stream.write(canonical(doc))
        del q.data[s], q.states[s], q.local[s]
        print("checked", s, round(monotonic()-start, 2), flush=True)
    load(q, s)


def observe(root, workers, partial):
    global _context
    if partial:
        q = Study(root)
        q.baseline()
        ids = [s for s in q.jobs if (root/"rows"/(s+".json")).exists()]
    else:
        q = read(root, final=True, attach_all=False)
        ids = q.jobs
    (root/"audit").mkdir(mode=0o700, exist_ok=True)
    layout = neighbour_topology(q)
    for k in HEADS:
        obj = q.source["k000"][k]
        topology(obj.F, len(obj.V))
    print("representatives", len(ids), "neighbours", len(layout), flush=True)
    with producer(q.cap.rim) as tc:
        _context = q, tc, layout
        try:
            with ProcessPoolExecutor(max_workers=workers, mp_context=mp.get_context("fork")) as pool:
                list(pool.map(worker, ids))
        finally:
            _context = None
    print("observed", len(ids), flush=True)


def findings(q):
    cache = {s: load(q, s) for s in q.jobs}
    evidence, old = {}, {}
    for s in q.ordered():
        r = q.reps[s]
        row = evidence[s] = cache[r]
        require(row["input_sha256"] == q.poses[s]["input_sha256"], "input")
        if r != s:
            for k, o in world(q, s).items():
                require(sha(o.V.tobytes()) == row["other"][k]["V_sha256"], "alias-neighbour")
            for k in ci.NAMES:
                for label in q.states[s]:
                    require(ci.identical(q.states[s][label][k].V, q.states[r][label][k].V), "alias-head")
        if s in q.old.poses:
            ref = q.old.run["representatives"][s]
            old[s] = json.loads(q.old.files[f"geometry/{ref}.json"])
            require(old[s]["input_sha256"] == row["input_sha256"], "prior-geometry")
    return evidence, old


if __name__ == "__main__":
    os.umask(0o077)
    p = argparse.ArgumentParser()
    p.add_argument("--partial", action="store_true")
    p.add_argument("--workers", type=int, default=4)
    args = p.parse_args()
    observe(location(), args.workers, args.partial)
