"""Offline c05 standing witness. Targets enter only after the forward calculation."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile

import numpy as np
import scipy
from scipy.spatial.transform import Rotation

HERE = Path(__file__).resolve().parent
RECORD = HERE.parent / "engine-01-a-root-pelvis/seek2.pending.json"
RECORD_SHA = "394c7f3bfef534fee47b4a90d41e6730553bf491d74523153a4d40e6ac5bd8b2"
C05_ZIP = "c9816dfa919a3dffd022f50e900dceaae0d17e3b44b516fa79b94fb80781cea6"
C05_JS = "30f58b971346b3e755d990900dded15d4df61f61bd72b5264e603cb5664a5e35"
STANDING = "a4845bb3d170341ac4d3a3cf0751fb63640116fff6eabeb7ca0806ecf0271a8d"
SLOTS = (107, 127, 128)
PUBLIC = {
    "c05ShellBlob": ("squat-r5-frontal-c05.zip", 50_581_610),
    "r5LowerBlob": ("squat_frames_v5d_r5.json", 1_737_462),
    "r5PitchBlob": ("lumbopelvic_r5.json", 666_777),
    "lowerBlob": ("squat_frames_glideBs3par.json", 2_943_105),
    "lp2Blob": ("lumbopelvic_glideBs3par_lp2.json", 1_125_834),
    "parSourcesBlob": ("par_sources.json", 763),
    "parBindingBlob": ("par_binding.json", 441),
}


class Reject(Exception):
    pass


def need(ok, code):
    if not ok:
        raise Reject(code)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def canonical(obj, sort=False):
    return json.dumps(obj, sort_keys=sort, separators=(",", ":"), allow_nan=False).encode()


def read_file(path, size, label):
    need(path.is_file() and not path.is_symlink(), label + "-file")
    with path.open("rb") as stream:
        raw = stream.read(size + 1)
    need(len(raw) == size, label + "-size")
    return raw


def evidence():
    raw = RECORD.read_bytes()
    need(sha(raw) == RECORD_SHA, "evidence")
    return json.loads(raw)["evidence"]


def source(e, folder, key):
    filename, size = PUBLIC[key]
    oid = e[key]
    if folder is None:
        result = subprocess.run(
            ["git", "--no-lazy-fetch", "--no-replace-objects", "cat-file", "blob", oid],
            cwd=HERE, stdin=subprocess.DEVNULL, capture_output=True,
            env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
        need(result.returncode == 0, key + "-unavailable")
        raw = result.stdout
    else:
        raw = read_file(folder / filename, size, key)
    need(len(raw) == size and hashlib.sha1(b"blob %d\0" % size + raw).hexdigest() == oid,
         key + "-identity")
    return raw


def member(raw, zip_sha, count, name, script_sha):
    need(sha(raw) == zip_sha, "zip-identity")
    with ZipFile(io.BytesIO(raw)) as archive:
        names = archive.namelist()
        need(len(names) == len(set(names)) == count and name in names, "zip-members")
        need(archive.testzip() is None, "zip-crc")
        script = archive.read(name)
    prefix = b"window.CT_REPLAY = "
    need(sha(script) == script_sha and script.startswith(prefix) and script.endswith(b";\n"),
         "script-identity")
    return json.loads(script[len(prefix):-2])  # Inert payload only, no JS evaluation.


def table(data, e):
    meshes = data["meshes"]
    need(data["schema"] == "claude-v5d-ct-replay-v1" and
         len(meshes) == len({m["id"] for m in meshes}) == e["meshCount"] and
         sha(canonical(meshes, True)) == e["meshTableSha256"], "mesh-table")
    for i, group, body, side in [(107, "spine", "sacrum", None),
                                 (127, "pelvis", "pelvis", "L"), (128, "pelvis", "pelvis", "R")]:
        m = meshes[i]
        need(m["geometry"] == m["id"] and m["group"] == group and m["mirrorZ"] is False
             and json.loads(m["id"])[2:4] == [body, side], "mesh-slot")


def select(frame):
    rows = frame["matrices"]
    need(len(rows) == 160, "slot-count")
    selected = np.asarray([rows[i] for i in SLOTS], dtype=np.float64)
    need(selected.shape == (3, 16) and np.isfinite(selected).all(), "matrix-format")
    return selected.reshape(3, 4, 4).transpose(0, 2, 1)


def fingerprint(matrices):
    # Time, slot (107,127,128), columns, rows. IEEE 754 binary64 little endian.
    return sha(np.asarray(matrices.swapaxes(-1, -2), dtype="<f8").tobytes(order="C"))


def standing(e, folder):
    data = member(source(e, folder, "c05ShellBlob"), C05_ZIP, 19, "replay-data.js", C05_JS)
    table(data, e)
    frames = data["frames"]
    need(len(frames) == 337 and frames[0]["t"] == frames[0]["pelvisDropMm"] == 0, "c05-stance")
    original = select(frames[0])
    need(fingerprint(original) == STANDING, "standing-identity")
    original.flags.writeable = False
    return original


def midhip(frame):
    p = frame["pelvis"]
    return np.mean([p["hip_centre_right"], p["hip_centre_left"]], axis=0)


def tracks(e, folder):
    manifest = source(e, folder, "parSourcesBlob")
    m = json.loads(manifest)
    b = json.loads(source(e, folder, "parBindingBlob"))
    need(sha(manifest) == b["sourcesSha256"] and b["builder"] == e["builderCommit"] and
         b["generator"] == e["lowerCommit"] and m["keys"] == e["keyCount"] and
         m["lower"]["blob"] == e["lowerBlob"] and m["lp"]["blob"] == e["lp2Blob"], "par-binding")
    r5 = json.loads(source(e, folder, "r5LowerBlob"))["frames"][0]
    ref = json.loads(source(e, folder, "r5PitchBlob"))["rows"]["control_95_5"][0]
    need(r5["t"] == ref["t"] == 0, "r5-time")
    lower = source(e, folder, "lowerBlob")
    need(sha(lower) == e["lowerSha256"], "lower-checksum")
    legs = json.loads(lower)["frames"]
    lp = json.loads(source(e, folder, "lp2Blob"))["rows"]["candidate"]
    need(len(legs) == len(lp) == 571, "track-length")
    clock, movement = [], []
    for leg, row in zip(legs, lp, strict=True):
        t, phase, drop, hold = (leg.get(k) for k in ("t", "direction", "pelvis_drop_mm", "hold_until"))
        need((t, phase, drop, hold) == (row["t"], row["direction"], row["drop_mm"], row.get("hold_until")),
             "track-sync")
        key = dict(t=t, phase=phase, pelvisDropMm=drop)
        if hold is not None:
            key["holdUntil"] = hold
        clock.append(key)
        movement.append((midhip(leg), row["pelvis_pitch_deg"]))
    need(sha(canonical(clock)) == e["clockSha256"], "clock-identity")
    return (midhip(r5), ref["pelvis_pitch_deg"]), movement, clock, m, b


def changed(original, reference, sample):
    # The pinned builder uses this operation order, including the untranslated basis.
    h_ref, pitch_ref = reference
    h, pitch = sample
    r = Rotation.from_euler("z", pitch_ref - pitch, degrees=True).as_matrix()
    out = original.copy()
    for i, old in enumerate(original):
        out[i, :3, :3] = r @ old[:3, :3]
        out[i, :3, 3] = h + r @ (old[:3, 3] - h_ref)
    return out


def forward(original, reference, movement):
    result = np.stack([changed(original, reference, sample) for sample in movement])
    need(np.isfinite(result).all(), "forward-finite")
    result.flags.writeable = False
    return result


def origin_mm(a, b):
    return float(1000 * np.max(np.linalg.norm(a[..., :3, 3] - b[..., :3, 3], axis=-1)))


def controls(original, reference, movement, predicted):
    # Counterfactuals use the SAME authenticated standing transforms. Never read a target.
    h_ref, pitch_ref = reference
    h_first, pitch_first = movement[0]
    wrong_center = forward(original, (h_first, pitch_ref), movement)
    wrong_both = forward(original, (h_first, pitch_first), movement)
    doubled = np.stack([changed(pose, reference, sample)
                        for pose, sample in zip(predicted, movement, strict=True)])
    shifts = dict(parCenterMm=origin_mm(predicted, wrong_center),
                  parCenterPitchMm=origin_mm(predicted, wrong_both),
                  doubleMotionMm=origin_mm(predicted, doubled))
    distance = float(1000 * np.linalg.norm(h_first - h_ref))
    need(all(v > 0 for v in shifts.values()) and abs(shifts["parCenterMm"] - distance) < 1e-9,
         "insensitive-control")
    return dict(refVsParCenterMm=distance,
                refVsParPitchDeg=abs(pitch_ref - pitch_first), maxOriginShift=shifts)


def compare(predicted, target):
    need(target.shape == predicted.shape and np.isfinite(target).all(), "target-shape")
    return dict(status="MEASURED", keys=len(target), matrices=len(target)*len(SLOTS),
                equalMatrices=int(np.all(target == predicted, axis=(-2, -1)).sum()),
                maxAbs=float(np.max(np.abs(target - predicted))), maxOriginMm=origin_mm(target, predicted),
                targetSha256=fingerprint(target))


def target_rows(data, e):
    table(data, e)
    provenance = data["inputProvenance"]
    need(data["sourceCommit"] == provenance["shoulder"]["generator"] == e["lowerCommit"] and
         provenance["shoulder"]["builder"] == e["builderCommit"] and
         provenance["lower"]["blob"] == e["lowerBlob"] and provenance["lp"]["blob"] == e["lp2Blob"],
         "seek2-binding")
    frames = data["frames"]
    need(len(frames) == 571, "seek2-keys")
    fields = ("t", "phase", "pelvisDropMm", "holdUntil")
    clock = [{k: row[k] for k in fields if k in row} for row in frames]
    need(sha(canonical(clock)) == e["clockSha256"], "seek2-clock")
    return np.stack([select(row) for row in frames]), clock, provenance


def seek2(path, e):
    raw = read_file(path, 56_131_164, "seek2")
    data = member(raw, e["zipSha256"], 25, "shoulder-replay.js", e["replaySha256"])
    return target_rows(data, e)


def digests(poses):
    return {i: fingerprint(poses[:, j]) for j, i in enumerate(SLOTS)}


def target_only(path):
    # No source calculation and no comparison verdict in this mode.
    rows, _, _ = seek2(path, evidence())
    return 2, dict(status="TARGET_DIGEST_ONLY", keysHashed=len(rows),
                   matricesHashed=len(rows)*len(SLOTS), targetSha256=fingerprint(rows),
                   bySlotSha256=digests(rows), keysCompared=0, residuals=None)


def run(folder, target):
    e = evidence()
    original = standing(e, folder)
    reference, movement, clock, manifest, binding = tracks(e, folder)
    predicted = forward(original, reference, movement)
    report = dict(status="SOURCE_ONLY", c05ZipSha256=C05_ZIP, c05ReplaySha256=C05_JS,
                  standingSha256=fingerprint(original), meshTableSha256=e["meshTableSha256"],
                  sameStanding127and128=fingerprint(original[1]) == fingerprint(original[2]),
                  clockSha256=e["clockSha256"], keys=len(movement), matrices=len(movement)*len(SLOTS),
                  forwardSha256=fingerprint(predicted),
                  bySlotSha256=digests(predicted),
                  controls=controls(original, reference, movement, predicted),
                  B=dict(status="NOT_RUN", keys=0, matrices=0, maxAbs=None, maxOriginMm=None),
                  root="UNKNOWN", N128="UNKNOWN", parent19="UNKNOWN",
                  python=sys.version.split()[0], numpy=np.__version__, scipy=scipy.__version__)
    if target is None:
        return 2, report
    # The public prediction is complete and read-only before the first access to B.
    actual, stamps, prov = seek2(target, e)
    need(stamps == clock and prov["shoulder"] == binding and
         all(prov[k] == manifest[k] for k in ("lower", "lp", "ramp")), "seek2-provenance")
    result = compare(predicted, actual)
    report["B"] = result
    equal = result["equalMatrices"] == result["matrices"]
    report["status"] = "COEFFICIENTS_EQUAL" if equal else "COEFFICIENTS_DIFFER"
    return (0 if equal else 1), report


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Reject("arguments")


def main():
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--source-dir", type=Path, help="Flat public inputs, default local Git objects")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--seek2", type=Path, help="Compare with the original ZIP on the authorized QA host")
    group.add_argument("--hash-seek2", type=Path, help="Authorized host, original ZIP only, no source verdict")
    try:
        args = parser.parse_args()
        need(not (args.source_dir and args.hash_seek2), "arguments")
        code, report = target_only(args.hash_seek2) if args.hash_seek2 else run(args.source_dir, args.seek2)
        print(json.dumps(report, allow_nan=False, sort_keys=True))
        return code
    except Exception as exc:
        # No user paths, field values or tracebacks, even for malformed inputs.
        reason = str(exc) if isinstance(exc, Reject) else type(exc).__name__
        print(json.dumps(dict(status="REJECTED", reason=reason, B=dict(keys=0, matrices=0, maxAbs=None))))
        return 1


if __name__ == "__main__":
    sys.exit(main())
