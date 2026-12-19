"""Read-only geometry examination, bound to verified results. A partial check never schedules a solve."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import multiprocessing as mp
import os

from base52 import Study, HEADS, ci, location, require, sha, world
from study import attach, restored
from produce import receipt
from audit52 import worker as observe, read
import audit52
from producer52 import producer
from geometry52 import neighbour_topology
from stars_cycle import topology


def ready(root, partial=False):
    if not partial:
        q = restored(root)
        return q, q.jobs
    q = Study(root)
    q.batch(q.initial)
    return q, [s for s in q.jobs if (root/"rows"/(s+".json")).is_file()]


def measure_one(sid):
    root, q, tc, layout = audit52._context
    receipt(q, sid)
    if (root/"audit"/(sid+".json")).exists():
        read(q, root, sid)
        return
    attach(q, sid)
    try:
        observe(sid)
    finally:
        del q.states[sid], q.data[sid], q.local[sid]


def audit(root, workers=4, partial=False):
    q, rows = ready(root, partial)
    layout = neighbour_topology(q)
    for k in HEADS:
        obj = q.source["k000"][k]
        topology(obj.F, len(obj.V))
    (root/"audit").mkdir(mode=0o700, exist_ok=True)
    print("representatives", len(rows), "neighbours", len(layout), flush=True)
    with producer(q.cap.rim) as tc:
        audit52._context = root, q, tc, layout
        try:
            with ProcessPoolExecutor(max_workers=workers, mp_context=mp.get_context("fork")) as pool:
                list(pool.map(measure_one, rows))
        finally:
            audit52._context = None
    print("verified", len(rows), "new geometry records", flush=True)


def get_evidence(q):
    """Aliases require byte-equal outputs and all 27 reference meshes. Each earlier window has its own audit."""
    result = {}
    for s in q.ordered():
        r = q.reps[s]
        if s in q.w.poses:
            row = q.w.report["audit"][s]
        elif r == s:
            row = read(q, q.root, s)
        else:
            row = q.w.report["audit"][r] if r in q.w.poses else read(q, q.root, r)
            require(set(q.states[s]) == set(q.states[r]), "unmatched-control")
            for v, state in q.states[s].items():
                for k in HEADS:
                    require(ci.identical(state[k].V, q.states[r][v][k].V), "alias-output")
            for k, obj in world(q, s).items():
                require(sha(obj.V.tobytes()) == row["other"][k]["V_sha256"], "alias-neighbour")
        require(row["input_sha256"] == q.poses[s]["input_sha256"], "audit-input")
        result[s] = row
    return result


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("--partial", action="store_true")
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    audit(location(), args.workers, args.partial)
