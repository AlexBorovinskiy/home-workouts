"""Offline full-cycle runner for the original 4ed4f98 VI proposal on the saved R1.

One final JSON summary on stdout. No checkpoint import, output geometry or UI.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import gc
import hashlib
import json
from pathlib import Path
import platform
import signal
import subprocess
import sys

import numpy as np

from cycle_report import (CENTRE, COUNT, GROUPS, IDS, OFF, ON, Invalid, Ledger,
                          Measurement, coverage, need)

HERE = Path(__file__).resolve().parent
SOURCE = "4ed4f986f7d9924bb8125041ce58b550cceb6fd8"
ARCHIVE = "e643f332fcceb47ba3bfd7622811615452725d627dabe405e6c0c0f58575bd3d"
PINS = {
    "verify.py": "2c22e36aaf7fc3b82e4f7d7bf1284b5bd5d3a6bcc6a50db12f56908fee82de6e",
    "translate.py": "23a95ae6187e640392d094656622021dbf236c69e548713763eafdeed04069cf",
    "projection.cjs": "56a9dd470472e76bc57db10fe684da3265e7eb8400538ff133541817573bb219",
    "../distal/approach.cjs": "35648277ccc83ac130c72a67b24053e7476cc4770bfa9e35d9ca6916212cf8ac",
    "../distal/emit.cjs": "6498db27c22b0055f5d0d829844a4f2d856a56a2a706817719c41ac8501b6e26",
    "../distal/inputs.py": "058c324d871872f76d9da5547b486c3a0c8e112cd2317227b43fd0cf8c65a6dd",
    "../distal/contacts.py": "4c73618863922796462eb5d626d203c311976bc79a3845d7713f7d76bb24a76a",
    "../screen.py": "858d84727f92cd838a97951cd7c9f299bfa9b76b71d1ef0fb96b4ccd79b6489f",
    "../seek2.py": "1e6e1b32da4cccceed4664f75726903bfd9db86a6776f567dd9c02bfdb46c530",
    "../fit.py": "984237455dd0b43073e65d2d3ed986d56cb4019239e924c1d0b8e0e6a4efa7e2",
    "../path.js": "6950c29deed84b66db3b474e05413d3c4112533542f2a7984e20c23064ea0945",
    "../section.js": "5b3f0b941272d712a6f9c141ce70d5b981497d3c3a77584198805650d49d51d6",
}
GROUPS_PER_BATCH = 32


def check_sources():
    for name, digest in PINS.items():
        need(hashlib.sha256((HERE/name).read_bytes()).hexdigest() == digest,
             "source pin mismatch "+name)
    return {name: hashlib.sha256((HERE/name).read_bytes()).hexdigest()
            for name in ("full_cycle.py", "cycle_report.py")}


def implementation():
    import verify as v
    import translate as solver
    for name in PINS:
        if name.endswith(".py"):
            module = sys.modules[Path(name).stem]
            need(Path(module.__file__).resolve() == (HERE/name).resolve(), "wrong imported source")
    need(v.R1_SHA == ARCHIVE and v.propose is solver.propose and v.FACE_IDS["VI"] == 13647,
         "source identity mismatch")
    v.sources()
    return v, solver


def versions():
    import scipy
    from vtkmodules.vtkCommonCore import vtkVersion
    node = subprocess.check_output(["node", "--version"], stderr=subprocess.PIPE, timeout=15)
    return dict(python=platform.python_version(), node=node.decode().strip(),
                numpy=np.__version__, scipy=scipy.__version__, vtk=vtkVersion.GetVTKVersion())


def snapshot(poses, frame, faces, raw, distal, stats):
    """Only within a run on the same immutable R1 supports and cap IDs.
    Compare the complete byte strings, including signed zero and dtype.
    """
    def exact(a):
        return None if a is None else (a.dtype.str, a.shape, a.tobytes())
    return (tuple(exact(a) for a in [poses, frame, faces, *raw, *distal]),
            json.dumps(stats, sort_keys=True, allow_nan=False))


def validate_inputs(v, poses, frame, faces, raw, distal, stats):
    need(poses.shape == (160, 4, 4) and frame.shape == (4, 4) and
         faces.shape == (3216, 3) and np.issubdtype(faces.dtype, np.integer)
         and np.isfinite(poses).all() and np.isfinite(frame).all(), "unusable transforms or faces")
    need(len(raw) == len(distal) == len(stats) == 3 and distal[0] is None and
         stats[0]["reason"] == "control only", "wrong layer set")
    for p in raw+[p for p in distal[1:] if p is not None]:
        need(p.dtype == np.float32 and p.shape == (1610, 3) and np.isfinite(p).all(),
             "invalid emitted loft")
    for k in (1, 2):
        need(bool(stats[k]["reason"]) == (distal[k] is None), "missing distal status")
        if distal[k] is not None:
            need(raw[k][:v.BAND.stop].tobytes() == distal[k][:v.BAND.stop].tobytes() and
                 raw[k][-2:].tobytes() == distal[k][-2:].tobytes(), "prior edit changed fixed inputs")


def fields(d, keys):
    need(all(type(d[k]) in (int, float) and np.isfinite(d[k]) for k in keys.split()),
         "incomplete numeric observation")


def checked_measurement(owner, result, source, movable, patch_query):
    """Check delivery of the pinned gates, never apply a new geometry limit."""
    d = json.loads(json.dumps(result.summary, allow_nan=False))
    state, out = d["disposition"], result.pending
    need(d["structure"] == "VI" and d["visible"] is False, "wrong layer or visibility")
    if state in ("HIDDEN", "FAIL"):
        need(out is None and type(d["reason"]) is str and d["reason"], "malformed rejection")
        return Measurement(owner, d)
    need(state in (OFF, ON), "unsupported solver disposition")
    need(source is not None and d["reason"] is None and isinstance(out, np.ndarray)
         and out.shape == source.shape and out.dtype == np.float32 and np.isfinite(out).all(),
         "missing accepted buffer")
    need(out[movable.stop:].tobytes() == source[movable.stop:].tobytes() and
         out[:movable.start].tobytes() == source[:movable.start].tobytes(), "VI edit escaped scope")
    need((state == OFF) == (source.tobytes() == out.tobytes()), "stale edit state")
    fields(d["before"], "pairs inside overFilter peakMm")
    fields(d["contour"], "maxAreaDeltaPct ring35AreaDeltaPct ring36AreaDeltaPct maxStepRatio "
           "maxTravelMm maxStorageResidualMm maxDihedralDeg nonSharedSelfPairs signedVolumeDeltaPct")
    need(d["contour"]["nonSharedSelfPairs"] == 0, "solver status contradicts self screen")
    for bone in ("tibia", "fibula", "femur"):
        b = d["bones"][bone]
        fields(b, "pairs inside overFilter peakMm")
        need(b["pairs"] == b["inside"] == 0, "solver status contradicts bone screen")
    patella = d["bones"]["patella"]
    fields(patella, "nonTargetPairs tipPairs peakMm tipErrorMm centrePairs")
    need(patella["cleared"] is True, "solver status contradicts patella screen")
    for name in ("VM", "VL"):
        p = d["peers"][name]
        fields(p, "beforePairs afterPairs newPairs newPeerFaces sweptPairs")
        need(p["newPairs"] == p["newPeerFaces"] == p["sweptPairs"] == 0
             and p["afterPairs"] <= p["beforePairs"], "solver status contradicts peer screen")
        for key in ("VI_in_peer", "peer_in_VI"):
            fields(p[key], "beforeMm afterMm increased")
            need(p[key]["increased"] == 0, "solver status contradicts directed depths")
    patch, weights, axis = frozenset(), None, None
    if state == ON:
        fields(d["solve"], "fixedLeft fixedRight activeRings contactFaces minOutwardCosine "
               "depthLowerBoundMm boundMm projectedMm")
        patch, weights, axis = patch_query(d)
    else:
        need(not d.get("solve") and d["before"]["pairs"] == d["before"]["inside"] == 0
             and d["contour"]["maxTravelMm"] == 0, "inconsistent zero edit")
    return Measurement(owner, d, source[movable].astype(float), out[movable].astype(float),
                       patch, weights, axis)


@dataclass(frozen=True)
class Trial:
    owner: object
    inputs: tuple
    value: Measurement
    output: bytes | None

    def matches(self, token, current):
        need(self.owner is token and self.value.owner is token, "stale cached result")
        return self.inputs == current


def safe_reason(exc):
    if isinstance(exc, Invalid):
        return str(exc)
    # Source InputError and GuardError contain fixed labels, not values.
    if (type(exc).__module__, type(exc).__name__) in (("seek2", "InputError"), ("contacts", "GuardError")):
        return str(exc)
    return type(exc).__name__


class Cycle:
    def __init__(self, v, solver, recipe, frames, three, bones):
        self.v, self.solver = v, solver
        self.recipe, self.frames, self.three, self.bones = recipe, frames, three, bones
        self.local = np.asarray(recipe["frame"], dtype=float).reshape(4, 4).T
        self.log = Ledger(v.plan(frames))
        # No call to verify.check or separate six-pose rerun. Use the same
        # reference selector and reconcile() on rows already accounted for.
        self.references = tuple(self.log.clock.index(r) for r in v.selected_rows(frames))
        need(len(set(self.references)) == 9 and
             self.references[5:] == (*CENTRE, COUNT-1), "wrong reference calendar")
        self.anchors = {}
        self.current = None
        self.topology = None
        self.max_rows = 0
        self.face_ids = dict(v.FACE_IDS)
        # One verified archive and one set of static supports for the entire
        # invocation. Mutable per-query caches are not result identities.
        for bone in bones.values():
            for array in (bone.points, bone.faces, bone.index.tri):
                array.setflags(write=False)

    def evaluate(self, packet, prior):
        _, poses, zones, raw, distal, stats = packet
        v, solver, log = self.v, self.solver, self.log
        frame = poses[v.FEMUR]@self.local
        faces = zones.faces
        validate_inputs(v, poses, frame, faces, raw, distal, stats)
        current = snapshot(poses, frame, faces, raw, distal, stats)
        if self.topology is None:
            self.topology = current[0][2]
        need(self.topology == current[0][2] and self.face_ids == v.FACE_IDS, "topology or cap IDs changed")
        if prior and prior.matches(log.token, current) and prior.value.state != "FAIL":
            return prior, True
        layers = dict(VL=raw[0], VM=distal[1], VI=distal[2])

        def patch(d):
            # Recover observations only. No change to the proposal, disposition
            # or limits. The same two adjacent fences determine every weight:
            # the cubic is zero everywhere outside that interval.
            local = np.linalg.solve(poses[v.FEMUR], frame)
            vi = distal[2].astype(float)
            band, index = solver.band_faces(faces), self.bones[v.FEMUR].index
            hits = index.hits(solver.xform(local, vi)[band])
            ids, solved = np.unique(hits[:, 1]), d["solve"]
            need(len(hits) == d["before"]["pairs"] and len(ids) == solved["contactFaces"],
                 "contact patch does not match solve")
            fences = [solved["fixedLeft"], solved["fixedRight"]]
            observed = {}
            w, _ = solver.weights_and_bound(vi, band[np.unique(hits[:, 0])], fences, observed)
            axis = solver.direction(vi, band, w, index.tri[ids], local, observed)
            need(all(solved[k] == n for k, n in observed.items()), "inconsistent solve observations")
            return frozenset(map(tuple, hits)), w[v.MOVABLE][::solver.SIDES].copy(), axis

        # Discard the inherited patella memo between true calls. Only this
        # runner's bounded, byte-compared reuse within a group is allowed.
        memo = self.bones[v.PATELLA]._results
        memo.clear()
        log.calls += 1
        try:
            result = v.propose(layers, faces, self.bones, poses, frame, self.face_ids["VI"])
            value = checked_measurement(log.token, result, distal[2], v.MOVABLE, patch)
            output = None if result.pending is None else result.pending.tobytes()
        except Exception as exc:
            value = Measurement(log.token, dict(disposition="FAIL", reason=safe_reason(exc)))
            output = None
        finally:
            memo.clear()
        need(snapshot(poses, frame, faces, raw, distal, stats) == current, "solver changed inputs")
        return Trial(log.token, current, value, output), False

    def group(self, indices, stream):
        first = None
        for i in indices:
            self.current = IDS[i]
            packet = next(stream, None)
            need(packet is not None, "truncated emission")
            need(packet[0] == self.log.clock[i], "missing or stale row from emitter")
            trial, reused = self.evaluate(packet, first)
            self.log.add(i, packet[0], trial.value, reused)
            if i in self.references:
                self.anchors[i] = trial
            if first is None:
                first = trial
            elif len(indices) == 2:
                same = first.matches(self.log.token, trial.inputs)
                out = None if first.output is None or trial.output is None else first.output == trial.output
                self.log.mirrors[indices[0]] = (same, out)

    def controls(self):
        need(set(self.anchors) == set(self.references), "incomplete control rows")
        anchors = [self.anchors[i] for i in self.references]
        rows = [dict(id=IDS[i], seconds=self.log.clock[i]["t"], **self.log.records[i])
                for i in self.references]
        hidden = any(r["disposition"] == "HIDDEN" for r in rows)
        checked = self.v.reconcile(dict(observations=rows, disposition=(
            "HIDDEN" if hidden else "SAMPLED_REVIEW_ONLY")))
        expected = "HIDDEN" if hidden or checked.get("unmatchedSeconds") else "SAMPLED_REVIEW_ONLY"
        need(checked["disposition"] == expected, "unsupported reference disposition")
        # Show which identity failed, even on a rejected run. Retain the
        # original six-input requirement on complete bytes, not hashes.
        markers = dict(distinctInputs=len({t.inputs for t in anchors}))
        for name, group in (("hold", anchors[5:8]), ("return", [anchors[0], anchors[-1]])):
            equal = all(t.matches(self.log.token, group[0].inputs) for t in group)
            outputs = [t.output for t in group]
            markers[name] = dict(sameInputs=equal, sameOutput=None if None in outputs
                                 else len(set(outputs)) == 1)
        markers["referenceRows"] = [dict(id=r["id"], seconds=r["seconds"],
            state=r["disposition"], before=r.get("before"), expected=r["wholeVIReferenceOverFilter"],
            vtkReferencePairs=r["bandReferenceVtkPairs"]) for r in rows[:6]]
        markers["unmatchedSeconds"] = checked.get("unmatchedSeconds", [])
        self.log.controls = markers
        self.anchors.clear()
        for name in ("hold", "return"):
            need(markers[name]["sameInputs"] and markers[name]["sameOutput"] is not False,
                 name+" identity failed")
        need(markers["distinctInputs"] == 6, "wrong reference input identities")

    def run(self, progress=None):
        need(not self.log.records and self.log.calls == 0, "stale run")
        for start in range(0, len(GROUPS), GROUPS_PER_BATCH):
            batch = GROUPS[start:start+GROUPS_PER_BATCH]
            rows = [dict(self.log.clock[i]) for g in batch for i in g]
            self.max_rows = max(self.max_rows, len(rows))
            need(self.max_rows <= 2*GROUPS_PER_BATCH+1, "emission batch limit")
            stream = self.v.emit(self.recipe, self.frames, rows, self.three,
                                 self.bones[self.v.PATELLA], dict(self.face_ids))
            for indices in batch:
                self.group(indices, stream)
            # Exhausting the generator also runs emit()'s trailing-byte check.
            end = object()
            need(next(stream, end) is end, "unexpected extra emitted row")
            if progress:
                progress(self.log)
            gc.collect()
        self.current = None
        self.controls()
        self.log.complete()


def progress(log):
    rejected = sum(r["disposition"] in ("FAIL", "HIDDEN") for r in log.records.values())
    print(f"PARTIAL: {len(log.records)}/{COUNT} IDs, {log.calls} proposals, "
          f"{len(log.reused)} reused, {rejected} unresolved", file=sys.stderr, flush=True)


def finish(cycle, issue=None, interrupted=False):
    """A completed ID census and an available output are different facts."""
    log = None if cycle is None else cycle.log
    data = log.summary() if log is not None else dict(coverage=coverage({}))
    states = data["coverage"]["states"]
    done = bool(log is not None and log.finished and not states["MISSING"])
    if interrupted:
        status, code = "INTERRUPTED", 130
    elif issue is not None or not done or states["FAIL"]:
        status, code = ("BLOCKED" if log is None else "FAIL"), 2
        issue = issue or ("failed solver rows" if states["FAIL"] else "incomplete cycle")
    elif states["HIDDEN"] or log.controls["unmatchedSeconds"]:
        status, code = "HIDDEN", 3
        issue = "unresolved solution or reference localization"
    elif len(log.edges) != COUNT-1 or any(e is None for e in log.edges.values()):
        status, code, issue = "FAIL", 2, "missing transition evidence"
    else:
        status, code = "SAMPLED_REVIEW_ONLY", 0
    data.update(disposition=status, exitCode=code, reason=issue, completeCalendar=done,
                activeID=cycle.current if cycle and issue else None,
                visible=False, continuousGuarantee=False, structure="VI", provenance="UNKNOWN",
                attachment="UNKNOWN",
                releaseVerdict=None, force=None, activation=None, source=SOURCE,
                requiredR1=ARCHIVE, batchLimit=2*GROUPS_PER_BATCH+1,
                largestBatch=cycle.max_rows if cycle else 0)
    return code, data


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("r1", type=Path)
    args = parser.parse_args(argv)
    audit = None
    meta = {}
    issue = None
    interrupted = False
    try:
        meta["runnerSha256"] = check_sources()
        v, solver = implementation()
        meta["versions"] = versions()
        recipe, frames, three, bones = v.original(args.r1)
        meta.update(verifiedR1=v.R1_SHA, original=v.R1, distal=v.BASE,
                    recipe=v.RECIPE, replay=v.B_REPLAY)
        audit = Cycle(v, solver, recipe, frames, three, bones)
        audit.run(progress)
        need(meta["runnerSha256"] == check_sources(), "runner changed during execution")
    except KeyboardInterrupt:
        issue, interrupted = "interrupted", True
    except Exception as exc:
        issue = safe_reason(exc)
    code, report = finish(audit, issue, interrupted)
    report.update(meta)
    print(json.dumps(report, sort_keys=True, allow_nan=False), flush=True)
    return code


if __name__ == "__main__":
    def stop(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, stop)
    sys.exit(main())
