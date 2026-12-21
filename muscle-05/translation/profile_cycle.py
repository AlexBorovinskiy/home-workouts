"""Synthetic-only, sequential fresh-process A/B comparison. No R1 argument.

The parent compares every byte of each observation to the first pass via
a private temporary stream. Nothing read from the stream enters a solver.
"""
from __future__ import annotations

import argparse
from contextlib import nullcontext
import hashlib
import json
import os
from pathlib import Path
import resource
import struct
import subprocess
import sys
import tempfile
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


def worker(mode, controls_only, evidence):
    import numpy as np
    import full_cycle as runner
    import peer_cycle as candidate

    before = candidate.identity()
    v, solver = runner.implementation()
    for name, digest in FIXTURES.items():
        need(hashlib.sha256((HERE/name).read_bytes()).hexdigest() == digest, "wrong fixture "+name)
    from controls import fixture, hull
    from contacts import Bone
    from seek2 import FEMUR, PATELLA, TIBIA, FIBULA, xform
    from test_translation import Translation, ridge

    # Same synthetic source, control labels and supports as cycle_fixture.py.
    # No fake successful R1 identity, no change to original() or reconcile().
    recipe, frames, rows, three, ball, ids = fixture()
    labels = [rows[i]["t"] for i in (0, 285, 500, 540, 569, 570)]

    def api(cap):
        return SimpleNamespace(FEMUR=FEMUR, PATELLA=PATELLA, MOVABLE=v.MOVABLE, BAND=v.BAND,
                               FACE_IDS=cap, emit=v.emit, plan=v.plan, propose=v.propose,
                               selected_rows=lambda f: v.selected_rows(f, labels), reconcile=v.reconcile)

    def box(x):
        return Bone(hull(np.array([[x+a*.003, b*.005, c*.004] for a in (-1, 1)
                                   for b in (-1, 1) for c in (-1, 1)])), strict=True)

    def freeze_supports(name, bones, cap):
        evidence.write(name, encoded(cap))
        for slot, bone in sorted(bones.items()):
            a = bone.index.tri
            evidence.write(name, encoded([slot, a.dtype.str, a.shape]))
            evidence.write(name, a.tobytes())

    class ObservedCycle(runner.Cycle):
        evaluate_seconds = 0.

        def evaluate(self, packet, prior):
            started = perf_counter()
            trial, reused = super().evaluate(packet, prior)
            self.evaluate_seconds += perf_counter()-started
            evidence.write(self.current, encoded(packet[0]))
            evidence.observe(self.current, trial, reused)
            return trial, reused

    def calendar():
        bones = {PATELLA: ball, FEMUR: box(-.3), TIBIA: box(-.45), FIBULA: box(-.65)}
        freeze_supports("calendar", bones, ids)
        start = perf_counter()
        cycle = ObservedCycle(api(ids), solver, recipe, frames, three, bones)
        cycle.run(runner.progress)
        code, report = runner.finish(cycle)
        elapsed = perf_counter()-start
        need(code == 3 and report["disposition"] == "HIDDEN" and report["completeCalendar"]
             and report["controls"]["unmatchedSeconds"] == labels[2:]
             and report["coverage"]["states"]["NO_EDIT"] == 1143
             and report["transitions"]["measured"] == 1142 and not report["visible"]
             and not report["continuousGuarantee"], "unexpected cylinder result")
        evidence.write("calendar report", encoded(report))
        return dict(seconds=elapsed, evaluateS=cycle.evaluate_seconds, ids=1143, steps=1142,
                    calls=report["solverCalls"], reused=report["byteReuses"], exitCode=code,
                    disposition=report["disposition"])

    def controls():
        # These IDs are local tube controls, never observations of real B.
        Translation.setUpClass()
        times, states = {}, {}
        for variant in ("active", "clear", "travel", "peer", "missing"):
            case = Translation()
            case.setUp()
            if variant == "clear":
                case.layers["VI"] = active
            if variant == "travel":
                case.bones[FEMUR] = Bone(xform(case.local, ridge()+[.004, 0., 0.]), strict=True)
            if variant == "peer":
                case.layers["VM"] = (case.vi+[.004, 0., 0.]).astype(np.float32)
            cap = {"VI":case.cap}
            freeze_supports(variant, case.bones, cap)
            cycle = runner.Cycle(api(cap), solver, {"frame":case.local.T.ravel()},
                                 frames, "", case.bones)
            raw = [case.layers[n] for n in ("VL", "VM", "VI")]
            absent = variant == "missing"
            stats = [dict(reason="control only"), dict(reason="absent" if absent else None),
                     dict(reason=None)]
            packet = (rows[0], case.poses, SimpleNamespace(faces=case.faces), raw,
                      [None, None if absent else raw[1], raw[2]], stats)
            start = perf_counter()
            trial, reused = cycle.evaluate(packet, None)
            times[variant] = perf_counter()-start
            evidence.observe("tube-"+variant, trial, reused)
            details = trial.value.details
            states[variant] = trial.value.state
            if variant == "active":
                need(states[variant] == "PENDING_REVIEW" and trial.output is not None
                     and details["before"]["pairs"] > 0, "missing active result")
                active = np.frombuffer(trial.output, np.float32).reshape(case.vi.shape)
            if variant in ("active", "clear"):
                need(details["bones"]["femur"]["pairs"] == 0
                     and details["bones"]["patella"]["tipPairs"] == 24
                     and details["contour"]["nonSharedSelfPairs"] == 0
                     and all(r["sweptPairs"] == r["newPairs"] == 0
                             for r in details["peers"].values()), "lost contact checks")
            else:
                word = {"travel":"travel", "peer":"taper", "missing":"missing"}[variant]
                need(trial.output is None and word in details["reason"], "wrong rejection")
        need(states == dict(active="PENDING_REVIEW", clear="NO_EDIT", travel="HIDDEN",
                            peer="HIDDEN", missing="HIDDEN"), "tube states")
        return dict(seconds=times, states=states)

    scope = candidate.unchanged_peers(solver) if mode == "candidate" else nullcontext()
    with scope as counts:
        report = {} if controls_only else dict(calendar=calendar())
        report["controls"] = controls()
    need(before == candidate.identity(), "changed code")
    return dict(**report, mode=mode, candidateSha256=before, peerCounts=counts, **evidence.finish(),
                versions=runner.versions(),
                pythonPeakKiB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                largestChildKiB=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss)


