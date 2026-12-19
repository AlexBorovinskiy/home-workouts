"""Read only the saved production rows, reproduce the sampling and attach exact matching C scenes."""
import json

from inputs52 import Inputs, ci, require, same_input, prior_state
from grid52 import DEPTH, REPEATS, Sample
from scene52 import capture, load
from rows52 import states, saved, check_row

VERSIONS = ("F64", "F32", "v51_64", "v51_32")


def attach(q, sid):
    src = q.source[sid]
    r = q.data[q.reps[sid]]
    q.record(sid, r[0])
    obj = q.states[sid] = states(src, r[0])
    if sid in q.grid.original:
        for mode in ("F64", "F32"):
            obj["v51_"+mode[1:]] = prior_state(q.old, sid, src, mode)


def sample(q, root, record, rep):
    sid = record.id
    p, src, extra = load(q, root/"scene", sid)
    require(record == Sample(**{k: p[k] for k in Sample.__annotations__}), "sample")
    if sid in q.grid.original:
        q.control(p, src, extra)
    q.poses[sid], q.source[sid], q.neighbours[sid] = p, src, extra
    base = q.unique.setdefault(p["input_sha256"], sid)
    if base != sid:
        same_input(p, src, q.poses[base], q.source[base])
    require(rep == (sid if sid in REPEATS else base), "reused-result")
    q.reps[sid] = rep
    if sid == rep:
        q.jobs.append(sid)
        r = q.data[sid] = saved(root/"rows", sid, p)
        check_row(src, r)
    attach(q, sid)


def open_study(root, partial=False):
    q = Inputs()
    q.data, q.states = {}, {}
    if partial:
        for s in q.grid.initial:
            sid = s.id
            if (root/"rows"/(sid+".json")).is_file() and (root/"scene"/(sid+".zip")).is_file():
                sample(q, root, s, sid)
        return q
    run = json.loads((root/"run.json").read_bytes())
    requested = q.grid.initial
    for n in range(DEPTH+2):
        if n:
            requested = q.grid.refine(n-1, q.delta)
        if not requested:
            continue
        capture(q, root/"scene", requested)
        for p in requested:
            if p.id in q.data:
                raise ValueError("unexpected-preload")
            sample(q, root, p, run["representatives"][p.id])
    expected = q.bindings()
    require(ci.canonical(expected) == ci.canonical({k: run[k] for k in expected}), "run-binding")
    for sid in q.jobs:
        receipt = json.loads((root/"rows"/(sid+".json")).read_bytes())
        require(receipt == run["receipts"][sid], "production-receipt")
    return q


def check_repeat(q):
    returns = [("k000", "k308")]+[("k154", "h"+str(i)) for i in range(6)]
    for a, b in returns:
        same_input(q.poses[a], q.source[a], q.poses[b], q.source[b])
        for version in q.states[a]:
            for k in ci.NAMES:
                x, y = (q.states[s][version][k] for s in (a, b))
                for field in (*ci.STATIC, *ci.DYNAMIC):
                    require(ci.identical(getattr(x, field), getattr(y, field)), "closure")
        for k, x in q.neighbours[a].items():
            require(ci.identical(x.V, q.neighbours[b][k].V), "other-freeze")
    return len(returns)
