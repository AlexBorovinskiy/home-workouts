"""Synthetic-only foreground comparison. No path to private inputs, reports or checkpoints."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import resource
import signal
import struct
import subprocess
import sys
from time import perf_counter
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
FIXTURES = {
    "test_translation.py": "53a30b7c65271df462de611ecac14729080afac2ef288346859e02d466eeeb5f",
    "../distal/controls.py": "c1e9fea664e8e4986c92dc40aa3988149eaffafae75bcc78313f9d80da63a2e9",
    "../../phone/three-offline.js": "1e71e71b8384bdd161d29b0ccb2663b81535612d55df393ed01a344a8aa9218b",
}


def need(condition, reason):
    if not condition:
        raise ValueError(reason)


def encoded(value):
    return json.dumps(value, sort_keys=True, allow_nan=False, separators=(",", ":")).encode()


class Evidence:
    def __init__(self, stream, recording):
        self.stream, self.recording = stream, recording
        self.digest = hashlib.sha256()
        self.rows = 0

    def write(self, label, data):
        for part in (struct.pack(">Q", len(data)), data):
            if self.recording:
                self.stream.write(part)
            else:
                need(self.stream.read(len(part)) == part, "observation mismatch at "+label)
            self.digest.update(part)

    def observe(self, name, trial, reused):
        value = trial.value
        buffers, metadata = trial.inputs
        self.write(name, encoded([name, reused, metadata, value.details,
                                 sorted((int(i), int(j)) for i, j in value.patch or ())]))
        for buffer in buffers:
            self.write(name, encoded(None if buffer is None else buffer[:2]))
            if buffer is not None:
                self.write(name, buffer[2])
        for x in (value.base, value.candidate, value.weights, value.axis):
            if x is not None:
                self.write(name, encoded([x.dtype.str, x.shape]))
                self.write(name, x.tobytes())
            else:
                self.write(name, b"missing")
        self.write(name, trial.output if trial.output is not None else b"no output")
        self.rows += 1

    def finish(self):
        if not self.recording:
            need(not self.stream.read(1), "incomplete evidence")
        return dict(records=self.rows, streamSha256=self.digest.hexdigest())


def fixture():
    import numpy as np
    import parallel_cycle as p

    v, solver = p.original.implementation()
    for name, digest in FIXTURES.items():
        need(hashlib.sha256((HERE/name).read_bytes()).hexdigest() == digest, "wrong fixture "+name)
    from controls import fixture as cylinder, hull
    from contacts import Bone
    from seek2 import FEMUR, PATELLA, TIBIA, FIBULA

    recipe, frames, rows, three, ball, ids = cylinder()
    labels = [rows[i]["t"] for i in (0, 285, 500, 540, 569, 570)]

    def api(cap):
        return SimpleNamespace(FEMUR=FEMUR, PATELLA=PATELLA, MOVABLE=v.MOVABLE, BAND=v.BAND,
                               FACE_IDS=cap, emit=v.emit, plan=v.plan, propose=v.propose,
                               selected_rows=lambda f: v.selected_rows(f, labels), reconcile=v.reconcile)

    def box(x):
        return Bone(hull(np.array([[x+a*.003, b*.005, c*.004] for a in (-1, 1)
                                   for b in (-1, 1) for c in (-1, 1)])), strict=True)
    bones = {PATELLA: ball, FEMUR: box(-.3), TIBIA: box(-.45), FIBULA: box(-.65)}
    return SimpleNamespace(args=(api(ids), solver, recipe, frames, three, bones),
                           frames=frames, api=api, solver=solver, rows=rows, labels=labels)


VARIANTS = (("clear", "clear"), ("active", "active"), ("active", "clear"),
            ("clear", "active"), ("peer", "peer"), ("missing", "travel"))


def tube(f):
    """Small mixed strip. Its twelve artificial IDs are separate from the full run."""
    import numpy as np
    import parallel_cycle as p
    from test_translation import Translation
    Translation.setUpClass()
    case = Translation()
    case.setUp()
    # Construct the clear control afresh, independently of any saved comparison.
    cleared = case.run_case().pending
    need(cleared is not None, "missing clear control")
    api = f.api({"VI": case.cap})

    def packet(i, variant):
        vl, vm, vi = (case.layers[k] for k in ("VL", "VM", "VI"))
        if variant == "clear":
            vi = cleared
        if variant == "travel":
            vi = (vi-[.004, 0., 0.]).astype(np.float32)
        if variant == "peer":
            vm = (vi+[.004, 0., 0.]).astype(np.float32)
        absent = variant == "missing"
        stats = [dict(reason="control only"), dict(reason="absent" if absent else None), dict(reason=None)]
        return (f.rows[i], case.poses, SimpleNamespace(faces=case.faces), [vl, vm, vi],
                [None, None if absent else vm, vi], stats)

    batch = [[packet(i, variant) for i, variant in zip(group, variants, strict=True)]
             for group, variants in zip(p.GROUPS[:len(VARIANTS)], VARIANTS, strict=True)]
    return (api, f.solver, {"frame": case.local.T.ravel()}, f.frames, "", case.bones), batch


def run_case(count, short, evidence):
    import parallel_cycle as p
    source = p.identity()
    limits = p.configure(count or 1)
    f = fixture()
    base = p.Parallel if count else p.original.Cycle

    class Observed(base):
        def evaluate(self, item, prior):
            trial, reused = super().evaluate(item, prior)
            evidence.write(self.current, encoded(item[0]))
            evidence.observe(self.current, trial, reused)
            return trial, reused

    def observe(c, name):
        evidence.write(name, encoded(c.face_ids))
        for slot, bone in sorted(c.bones.items()):
            for a in (bone.index.tri, bone.points, bone.faces):
                evidence.write(name, encoded([slot, bone.closed, a.dtype.str, a.shape]))
                evidence.write(name, a.tobytes())

    def ledger(c, name):
        # Include every measured edge, not just extrema printed by finish().
        for i in sorted(c.log.edges):
            evidence.write(name, encoded([i, c.log.edge(i), c.log.edges[i]]))
        evidence.write(name, encoded([c.log.calls, sorted(c.log.reused), c.log.mirrors]))

    result = {}
    if not short:
        start = perf_counter()
        cycle = Observed(*f.args)
        observe(cycle, "cylinder")
        if count:
            cycle.run(count, p.original.progress)
        else:
            cycle.run(p.original.progress)
        code, report = p.original.finish(cycle)
        elapsed = perf_counter()-start
        need(code == 3 and report["disposition"] == "HIDDEN" and report["completeCalendar"]
             and report["controls"]["unmatchedSeconds"] == f.labels[2:]
             and report["coverage"]["states"]["NO_EDIT"] == 1143
             and report["transitions"]["measured"] == 1142 and not report["visible"]
             and not report["continuousGuarantee"], "unexpected cylinder result")
        ledger(cycle, "cylinder")
        evidence.write("original aggregate", encoded(report))
        result.update(calendar=dict(seconds=elapsed, ids=1143, steps=1142, calls=report["solverCalls"],
                                    reused=report["byteReuses"], exitCode=code,
                                    disposition=report["disposition"]))
    start = perf_counter()
    args, batch = tube(f)
    c = Observed(*args)
    observe(c, "tube")
    if count:
        with p.pool_for(c, count) as pool:
            c.fold(pool, 0, batch)
    else:
        for i, pair in enumerate(batch):
            c.group(p.GROUPS[i], iter(pair))
    elapsed = perf_counter()-start
    ledger(c, "tube")
    states = {}
    for group, variants in zip(p.GROUPS[:len(batch)], VARIANTS, strict=True):
        for i, name in zip(group, variants, strict=True):
            d = c.log.records[i]
            states[name] = d["disposition"]
            if name in ("active", "clear"):
                need(states[name] == (p.ON if name == "active" else p.OFF)
                     and (d["before"]["pairs"] > 0) == (name == "active")
                     and d["bones"]["femur"]["pairs"] == 0
                     and d["bones"]["patella"]["tipPairs"] == 24
                     and d["contour"]["nonSharedSelfPairs"] == 0
                     and all(r["sweptPairs"] == r["newPairs"] == 0
                             for r in d["peers"].values()), "lost contact checks")
            else:
                word = {"travel": "travel", "peer": "taper", "missing": "missing"}[name]
                need(states[name] == "HIDDEN" and word in d["reason"], "wrong rejection")
    need(len(c.log.records) == 12 and len(c.log.edges) == 10 and c.log.calls == 9
         and c.log.edges[0]["toEditMm"] > 0 and c.log.edges[2]["toEditMm"] == 0
         and c.log.edges[3] is None and c.log.edges[4] is None, "incomplete mixed strip")
    need(source == p.identity(), "changed code")
    result.update(tube=dict(seconds=elapsed, states=states, ids=12, edges=10, calls=c.log.calls),
                  **evidence.finish(), limits=limits, versions=p.original.versions(), sha256=source)
    return result


def single(count, short, fd, recording):
    def stop(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, stop)
    with os.fdopen(fd, "wb" if recording else "rb") as stream:
        row = run_case(count, short, Evidence(stream, recording))
    own = resource.getrusage(resource.RUSAGE_SELF)
    children = resource.getrusage(resource.RUSAGE_CHILDREN)
    row.update(cpuS=own.ru_utime+own.ru_stime+children.ru_utime+children.ru_stime,
               parentPeakKiB=own.ru_maxrss, largestChildKiB=children.ru_maxrss)
    print(encoded(row).decode(), flush=True)


def measure(count, short, fd, recording):
    import psutil
    import parallel_cycle as p
    cmd = [sys.executable, "-B", "-c",
           f"from bench_parallel import single; single({count}, {short}, {fd}, {recording})"]
    start = perf_counter()
    peak = samples = 0
    with subprocess.Popen(cmd, pass_fds=(fd,), cwd=HERE, env=dict(os.environ, **p.THREADS),
                          stdout=subprocess.PIPE) as child:
        leader = psutil.Process(child.pid)
        try:
            while child.poll() is None:
                total = 0
                try:
                    for process in [leader]+leader.children(recursive=True):
                        try:
                            total += process.memory_info().rss
                        except psutil.NoSuchProcess:
                            pass
                except psutil.NoSuchProcess:
                    pass
                peak = max(peak, total)
                samples += 1
                try:
                    stdout, _ = child.communicate(timeout=.05)
                except subprocess.TimeoutExpired:
                    continue
            stdout, _ = child.communicate()
        except BaseException:
            if child.poll() is None:
                child.terminate()
            raise
        need(child.returncode == 0, "failed synthetic process")
        elapsed = perf_counter()-start
    row = json.loads(stdout)
    row.update(wallS=elapsed, familyPeakBytes=peak, samples=samples,
               mode=f"workers-{count}" if count else "serial")
    return row


def compare(workers, short, twice):
    import parallel_cycle as p
    info = p.resources()
    bench = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    need(max(workers) <= info["usable"] and len(set(workers)) == len(workers), "invalid CPU request")
    modes = [0, *workers]
    if twice:
        modes += list(reversed(modes))
    runs = []
    # Anonymous, synthetic-only comparator. Close the writer before comparison.
    fd = os.memfd_create("synthetic-comparison", flags=os.MFD_CLOEXEC)
    try:
        for i, mode in enumerate(modes):
            os.lseek(fd, 0, os.SEEK_SET)
            row = measure(mode, short, fd, i == 0)
            if i == 0:
                reader = os.open(f"/proc/self/fd/{fd}", os.O_RDONLY | os.O_CLOEXEC)
                os.close(fd)
                fd = reader
            runs.append(row)
            need(row["records"] == (12 if short else 1155), "incomplete comparison")
            for key in ("sha256", "versions", "streamSha256", "records"):
                need(row[key] == runs[0][key], "inconsistent "+key)
            print("SYNTHETIC", row["mode"], round(row["wallS"], 3), "s",
                  round(row["familyPeakBytes"]/p.MIB, 1), "MiB", file=sys.stderr, flush=True)
        need(bench == hashlib.sha256(Path(__file__).read_bytes()).hexdigest(), "changed comparison")
        return dict(base=p.BASE, syntheticOnly=True, resources=info, comparedBytes=os.fstat(fd).st_size,
                    runs=runs, benchSha256=bench)
    finally:
        os.close(fd)


if __name__ == "__main__":
    def stop(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, stop)
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--controls-only", action="store_true")
    parser.add_argument("--twice", action="store_true")
    parser.add_argument("--workers", type=int, choices=(1, 2, 4), nargs="+", default=[1, 2, 4])
    options = parser.parse_args()
    print(json.dumps(compare(options.workers, options.controls_only, options.twice), sort_keys=True,
                     allow_nan=False, indent=2))
