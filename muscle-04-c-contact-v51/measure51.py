"""Frozen cf56ccc output only. Entry points never execute a contact solver."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import multiprocessing as mp
from pathlib import Path

import numpy as np

from v51_io import (CONTRACT, HEADS, GL, GM, ci, read_geometry, replay,
                    require, pack, publish, sha)
from run51 import module, producer, sources
from assess import stages, surface
from diagnose5 import history, outward_probes
from geometry import mm
from measure import invariants, partition
from metrics5 import phase_checks, segment_counts
from neighbours5 import CAPTURE, against, capture, distance, locator, mesh_info

TARGETS = {GM: 4625, GL: 4636}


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
            rec["segment_counts"] = segment_counts(source, rec)
    result["phases"] = phase_checks(source, row)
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


def target_samples(mesh, k, tree):
    """Seven matched samples on the same real face of C and cf56ccc."""
    tri = mm(mesh)[mesh.F[TARGETS[k]]]
    p = np.vstack([tri, (tri+np.roll(tri, 1, 0))/2, tri.mean(0)])
    distances = distance(tree, p)
    return dict(face=TARGETS[k], min_mm=float(distances.min()), samples_mm=distances.tolist())


def screen(raw, batch, rows):
    neighbours = capture(raw, batch)
    results = {}
    for sid in ci.POSES:
        source, row = batch.surfaces[sid], rows[sid]
        logs = replay(source, row[1], row[2])
        states = {"C": source, **stages(row)}
        result = results[sid] = {}
        for name, other in neighbours[sid].items():
            info = mesh_info(other)
            tree = locator(other)
            rec = result[name] = dict(geometry=info, heads={})
            for k in HEADS:
                patch = (logs[k][source[k].F] > 0).any(1)
                rec["heads"][k] = {stage: against(state[k], other, tree, patch)
                                   for stage, state in states.items()}
                for stage, state in states.items():
                    rec["heads"][k][stage]["matched_face"] = target_samples(state[k], k, tree)
        print(sid, "same-pose TP/tibia/fibula", flush=True)
    require(results["key154"] == results["hold154"], "neighbour-report-hold")
    return dict(C_sha256=sha(raw), capture_sha256=CAPTURE, poses=results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("geometry", type=Path)
    parser.add_argument("receipt")
    parser.add_argument("output", type=Path)
    parser.add_argument("--neighbours", type=Path, help="exact C source for the TP/tibia/fibula screen")
    args = parser.parse_args()
    geometry = args.geometry.read_bytes()
    if args.neighbours:
        batch, rows = read_geometry(geometry, args.receipt)
        report = ci.canonical(screen(args.neighbours.read_bytes(), batch, rows))
        member = "neighbours.json"
    else:
        report, member = diagnostics(geometry, args.receipt), "audit.json"
    publish(pack({member: report}, dict(contract=CONTRACT, geometry_sha256=args.receipt)), args.output)
