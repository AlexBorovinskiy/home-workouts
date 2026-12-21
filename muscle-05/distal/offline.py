"""Read-only source audit for authorized QA. Never writes a ZIP, mesh or image."""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from zipfile import BadZipFile

import numpy as np

from contacts import (Bone, EPS, FIRST, GuardError, LAST_PRE, RINGS, SIDES, TriangleIndex,
                      clears, require, volume)
from inputs import (B_REPLAY, FACE_IDS, IDS, R1, R1_SHA, SEEK2, emit, plan, read_originals)
from screen import sections, other_layer_depth
from seek2 import FEMUR, PATELLA, TIBIA, FIBULA, InputError, xform


ADJACENT = {FEMUR: "femur", TIBIA: "tibia", FIBULA: "fibula"}
GROUPS = ("pre", "bridge", "rim", "fanElsewhere")
# This threshold reproduces an R1 peer *report column*, not a pass criterion.
PEER_REVIEW = .006


def at(row):
    return dict(tSeconds=round(row["t"], 9), kind=row["kind"], phase=row["phase"],
                lowerKey=row["i"], kneeDegrees=round(row["knee"], 3))


def peak(report, field, value, row):
    if field not in report or value > report[field]["value"]:
        report[field] = dict(value=float(value), **at(row))


def observe(report, row, result):
    count = report.setdefault("counts", Counter())
    count["observed"] += 1
    count["unresolved"] += int(result["unresolved"] or result["contained"])
    count["anyInside"] += int(result["peak"] > 0)
    for k, n in zip(GROUPS, result["contacts"], strict=True):
        count[k+"ContactSamples"] += int(n > 0)
    peak(report, "sampledInsideMm", result["peak"]*1e3, row)
    if "prePeak" in result:
        name = "Keys" if row["kind"] == "key" else "Extras"
        count["preOverFilter"+name] += int(result["preCount"] > 0)
        count["endOverFilter"+name] += int(result["terminalCount"] > 0)
        count["nonExteriorRim"] += int(result["minRimArrival"] <= EPS)
        count["centrePathContactSamples"] += int(result["centrePairs"] > 0)
        count["ambiguousPoints"] += result["ambiguousPoints"]
        count["targetFanPairs"] += result["targetPairs"]
        for k in ("prePeak", "terminalPeak", "tipError"):
            peak(report, k+"Mm", result[k]*1e3, row)


def rings(p):
    return p[:-2].reshape(RINGS, SIDES, 3).astype(float)


def check_displacement(before, after, stats):
    require(0 < stats["lift"] <= stats["bound"], "reported lift")
    require(np.array_equal(before[:(FIRST+1)*SIDES], after[:(FIRST+1)*SIDES]) and
            np.array_equal(before[-2:], after[-2:]), "fixed R1 vertices changed")
    # Verify the resulting F32 surface, not just the requested centre vector.
    original, moved = rings(before), rings(after)
    offset = (moved[-1]-original[-1]).mean(axis=0)
    s = np.clip((np.arange(RINGS)-FIRST)/(LAST_PRE-FIRST), 0., 1.)
    w = s*s*(3-2*s)
    discrepancy = np.linalg.norm(moved-original-w[:, None, None]*offset, axis=2)
    require(discrepancy.max() <= EPS, "nonrigid ring change")
    width = np.linalg.norm(original[-1, 0]-original[-1, 12])/2
    centres = (original[FIRST:LAST_PRE+1, 0]+original[FIRST:LAST_PRE+1, 12])/2
    length = np.linalg.norm(np.diff(centres, axis=0), axis=1).sum()
    require(np.linalg.norm(offset) <= min(3*width, length/3)+EPS, "actual local lift bound")
    return offset, width


def shape_data(vertices, zones, self_screen):
    info = sections(vertices, SIDES)
    tri = np.asarray(vertices, float)[zones.faces]
    a, b, c = tri.transpose(1, 0, 2)
    normals = np.cross(b-a, c-a)
    v = volume(tri)
    bad = bool(info["reversed"] or info["degenerate"] or v <= 0 or
               (np.linalg.norm(normals, axis=1) <= EPS**2).any())
    contact = False
    if self_screen:
        hits = TriangleIndex(tri).hits(tri[zones.changed],
                                       (zones.faces[zones.changed], zones.faces))
        contact = bool(len(hits))
    return v, bad, contact, info["maxEdgeMm"]


def check_shape(report, row, vertices, zones, self_screen, memo):
    key = (self_screen, hashlib.sha256(vertices).digest())
    if key not in memo:
        memo[key] = shape_data(vertices, zones, self_screen)
    v, bad, contact, edge = memo[key]
    count = report.setdefault("counts", Counter())
    count["foldOrDegenerate"] += int(bad)
    peak(report, "maxLongitudinalEdgeMm", edge, row)
    if self_screen:
        count["changedSelfContactSamples"] += int(contact)
    return v, bad or contact


