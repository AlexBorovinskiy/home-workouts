"""Independent of the production call path. Cache geometry observations by verified row and scene."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
import multiprocessing as mp
import os
from time import monotonic

import numpy as np

from inputs52 import HEADS, HOME, location, require, sha
from producer52 import producer
from study52 import open_study, check_repeat
from geometry52 import measure, neighbour_topology
from stars_cycle import topology


def canonical(x):
    def convert(val):
        if isinstance(val, np.generic):
            return val.item()
        raise TypeError(type(val).__name__)
    return json.dumps(x, default=convert, ensure_ascii=True, sort_keys=True,
                      separators=(",", ":"), allow_nan=False).encode()


def binding(q, root, sid):
    return dict(input=q.poses[sid]["input_sha256"], scene=sha((root/"scene"/(sid+".zip")).read_bytes()),
                row=sha((root/"rows"/(q.reps[sid]+".zip")).read_bytes()),
                observer=sha((HOME/"geometry52.py").read_bytes()), reference=sid in q.grid.original)


def read(q, root, sid):
    raw = json.loads((root/"audit"/(sid+".json")).read_bytes())
    require(raw["binding"] == binding(q, root, sid) and raw["digest"] == sha(canonical(raw["evidence"])),
            "geometry-receipt")
    return raw["evidence"]


def worker(sid):
    root, q, tc, layout = _context
    then = monotonic()
    dest = root/"audit"/(sid+".json")
    if not dest.exists():
        evidence = measure(q, sid, tc, layout)
        record = dict(binding=binding(q, root, sid), digest=sha(canonical(evidence)), evidence=evidence)
        with dest.open("xb") as out:
            out.write(canonical(record))
        print(sid, "geometry", round(monotonic()-then, 2), "seconds", flush=True)
    read(q, root, sid)


def audit(root, n, partial):
    global _context
    q = open_study(root, partial=partial)
    if not partial:
        print("hold-return", check_repeat(q))
    layout = neighbour_topology(q)
    for k in HEADS:
        obj = q.source["k000"][k]
        topology(obj.F, len(obj.V))
    (root/"audit").mkdir(mode=0o700, exist_ok=True)
    print("geometry", len(q.poses), "records", len(layout), "neighbours", flush=True)
    with producer(q.cap.rim) as tc:
        _context = root, q, tc, layout
        try:
            with ProcessPoolExecutor(max_workers=n, mp_context=mp.get_context("fork")) as pool:
                list(pool.map(worker, q.poses))
        finally:
            _context = None
    print("checked", len(q.poses), "geometry records", flush=True)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--partial", action="store_true", help="check completed first-stage records only")
    args = parser.parse_args()
    audit(location(), args.workers, args.partial)
