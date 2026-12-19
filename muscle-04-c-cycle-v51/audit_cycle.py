"""Per-state diagnostics for a saved cycle. Uses the winding kernel only."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
import multiprocessing as mp
import os
from pathlib import Path
import time

import numpy as np

from cycle_io import Batch, HEADS, MATCH, ci, confirm_reference, m, require, restore_batch, sha
from assess import stages
from diagnose5 import pass_summary
from geometry import pair_diagnostics
from geometry_cycle import compare_reference, inspect
from measure import invariants, partition
from run51 import producer
from solve_cycle import restore_row


def measurements(batch, p, row, tc):
    sid = p["id"]
    source = batch.surfaces[sid]
    current, heads, events, stats = row
    locks = invariants(batch.manifest["topology"], p, source, current)
    locks["common_cap_parameters"] = partition(batch.manifest["topology"], current)
    logs = m.replay(source, heads, events)
    expanded = {k: logs[k] > 0 if k in logs else np.zeros(len(source[k].V), bool) for k in ci.BELLIES}
    changed = {k: int(heads[k].contact.sum()) for k in HEADS}
    record = dict(locks=locks, events=len(events), passes=pass_summary(stats), touched=changed,
                  raw_strict=pair_diagnostics(source), states={},
                  input_sha256=p["input_sha256"])
    for stage, state in stages(row).items():
        record["states"][stage] = inspect(source, state, expanded, tc)
    return record


def checkpoint(root, sid, content):
    dest = root/(sid+".json")
    tmp = root/(sid+".tmp-"+str(os.getpid()))
    with tmp.open("xb") as f:
        f.write(content)
    os.link(tmp, dest)
    tmp.unlink()


def read_measurement(root, p):
    obj = json.loads((root/(p["id"]+".json")).read_bytes())
    require(obj["input_sha256"] == p["input_sha256"], "measurement-identity")
    return obj


def evaluate(p):
    root, report, batch, tc = _inputs
    folder = root / "audit"
    sid = p["id"]
    start = time.monotonic()
    if (folder/(sid+".json")).is_file():
        result = read_measurement(folder, p)
    else:
        row = restore_row(root/"solve", batch, p)
        result = measurements(batch, p, row, tc)
        checkpoint(folder, sid, ci.canonical(result))
    if sid in MATCH:
        old = report["poses"][MATCH[sid]]
        require(result["locks"] == old["locks"] and result["passes"] == old["rings"]["passes"],
                "prior-locks")
        for prec, state in result["states"].items():
            compare_reference(state, old["states"][prec])
    state = result["states"]["F64"]
    print("measured", sid, "strict", state["strict_count"], "nonterminal", state["nonterminal"],
          "self", sum(v["count"] for v in state["self"].values()),
          "turn", sum(len(v["turned"]) for v in state["shape"].values()),
          "peak", state["max_depth_mm"], "%.2fs" % (time.monotonic()-start), flush=True)


def merged(root, old, groups):
    batch = Batch(dict(old.manifest, poses=[]), {})
    for name, receipt in groups:
        partial = restore_batch((root/(name+".zip")).read_bytes(), receipt, old)
        require(not (partial.surfaces.keys() & batch.surfaces.keys()), "overlap-groups")
        batch.manifest["poses"].extend(partial.manifest["poses"])
        batch.surfaces.update(partial.surfaces)
    return batch


def ready(root, old, complete):
    if complete:
        plan = json.loads((root/"plan.json").read_bytes())
        groups = [(g, plan["groups"][g]) for g in plan["order"]]
    else:
        groups = [("base", (root/"base.sha256").read_text().strip())]
    batch = merged(root, old, groups)
    eligible = []
    for p in batch.manifest["poses"]:
        receipt = root/"solve"/(p["id"]+".json")
        if not complete and not receipt.is_file():
            continue
        meta = json.loads(receipt.read_bytes())
        require(meta["sid"] == p["id"] and meta["input_sha256"] == p["input_sha256"], "origin")
        if meta["origin"] == "method" or p["id"] in MATCH:
            eligible.append(p)
    return batch, eligible


def audit(root, reference, workers, complete):
    global _inputs
    old, _, report = confirm_reference(reference)
    folder = root/"audit"
    folder.mkdir(exist_ok=True, mode=0o700)
    batch, selected = ready(root, old, complete)
    print("start", len(batch.surfaces), "representatives", len(selected), flush=True)
    with producer(batch) as tc:
        _inputs = root, report, batch, tc
        try:
            with ProcessPoolExecutor(max_workers=workers, mp_context=mp.get_context("fork")) as pool:
                list(pool.map(evaluate, selected))
        finally:
            _inputs = None
    receipts = {p["id"]: sha((folder/(p["id"]+".json")).read_bytes()) for p in selected}
    if complete:
        checkpoint(root, "audited", ci.canonical(receipts))
    print("verified", len(selected), sha(ci.canonical(receipts)), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("reference", type=Path)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--available-base", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    m.private_path(args.root/"audit-private.zip")
    audit(args.root, args.reference, args.workers, not args.available_base)