def peer_depths(buffers, faces):
    # Exactly R1's directed vertex-to-neighbour measurement. Never fill
    # missing candidate data with old VM or VI. VL is the frozen control.
    result = {}
    for j, target in enumerate(buffers):
        if target is None:
            continue
        peers = [k for k in range(3) if k != j and buffers[k] is not None]
        if not peers:
            continue
        samples = other_layer_depth(target, faces, [buffers[k] for k in peers])
        for k, distances in zip(peers, samples.reshape(len(peers), -1), strict=True):
            result[k, j] = float(distances.max())
    return result


def compare_peers(report, row, before, after, faces, memo=None):
    if memo is None:
        memo = {}
    def measure(buffers):
        key = tuple(hashlib.sha256(p).digest() if p is not None else None for p in buffers)
        if key not in memo:
            memo[key] = peer_depths(buffers, faces)
        return memo[key]
    original, new = measure(before), measure(after)
    flagged = set()
    for pair, v in original.items():
        k, j = pair
        out = report.setdefault(IDS[k]+"_in_"+IDS[j], {})
        count = out.setdefault("counts", Counter())
        peak(out, "beforeMm", v*1000, row)
        count["beforeOver6mm"] += int(v > PEER_REVIEW)
        if pair not in new:
            count["unobservedCandidate"] += 1
            continue
        d = new[pair]
        count["compared"] += 1
        count["afterOver6mm"] += int(d > PEER_REVIEW)
        peak(out, "afterMm", d*1000, row)
        peak(out, "increaseMm", max(0., d-v)*1000, row)
        if d > PEER_REVIEW >= v:
            count["newOver6mm"] += 1
            flagged.update([k, j])
    return flagged-{0}


def interpolation(frames, row, poses):
    if not row["alpha"]:
        return
    i = row["i"]
    a, b = [np.array(f["matrices"]).reshape(160, 4, 4).swapaxes(-1, -2)
            for f in frames[i:i+2]]
    expected = a[:, :3, 3]+row["alpha"]*(b[:, :3, 3]-a[:, :3, 3])
    require(np.max(np.abs(poses[:, :3, 3]-expected)) <= 1.e-12, "interpolated translation")
    unchanged = np.all(a == b, axis=(1, 2))
    require(np.array_equal(a[unchanged], poses[unchanged]), "fixed bone drift")


def fingerprint(poses, baseline, draft):
    state = hashlib.sha256(poses.tobytes())
    for v in baseline+draft:
        state.update(b"unavailable" if v is None else v.tobytes())
    return state.digest()


