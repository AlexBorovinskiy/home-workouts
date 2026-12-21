"""Bounded VI translation for authorized QA. Only the previously saved, exact R1.
In-memory computation. No builder, path search, downloads, files or rendering.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
from zipfile import BadZipFile, ZipFile

import numpy as np

from translate import BAND, LABEL, MOVABLE, ROOT, propose
from contacts import Bone, GuardError, require
from inputs import (B_REPLAY, FACE_IDS, IDS, LAYER, R1, R1_BYTES, R1_SHA, REGISTRY,
                    SCREEN, SEEK2, SOURCE, emit, plan)
from seek2 import (FEMUR, PATELLA, PINS, RIGHT, SHARDS, InputError, buffers,
                   candidate_cap, load_replay, pieces, sha, xform)

BASE = "a6d4867e00af7cd14fad34902094692d4d224899"
RECIPE = "9a8b0ca71b6ed4d0efe49f20378a72033cc5999ef79b279504e7cb5c2adc78f3"
DISTAL = {
    "approach.cjs": "35648277ccc83ac130c72a67b24053e7476cc4770bfa9e35d9ca6916212cf8ac",
    "emit.cjs": "6498db27c22b0055f5d0d829844a4f2d856a56a2a706817719c41ac8501b6e26",
    "inputs.py": "058c324d871872f76d9da5547b486c3a0c8e112cd2317227b43fd0cf8c65a6dd",
    "contacts.py": "4c73618863922796462eb5d626d203c311976bc79a3845d7713f7d76bb24a76a",
}
# Diagnostic clock labels from QA #7906146969. Resolve them back to actual B
# samples, never feed rounded times into the interpolation routine.
LABELS = (0., 1.026940, 1.722240, 1.842703, 1.965098, 2.)
# QA counted the whole VI, while this experiment probes just the band.
# Missing part of the published finding is a localization problem, not a
# successful correction. The 0.1 mm reporting filter never clears a trial.
QA_COUNTS = (0, 0, 44, 55, 59, 59)
# VTK zero-tolerance counts from #7907429952. Compare and report, since
# possible-contact SAT uses the existing a6d4867 storage uncertainty.
QA_PAIRS = (0, 0, 218, 242, 251, 254)


def sources():
    require(all(sha((ROOT/"distal"/name).read_bytes()) == h for name, h in DISTAL.items())
            and sha((ROOT/"screen.py").read_bytes()) == SCREEN, "wrong a6d4867 dependency")


def original(path):
    """R1 contains the exact original B members. Read them under the R1
    archive pin and per-member identity checks, without reconstructing a ZIP.
    """
    require(path.is_file() and path.stat().st_size == R1_BYTES, "exact R1 size required")
    raw = path.read_bytes()
    require(sha(raw) == R1_SHA, "exact R1 digest required")
    sources()
    with ZipFile(io.BytesIO(raw)) as z:
        require(len(z.namelist()) == len(set(z.namelist())) == 31 and z.testzip() is None,
                "R1 membership or CRC")
        manifest = json.loads(z.read("m05-manifest.json"))
        require(manifest["sourceCommit"] == SOURCE and manifest["sourceSha256"] == SEEK2 and
                manifest["sourceReplayB"] == B_REPLAY and manifest["registrySha256"] == REGISTRY and
                manifest["side"] == "right" and manifest["keys"] == 571 and
                tuple(manifest["visible"]) == IDS and manifest["donorAttachments"] == "UNKNOWN",
                "wrong R1 provenance")
        files = {k: (ROOT/k).read_bytes() for k in ("seek2.py", "fit.py", "path.js", "section.js")}
        layer = z.read("m05-layer.js")
        require(all(sha(b) == manifest["builderFilesSha256"][k] for k, b in files.items()) and
                sha(layer) == LAYER and layer.startswith(files["section.js"]+b"\n"+files["path.js"]+b"\n"),
                "wrong R1 emitter")
        packed = z.read("m05-recipe.js")
        head = b"window.M05_PRIVATE = "
        require(sha(packed) == RECIPE == manifest["newMembers"]["m05-recipe.js"] and
                packed.startswith(head) and packed.endswith(b";\n"), "wrong saved recipe")
        data = json.loads(packed[len(head):-2])
        recipe = data["fit"]
        require(data["side"] == data["legend"]["side"] == "right" and
                data["legend"]["registrySha256"] == REGISTRY and
                tuple(m["id"] for m in recipe["members"]) == IDS, "right VI recipe required")
        replay, poses = load_replay(z.read("shoulder-replay.js"))
        three = z.read("three-offline.js")
        require(sha(three) == PINS["three-offline.js"], "wrong Three interpolation")
        selected = {}
        for slot in LABEL:
            mesh = replay["meshes"][slot]
            require(mesh["id"] == RIGHT[slot][0]+"-r" and not mesh.get("mirrorZ"),
                    "wrong support or side")
            selected[mesh["geometry"]] = slot
        bones = {}
        for shard in SHARDS:
            for record in pieces(z.read(shard)):
                slot = selected.get(record["id"])
                if slot is None:
                    continue
                buf = buffers(record)
                _, count, digest = RIGHT[slot]
                require(slot not in bones and buf.indices is None and buf.vertex_sha256 == digest
                        and len(buf.triangles()) == count, "wrong right support buffer")
                bones[slot] = Bone(buf.triangles())
        require(set(bones) == set(LABEL) and len(bones[FEMUR].points) == 108704 and
                len(bones[PATELLA].points) == 7494 and bones[PATELLA].closed,
                "incomplete R1 support geometry")
        cap = candidate_cap(xform(poses[0, PATELLA], bones[PATELLA].index.tri))
        saved = {m["id"]: m["cap"] for m in recipe["members"]}
        require(np.allclose(cap, xform(poses[0, PATELLA], np.asarray([saved[k] for k in
                            ("VM", "VI", "VL")])), atol=1.e-9, rtol=0), "search patch changed")
    return recipe, replay["frames"], three.decode(), bones


def selected_rows(frames, labels=LABELS):
    times = plan(frames)
    result = []
    for t in (*labels, 2.25, 2.5, 4.5):
        matches = [r for r in times if abs(r["t"]-t) <= .500001e-6]
        require(len(matches) == 1, "QA clock label not uniquely matched")
        result.append(matches[0])
    require(len(result) == 9 and len({r["t"] for r in result}) == 9 and
            result[4]["kind"] == "midpoint" and
            [r["phase"] for r in result[5:]] == ["hold"]*3+["return"],
            "QA hold or midpoint mismatch")
    return result


def signature(poses, frame, surfaces):
    h = hashlib.sha256(poses.tobytes())
    h.update(frame.tobytes())
    for p in surfaces:
        h.update(b"absent" if p is None else p.tobytes())
    return h.digest()


def check(recipe, frames, rows, three, bones, ids):
    # Only the translated combined VI receives a whole-surface audit.
    stream = emit(recipe, frames, rows, three, bones[PATELLA], ids)
    local = np.asarray(recipe["frame"], dtype=float).reshape(4, 4).T
    records, cache, identities = [], {}, []
    for row, poses, zones, raw, distal, _ in stream:
        frame = poses[FEMUR]@local
        layers = dict(VL=raw[0], VM=distal[1], VI=distal[2])
        before = signature(poses, frame, raw+distal)
        for k in (1, 2):
            if distal[k] is not None:
                require(raw[k][BAND].tobytes() == distal[k][BAND].tobytes()
                        and raw[k][-2:].tobytes() == distal[k][-2:].tobytes(),
                        "prior edit changed the VI window or caps")
        if before not in cache:
            result = propose(layers, zones.faces, bones, poses, frame, ids["VI"])
            p = result.pending
            if p is not None:
                require(p[MOVABLE.stop:].tobytes() == distal[2][MOVABLE.stop:].tobytes() and
                        p[:MOVABLE.start].tobytes() == distal[2][:MOVABLE.start].tobytes(),
                        "edited buffer escaped VI scope")
            require(signature(poses, frame, raw+distal) == before, "input mutation")
            cache[before] = (result.summary, None if p is None else sha(p.tobytes()))
        report, digest = cache[before]
        identities.append((before, digest))
        records.append(dict(seconds=row["t"], keyBelow=row["i"], kind=row["kind"],
                            phase=row["phase"], kneeDegrees=round(row["knee"], 4), **report))
    require(len(cache) == 6 and len(records) == len(rows) == 9 and identities[0] == identities[-1]
            and identities[5] == identities[6] == identities[7], "hold or return identity")
    blocked = any(r["disposition"] == "HIDDEN" for r in records)
    return dict(disposition="HIDDEN" if blocked else "SAMPLED_REVIEW_ONLY", visible=False,
                structure="VI", observations=records, distinctInputs=len(cache),
                sameInputsAtHoldAndReturn=True, fullCycleTested=False,
                provenance="UNKNOWN", attachment="UNKNOWN", activation=None, force=None)


def reconcile(report):
    unmatched = []
    for row, expected, pairs in zip(report["observations"][:6], QA_COUNTS, QA_PAIRS, strict=True):
        row["wholeVIReferenceOverFilter"] = expected
        row["bandReferenceVtkPairs"] = pairs
        if row.get("before", {}).get("overFilter") != expected:
            unmatched.append(row["seconds"])
    if unmatched:
        report.update(disposition="HIDDEN", unmatchedSeconds=unmatched,
                      reason="band does not account for QA whole-VI counts or input unresolved")
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("r1", type=Path)
    path = parser.parse_args(argv).r1
    try:
        recipe, frames, three, bones = original(path)
        result = reconcile(check(recipe, frames, selected_rows(frames), three, bones, FACE_IDS))
        result.update(base=BASE, original=R1, r1=R1_SHA, recipe=RECIPE, replay=B_REPLAY)
        print(json.dumps(result, sort_keys=True, allow_nan=False))
        return 3 if result["disposition"] == "HIDDEN" else 0
    except (ValueError, KeyError, TypeError, IndexError, ArithmeticError,
            np.linalg.LinAlgError, OSError, BadZipFile, subprocess.SubprocessError) as exc:
        reason = str(exc) if isinstance(exc, (GuardError, InputError)) else type(exc).__name__
        print(json.dumps(dict(disposition="BLOCKED", structure="VI", visible=False, reason=reason)))
        return 2


if __name__ == "__main__":
    sys.exit(main())
