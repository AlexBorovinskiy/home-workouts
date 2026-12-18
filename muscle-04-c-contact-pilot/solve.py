"""Execute a single bounded C pilot. The only output is a private intermediate ZIP."""
import argparse
from dataclasses import replace
import os
from pathlib import Path

import numpy as np

from adapter import SOL, STAGES, check_masks, ci, method, require
from geometry import transition_only
from pilot_data import Result, encode, private_path, publish, surfaces, validate


def solve_pose(tc, stage, batch, pose):
    sid = pose["id"]
    source = batch.surfaces[sid]
    batch.check_input(sid, source)
    check_masks(tc, source, pose, stage)
    r = tc.run_key(source, pose, None, order_control=False)
    require(tuple(r["fin"]) == ci.BELLIES, "master-order")
    heads = {}
    stats = dict(last_iteration_index=int(r["iters"]), masked_before=r["raw"],
                 masked_final=r["final"], radial_k=r["k"], volume_change_rel_f64=r["V"])
    for name in ci.BELLIES:
        state, s = r["fin"][name], source[name]
        for field in (*ci.STATIC, "C"):
            require(ci.identical(state[field], getattr(s, field)), "solver-changed-" + field)
        v = state["V"]
        if name == SOL:
            require(ci.identical(v, s.V.astype("<f8")), "moved-master")
            continue
        corrected = np.zeros(len(s.V), dtype=bool)
        corrected[r["contact"][name]] = True
        out = replace(s, ids=state["ids"], V=v.astype("<f4"))
        heads[name] = Result(out, v, corrected)
        validate(s, heads[name], stage)
    return heads, stats


def solve(base):
    batch = ci.load_bytes(base)
    results, stats = {}, {}
    for stage in STAGES:
        if stage == "transition":
            # Never unlock anything unless the original policy demonstrably blocks
            # non-cap rings with residual strict crossings on the exact C geometry.
            bottom = surfaces(batch, results, "exact", "key154")
            require(sum(transition_only(bottom)) > 0, "no-indication-for-variant")
            print("Original transition locked. Running one contact-mask variant.", flush=True)
        results[stage], stats[stage] = {}, {}
        with method(stage) as tc:
            for pose in batch.manifest["poses"]:
                sid = pose["id"]
                heads, info = solve_pose(tc, stage, batch, pose)
                results[stage][sid] = heads
                stats[stage][sid] = info
                final = surfaces(batch, results, stage, sid)
                crossings = transition_only(final)
                print(stage, sid, "transition", crossings,
                      "last_iteration_index", info["last_iteration_index"],
                      "max_abs_volume_rel_f64", max(map(abs, info["volume_change_rel_f64"].values())),
                      flush=True)
    return encode(base, batch, results, stats)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("examples", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    private_path(args.output)
    publish(solve(args.examples.read_bytes()), args.output)
