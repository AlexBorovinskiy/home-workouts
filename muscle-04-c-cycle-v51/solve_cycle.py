"""One pass, immutable row receipts. Restart only if no started row lacks a receipt."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
import json
import multiprocessing as mp
import os
from pathlib import Path
import sys
from time import monotonic

import numpy as np

from cycle_io import (Batch, HEADS, MATCH, SOL, Sample, check_source, ci, confirm_reference,
                      displacement, freeze_inputs, m, read_row, recode, require, restore_batch,
                      same_input, sha)
from capture_cycle import Capture
from run51 import Observer, preflight, producer
from timeline import BISECTIONS, base, extras, refine, transitions


def once(tc, source, pose):
    """Same producer, C adapter and observer as the five-pose reference."""
    observer = Observer(tc, source)
    original = sys.gettrace()
    try:
        sys.settrace(observer)
        r = tc.run_key(source, pose, None, order_control=False)
    finally:
        sys.settrace(original)
    require(tuple(r["fin"]) == ci.BELLIES, "master-order")
    require(tuple(observer.calls) == HEADS and observer.pending is None, "smooth-calls")
    heads = {}
    stats = dict(last_iteration_index=int(r["iters"]), masked_before=r["raw"],
                 masked_final=r["final"], radial_k=r["k"],
                 volume_change_rel_f64=r["V"], passes=observer.passes, calls=observer.calls)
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
        heads[name] = m.Result(out, v, corrected)
    return m.encode_row(pose, heads, stats, observer.events)


def commit(directory, pose, raw, origin):
    sid = pose["id"]
    data = directory/(sid+".zip")
    m.publish(raw, data)
    meta = dict(sid=sid, origin=origin, sha256=sha(raw), input_sha256=pose["input_sha256"])
    with (directory/(sid+".json")).open("xb") as f:
        f.write(ci.canonical(meta))


def pending(directory, pose):
    return not (directory/(pose["id"]+".json")).exists()


def worker(pose):
    directory, part, tc = _inputs
    sid = pose["id"]
    started = monotonic()
    if pending(directory, pose):
        with (directory/(sid+".begun")).open("x") as claim:
            claim.write(pose["input_sha256"])
        raw = once(tc, part.surfaces[sid], pose)
        commit(directory, pose, raw, "method")
    result = restore_row(directory, part, pose)
    print("confirmed", sid, len(result[2]), f"{monotonic()-started:.3f}s", flush=True)
    return sid


def restore_row(directory, batch, pose):
    sid = pose["id"]
    meta = json.loads((directory/(sid+".json")).read_bytes())
    require(meta["sid"] == sid and pose["input_sha256"] == meta["input_sha256"], "receipt-source")
    return read_row(batch, pose, (directory/(sid+".zip")).read_bytes(), meta["sha256"])


def rebind(sid, pose, reference):
    _, heads, events, stats = reference
    fresh = {k: replace(head, surface=replace(head.surface, sample_id=sid)) for k, head in heads.items()}
    return m.encode_row(pose, fresh, stats, events)


def capture_group(directory, label, samples, cap):
    file = directory/(label+".zip")
    receipt = file.with_suffix(".sha256")
    if not file.exists():
        batch, _ = cap.run(samples)
        digest = freeze_inputs(batch, file)
        with receipt.open("x") as f:
            f.write(digest+"\n")
    batch = restore_batch(file.read_bytes(), receipt.read_text().strip(), cap.old)
    require([Sample(**{k: p[k] for k in Sample.__annotations__}) for p in batch.manifest["poses"]]
            == samples, "schedule")
    return batch


class Cycle:
    def __init__(self, root, cap, prior, workers):
        self.root = root
        self.folder = root / "solve"
        self.folder.mkdir(exist_ok=True, mode=0o700)
        self.cap = cap
        self.clock = cap.clock
        self.reference = prior
        self.samples, self.groups, self.refinements = [], [], []
        self.poses, self.source, self.principal = {}, {}, {}
        self.offsets, self.active = {}, {}
        self.workers = workers

    def group(self, name, samples):
        global _inputs
        if not samples:
            return
        self.samples.extend(samples)
        self.groups.append(name)
        batch = capture_group(self.root, name, samples, self.cap)
        for p in batch.manifest["poses"]:
            sid = p["id"]
            require(sid not in self.poses, "unique-id")
            self.poses[sid], self.source[sid] = p, batch.surfaces[sid]
        aliases, jobs = [], []
        for p in sorted(batch.manifest["poses"], key=lambda q: q["id"] not in MATCH):
            sid = p["id"]
            first = self.principal.setdefault(p["input_sha256"], sid)
            if first != sid:
                same_input(p, self.source[sid], self.poses[first], self.source[first])
            if sid in MATCH:
                old = self.reference[MATCH[sid]]
                if pending(self.folder, p):
                    commit(self.folder, p, rebind(sid, p, old), MATCH[sid])
            elif first == sid:
                jobs.append(p)
            else:
                aliases.append((p, first))
        print("batch", name, "samples", len(samples), "unique new", len(jobs), "alias", len(aliases),
              flush=True)
        with producer(batch) as tc:
            preflight(tc, batch)
            _inputs = self.folder, batch, tc
            try:
                with ProcessPoolExecutor(max_workers=self.workers, mp_context=mp.get_context("fork")) as pool:
                    list(pool.map(worker, jobs))
            finally:
                _inputs = None
        for p, first in aliases:
            if pending(self.folder, p):
                old = restore_row(self.folder, Batch(batch.manifest, self.source), self.poses[first])
                commit(self.folder, p, rebind(p["id"], p, old), first)
        for p in batch.manifest["poses"]:
            sid = p["id"]
            check_source(batch, p)
            row = restore_row(self.folder, batch, p)
            self.offsets[sid] = {k: displacement(self.source[sid], row, k) for k in HEADS}
            self.active[sid] = tuple(bool(row[1][k].contact.any()) for k in HEADS)
            if sid in MATCH:
                m.validate_hold({"key154": row, "hold154": self.reference[MATCH[sid]]})

    def delta(self, a, b, head):
        return float(np.linalg.norm(self.offsets[a][head]-self.offsets[b][head], axis=1).max())

    def execute(self):
        self.group("base", base(self.clock))
        edges = transitions(self.samples, self.active.__getitem__)
        print("switch intervals", edges, flush=True)
        self.group("switch", extras(self.clock, self.samples, edges))
        for i in range(BISECTIONS):
            additions, origins = refine(self.clock, self.samples, self.delta, HEADS, i)
            self.refinements.append(origins)
            print("refine", i, origins, flush=True)
            self.group("refine"+str(i), additions)
        require(len(self.samples) == len({s.time for s in self.samples}), "distinct-sample-times")
        trace = dict(groups={g: (self.root/(g+".sha256")).read_text().strip() for g in self.groups},
                     order=self.groups, switches=edges, refinements=self.refinements,
                     receipts={s: json.loads((self.folder/(s+".json")).read_bytes()) for s in self.poses})
        with (self.root / "plan.json").open("xb") as f:
            f.write(ci.canonical(trace))
        print("complete", len(self.samples), "inputs", len(self.principal),
              "new calls", sum(d["origin"] == "method" for d in trace["receipts"].values()),
              "receipt", sha(ci.canonical(trace)), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scene", type=Path)
    parser.add_argument("reference", type=Path)
    parser.add_argument("private_directory", type=Path)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    os.umask(0o077)
    m.private_path(args.private_directory/"destination.zip")
    ref, prior, _ = confirm_reference(args.reference)
    capture = Capture(args.scene, ref)
    Cycle(args.private_directory, capture, prior, args.workers).execute()
