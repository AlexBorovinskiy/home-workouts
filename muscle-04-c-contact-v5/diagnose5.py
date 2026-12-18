"""Author screens on a frozen output. Neither run_key nor a contact response is called."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import multiprocessing as mp
from pathlib import Path

import numpy as np

from v5_io import (GL, GM, HEADS, SOL, ci, coords, read_geometry, replay, require,
                   pack, publish)
from assess import stages, surface
from geometry import distance_to_surface, mm
from inclusive import POSITIVE
from measure import invariants, partition
from rings import frame, ring_state
from run_v5 import module, producer, sources
from samples import probes


def pass_summary(stats):
    passes = stats["passes"]
    expected = []
    for k in HEADS:
        for it in range(1, max(p["iteration"] for p in passes if p["mesh"] == k)+1):
            expected += [(k, it, master) for master in ((SOL,) if k == GM else (SOL, GM))]
    require([(p["mesh"], p["iteration"], p["master"]) for p in passes] == expected, "pass-order")
    require(max(p["iteration"] for p in passes) == stats["last_iteration_index"]+1, "iterations")
    require(all(p["mixed"] == 64 and p["sampled_faces"] == 5056 for p in passes), "mixed-coverage")
    scalar = ("vertex_tests", "facet_tests", "mixed_inside", "reverse", "vertex_floor", "facet_floor")
    arrays = ("vertex_no_exit", "facet_no_exit", "reverse_clamps")
    return dict(passes=len(passes), **{k: sum(p[k] for p in passes) for k in scalar},
                **{k: sum(len(p[k]) for p in passes) for k in arrays})


def history(source, row, states):
    refs = {k: frame(source[k]) for k in HEADS}
    report = dict(passes=pass_summary(row[3]), stages={}, writes=[])
    previous = {k: np.zeros(len(source[k].V)) for k in HEADS}
    for step, need, logs in row[2]:
        k = step["mesh"]
        rec = dict(mesh=k, iteration=step["iteration"], requested=int((need < 0).sum()))
        for name, lu in zip(("spread", "area", "global"), logs, strict=True):
            changed = lu != previous[k]
            rec[name] = dict(changed=int(changed.sum()), junction=int((changed & source[k].junction).sum()),
                             state=ring_state(coords(source[k], lu), refs[k]))
            previous[k] = lu
        report["writes"].append(rec)
    for label, value in {"C": source, **states}.items():
        report["stages"][label] = {k: ring_state(value[k].V, refs[k]) for k in HEADS}
    return report


def outward_probes(state, logs, tc, report):
    """All vertices, edges and face centres incident to a net expanded radial slot."""
    out = {}
    for k in HEADS:
        s = state[k]
        bulge = logs[k] > 0
        ids = np.flatnonzero(bulge)
        groups = dict(vertices=(mm(s)[ids], ids[:, None]))
        for label, (p, slots) in probes(s).items():
            included = bulge[slots].any(1)
            groups[label] = p[included], slots[included]
        for target in ci.BELLIES:
            if k == target:
                continue
            direction = out[f"{k}_in_{target}"] = {}
            master = state[target]
            v, f = mm(master), master.F
            for label, (p, slots) in groups.items():
                values = tc.winding(p, v, f) if len(p) else np.empty(0)
                require(np.isfinite(values).all(), "outward-winding")
                test = values > .5
                depth = distance_to_surface(p[test], v[f])
                require(np.isfinite(depth).all(), "outward-depth")
                direction[label] = dict(tested=len(p), above_surface_band=int((depth > tc.ON_SURFACE*1000).sum()),
                                        max_mm=float(depth.max(initial=0)),
                                        peak=slots[test][depth.argmax()].tolist() if len(depth) else [])
    pairs = {}
    for a, b in ((SOL, GM), (SOL, GL), (GM, GL)):
        key = a+"_"+b
        patches = [(logs[k][state[k].F] > 0).any(1) if k in logs else np.zeros(len(state[k].F), bool)
                   for k in (a, b)]
        pairs[key] = [row for row in report["inter"][key]["pairs"]
                      if row[2] in POSITIVE and (patches[0][row[0]] or patches[1][row[1]])]
    return dict(directions=out, incident_pairs=pairs)


def inspect(batch, rows, sid):
    pose = next(p for p in batch.manifest["poses"] if p["id"] == sid)
    source, row = batch.surfaces[sid], rows[sid]
    current, heads, events, stats = row
    logs, states = replay(source, heads, events), stages(row)
    result = dict(locks=invariants(batch.manifest["topology"], pose, source, current),
                  rings=history(source, row, states), method=stats, states={})
    result["locks"]["common_cap_parameters"] = partition(batch.manifest["topology"], current)
    cross = module(sources(), "crossings")
    with producer(batch) as tc:
        for stage, value in states.items():
            rec = result["states"][stage] = surface(source, value, tc, cross)
            rec["outward"] = outward_probes(value, logs, tc, rec)
    print(sid, result["states"]["F32"]["metrics"], flush=True)
    return result


def work(sid):
    return inspect(*_inputs, sid)


def diagnostics(geometry, receipt):
    global _inputs
    _inputs = read_geometry(geometry, receipt)
    try:
        with ProcessPoolExecutor(max_workers=3, mp_context=mp.get_context("fork")) as pool:
            records = dict(zip(ci.POSES, pool.map(work, ci.POSES), strict=True))
    finally:
        _inputs = None
    require(records["key154"] == records["hold154"], "hold-report")
    return ci.canonical(dict(geometry_sha256=receipt, poses=records))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("geometry", type=Path)
    parser.add_argument("receipt")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    report = diagnostics(args.geometry.read_bytes(), args.receipt)
    publish(pack({"audit.json": report}, dict(geometry_sha256=args.receipt)), args.output)