def audit(recipe, frames, rows, three, supports, ids, *, full, patella_only=False):
    """Process every emitted state, retaining only scalar summaries and hashes."""
    require(not (full and patella_only), "a focused check cannot be a full audit")
    patella = supports[PATELLA]
    streams = emit(recipe, frames, rows, three, patella, ids)
    controls = {k: {} for k in IDS}
    proposals = {k: {} for k in IDS[1:]}
    reasons = {k: Counter() for k in IDS[1:]}
    last, previous, paired, held = {}, {}, {}, None
    timing = Counter()
    peers = {}
    # All faces are from one immutable R1 topology for this run. Only
    # byte-identical local surfaces can share shape and peer measurements.
    shape_memo, peer_memo = {}, {}
    local_frame = np.array(recipe["frame"]).reshape(4, 4).T
    for row, poses, zones, base, proposed, stats in streams:
        timing[row["kind"]] += 1
        timing[row["phase"]+"States"] += 1
        interpolation(frames, row, poses)
        digest = fingerprint(poses, base, proposed)
        if row["kind"] == "key":
            key = min(row["i"], 570-row["i"])
            require(paired.setdefault(key, digest) == digest, "asymmetric return at a saved key")
        if row["phase"] == "hold":
            held = digest if held is None else held
            require(digest == held, "changing shape or pose during hold")
        frame = poses[FEMUR]@local_frame
        local = {k: np.linalg.solve(poses[k], frame) for k in supports}
        for j, name in enumerate(IDS):
            old, draft = base[j], proposed[j]
            target = ids[name]
            before = controls[name]
            observation = patella.audit(xform(local[PATELLA], old), zones, target, parity=True)
            observe(before.setdefault("patella", {}), row, observation)
            v, _ = check_shape(before, row, old, zones, False, shape_memo)
            if j == 0:
                continue
            for key, label in ADJACENT.items():
                if key in supports:
                    check = supports[key].audit(xform(local[key], old), zones)
                    observe(before.setdefault(label, {}), row, check)
            if draft is None:
                reasons[name]["no proposal: "+stats[j]["reason"]] += 1
                previous.pop(name, None)
                last.pop(name, None)
                continue
            out = proposals[name]
            offset, width = check_displacement(old, draft, stats[j])
            peak(out, "liftMm", np.linalg.norm(offset)*1e3, row)
            if name in previous:
                jump = np.linalg.norm(offset-previous[name])
                peak(out, "liftVectorStepMm", jump*1e3, row)
                # Keep a coarse step change in the review queue. A missing
                # state never counts as a continuous or invisible transition.
                if jump > width:
                    reasons[name]["offset jump exceeds rim half-width"] += 1
                prior, candidate = last[name]
                for k, delta in (("originalStepMm", old-prior), ("draftStepMm", draft-candidate)):
                    peak(out, k, float(np.linalg.norm(delta, axis=1).max())*1e3, row)
            previous[name], last[name] = offset, (old, draft)
            after_v, bad = check_shape(out, row, draft, zones, not patella_only, shape_memo)
            if bad:
                reasons[name]["shape or self contact"] += 1
            require(v > 0., "invalid control volume")
            peak(out, "absoluteVolumeChangePct", abs(after_v/v-1)*100, row)
            contact = patella.audit(xform(local[PATELLA], draft), zones, target, parity=True)
            observe(out.setdefault("patella", {}), row, contact)
            if not clears(contact):
                reasons[name]["patella unresolved"] += 1
            for key, label in ADJACENT.items():
                if key in supports:
                    check = supports[key].audit(xform(local[key], draft), zones)
                    observe(out.setdefault(label, {}), row, check)
                    if not clears(check):
                        reasons[name][label+" unresolved"] += 1
        if not patella_only:
            for j in compare_peers(peers, row, base, [base[0], *proposed[1:]], zones.faces, peer_memo):
                reasons[IDS[j]]["new peer review flag"] += 1
    require(sum(timing[k] for k in ("key", "midpoint", "hold")) == len(rows), "incomplete samples")
    if full:
        require(timing["key"] == 571 and timing["midpoint"] == 570 and timing["hold"] == 2 and
                timing["holdStates"] == 3 and len(paired) == 286 and
                rows[0]["t"] == 0 and rows[-1]["t"] == 4.5 and
                set(supports) == {PATELLA, *ADJACENT}, "incomplete cycle or supports")
    cycle = len(rows) == 1143 and timing["key"] == 571 and timing["holdStates"] == 3
    return dict(samples=timing, original=controls, proposed=proposals, peers=peers,
                uniqueShapeQueries=len(shape_memo), uniquePeerQueries=len(peer_memo),
                checkedKeyMatrixElements=timing["key"]*160*16,
                blockers=reasons, fullCycle=cycle, completeAudit=full,
                patellaOnly=patella_only, visible=False,
                disposition="HIDDEN" if not full or any(reasons.values()) else "OFFLINE_REVIEW_ONLY")


def run(args):
    source, recipe, three, digest = read_originals(args.seek2, args.r1)
    rows = plan(source.frames)
    full = args.window is None and not args.patella_only
    if args.window is not None:
        a, b = args.window
        require(0 <= a < b <= len(rows), "window must lie within 0..1143")
        rows = rows[a:b]
    slots = (PATELLA,) if args.patella_only else (PATELLA, *ADJACENT)
    bones = {k: Bone(source.local(k), strict=(k == PATELLA)) for k in slots}
    require(len(bones[PATELLA].points) == 7494, "right patella vertex count")
    result = audit(recipe, source.frames, rows, three, bones, FACE_IDS, full=full,
                   patella_only=args.patella_only)
    result.update(base=R1, r1=R1_SHA, seek2=SEEK2, recipe=digest, replay=B_REPLAY,
                  observation="private CPU surfaces only, no visual, anatomical or release verdict",
                  capProvenance="UNKNOWN", force=None, activation=None)
    return result


def main():
    cli = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    cli.add_argument("seek2", type=Path)
    cli.add_argument("r1", type=Path)
    cli.add_argument("--patella-only", action="store_true",
                     help="partial: omit other bones, peer and remote self-contact checks")
    cli.add_argument("--window", type=int, nargs=2, metavar=("START", "STOP"),
                     help="partial audit for diagnosis only, zero based and stop exclusive")
    try:
        result = run(cli.parse_args())
        print(json.dumps(result, sort_keys=True, allow_nan=False))
        return 3 if result["disposition"] == "HIDDEN" else 0
    except (ValueError, KeyError, TypeError, IndexError, OSError, BadZipFile,
            ArithmeticError, subprocess.SubprocessError) as exc:
        # Avoid printing a private path, data, JS stderr or archive contents.
        reason = str(exc) if isinstance(exc, (GuardError, InputError)) else type(exc).__name__
        print(json.dumps(dict(disposition="BLOCKED", visible=False, reason=reason)))
        return 2


if __name__ == "__main__":
    sys.exit(main())