def compare(controls_only=False):
    # ABBA. Each pass has its own interpreter, VTK objects and Node children.
    # The stream is comparison evidence only. It is never a recovery point.
    runs = []
    with tempfile.TemporaryDirectory(prefix="synthetic-vi-") as temp:
        for num, mode in enumerate(("original", "candidate", "candidate", "original")):
            args = [sys.executable, "-B", str(Path(__file__).resolve()), "--worker", mode]
            if controls_only:
                args.append("--controls-only")
            if num == 0:
                args.append("--record")
            start = perf_counter()
            result = subprocess.run(args, cwd=temp, stdout=subprocess.PIPE, check=True,
                                    env=dict(os.environ, OPENBLAS_NUM_THREADS="1", VTK_SMP_MAX_THREADS="1"))
            elapsed = perf_counter()-start
            data = json.loads(result.stdout)
            data.update(wallS=elapsed, run=num+1)
            runs.append(data)
            print("SYNTHETIC", num+1, mode, round(elapsed, 3), "s", file=sys.stderr, flush=True)
        for key in ("versions", "streamSha256", "records", "candidateSha256"):
            need(all(r[key] == runs[0][key] for r in runs), "inconsistent "+key)
        need(runs[0]["records"] == (5 if controls_only else 1148), "incomplete run")
        print(json.dumps(dict(syntheticOnly=True, base="1880cdd17f091dd2d930d1d2569cf4171aa1a4a3",
                              runs=runs, comparedBytes=Path(temp, "observations.bin").stat().st_size),
                         sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--controls-only", action="store_true")
    parser.add_argument("--worker", choices=["original", "candidate"], help=argparse.SUPPRESS)
    parser.add_argument("--record", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.worker:
        with open("observations.bin", "xb" if args.record else "rb") as stream:
            print(json.dumps(worker(args.worker, args.controls_only, Evidence(stream, args.record)),
                             sort_keys=True, allow_nan=False))
    else:
        compare(args.controls_only)
