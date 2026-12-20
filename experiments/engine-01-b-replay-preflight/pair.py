"""Authorized offline QA only. One externally anchored knee pair, stored keys only."""

import hashlib
import io
import json
import math
import os
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
HELPER = "1e5a418eed2f7c53b5243f2ae60405f2f3d01b106e4dc928facb3023519aa15f"
try:
    helper = HERE / "check.py"
    if helper.is_symlink() or hashlib.sha256(helper.read_bytes()).hexdigest() != HELPER:
        raise ValueError
    sys.path.insert(0, str(HERE))  # local preflight under -I
    try:
        from check import (B_REPLAY, BINDING, CLOCK, DELIVERY, GENERATOR, ROUTE, SOURCES,
                           Blocked, need, pinned)
    finally:
        sys.path.pop(0)
except (OSError, ValueError, ImportError):
    print(json.dumps(dict(status="BLOCKED", stage="source", reason="helper", residuals=None)))
    sys.exit(2)

ENGINE = "63a1954bfad0e5ec25b329adfa90b109fb534c81"
CORE = {
    "motion-core/kinematics.mjs": "dd2dda8b1eb87845e62da51f12c8cd6641ab89f1",
    "opensim-lab/vendor/three-anatomy.mjs": "3cc2b08ed261151ec37287d03dfa86e3433cc74c",
}
ANALYSIS = "experiments/ankle-recalibration/analysis"
# Source pins only. Do not import code from the supplied trees.
CODE = {
    "common.py": "5892df5faa01953a71cd095001b9e0f39e477bd5",
    "clinical.py": "705bb5a76bd643f0ca7323752f39e1b1f9ef817b",
    "sweep.py": "9f85ab84b05a8d8439635bd53a2ea0fb62a9f624",
    "fitaxis.py": "9bcbf6da90fbe38a529fe55e4e31c178d9163099",
    "fast.py": "517487488f18f2e93bd9099dedeceeb7611728bb",
    "family.py": "d830dd9ab9fa0e93eb217a5f62fba85a5ae5c935",
    "final.py": "2a65f0aa131f1033630eadc3ab39fc79ef421414",
    "stance.py": "4c9c85a3dd0886266964ba3a6bcb71f1f1db0699",
    "chain.py": "aff7d71ed6fa2b8b80bf26b364e61d71abb50b04",
    "chain3.py": "a2946b90824925d0d6cd4200c3b3fba4420dc242",
    "chain4.py": "00136fe08641f8d8b2b728a52f201e7761ce26fc",
    "squat_sym.py": "b192f1e5b5b8a3f149ee44a0cc259aaa3ac184e1",
    "export_frames.py": "6566ee19bbfb47eb231e8e2be33b70fcaeda1df6",
    "retime_frames.py": "d94956ac6885f0d0ee76e341a970eac09af43e92",
    "prepare_data.py": "f66c989912401ec342cca91560ab35cc3b906083",
    "build_sym.py": "d84b4cff7dd69a7b846a441f20508f4c5160881e",
}
LOWER = "643b9b0ca99fe01cfcf00577054637bb0aa9ea2f"
ARCHIVE = "989b902c38ae54068daf6f3a9fe6e9b2b6b770f5a2c3c47391a8ef7b12086222"
TABLE = "41d7784059b522a1b600914099927cf0fe3c15ab2918a87b6e7cfd73451c01c8"
# Original track and raw right-side float32 bytes from 89238d8.../source.json.
TRACK = "3ad867c883b9e204d2612fe5b0e8061a47fc35e32deb63e060b43b9acf30e6fa"
TIBIA = "cd6de060469c62fd8e71b2f5a04a543f43a6f2bb9a2c3af929a96e0d2bee2d4d"
KNEE = "7fcacc9b0aaebb137390912db7d271d368662bdd2ac13ab1d29abe5ecab42406"
KEYS = 571


def sha(data):
    return hashlib.sha256(data).hexdigest()


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def bounded(path, limit, label):
    need(path.is_file() and not path.is_symlink(), label + "-file")
    with path.open("rb") as stream:
        raw = stream.read(limit + 1)
    need(0 < len(raw) <= limit, label + "-size")
    return raw


def source_pins(generator, delivery):
    for name, oid in CORE.items():
        pinned(ROOT / name, oid, "engine-" + name)
    for name, oid in CODE.items():
        pinned(generator / ANALYSIS / name, oid, "producer-" + name)
    for name in ("par_coupled", "par_seek_camera", "par_seek_batch"):
        path = "shoulder/" + name + ".py"
        pinned(delivery / path, ROUTE[path], "delivery-" + name)
    manifest = json.loads(pinned(delivery / "shoulder/par_sources.json", SOURCES, "sources"))
    binding = json.loads(pinned(delivery / "shoulder/par_binding.json", BINDING, "binding"))
    need(binding["sourcesSha256"] == SOURCES and binding["generator"] == GENERATOR
         and manifest["lower"]["blob"] == LOWER and manifest["keys"] == KEYS, "binding")
    return manifest, binding


def unique_fields(pairs):
    result = {}
    for key, value in pairs:
        need(key not in result, "duplicate-data-sym-field")
        result[key] = value
    return result


def donor_tibia(track_path, data_sym):
    # build_sym.py removes embedded positions and replaces the left side only.
    original = json.loads(pinned(track_path, TRACK, "atlas-track"))["sides"]["r"]
    raw = bounded(data_sym / "atlas-data.json", 4_000_000, "data-sym-atlas")
    right = json.loads(raw, object_pairs_hook=unique_fields)["sides"]["r"]
    need(canonical(right) == canonical(original), "changed-right-atlas")
    mesh = right["meshes"][0]
    need(mesh["name"] == "TIBIA" and mesh["id"] == "TIBIA_RIGHT.stl"
         and mesh["positionsSha256"] == TIBIA, "right-atlas-order")
    # common.atlas_frame('r', 'ankle', 0) -> Joint.A0 -> Leg.A0, slot zero.
    zeros = [f for f in right["motions"]["ankle"]["frames"] if abs(f["angle"]) < 1e-9]
    need(len(zeros) == 1 and zeros[0]["angle"] == 0, "donor-zero-count")
    bind = zeros[0]["matrices"][0]
    need(len(bind) == 16 and all(math.isfinite(x) for x in bind), "donor-zero-shape")
    return bind, mesh["triangles"] * 3


def axial_direction(np, data_sym, count):
    # Verify original ordering and multiplicity before clinical.tibia_axis_local.
    data = bounded(data_sym / "tibia_r.npy", count * 12 + 4096, "right-tibia")
    stream = io.BytesIO(data)
    fmt = np.lib.format
    readers = {(1, 0): fmt.read_array_header_1_0, (2, 0): fmt.read_array_header_2_0}
    version = fmt.read_magic(stream)
    need(version in readers, "right-tibia-header")
    shape, fortran, dtype = readers[version](stream)
    raw = stream.read()
    need(shape == (count, 3) and not fortran and dtype.str == "<f4"
         and len(raw) == count * 12 and sha(raw) == TIBIA, "right-tibia-buffer")
    points = np.frombuffer(raw, dtype="<f4").reshape(shape).astype(float)
    y = points[:, 1]
    proximal = points[y > y.max() - 0.03].mean(axis=0)
    distal = points[y < y.min() + 0.03].mean(axis=0)
    # squat_sym.state2 calls tib_dir with identity, independent of A0 and stance.
    return proximal - distal


def knee_deltas(np, data_sym, count, angles):
    # Only angles and authenticated donor inputs enter this function.
    report = bounded(data_sym / "ct-knee.json", 8_000_000, "ct-knee")
    need(sha(report) == KNEE, "ct-knee-identity")
    knee = json.loads(report)["sides"]["r"]
    center = np.asarray(knee["centerM"], dtype=float)
    need(center.shape == (3,) and np.isfinite(center).all(), "knee-center")

    def unit(v):
        length = np.linalg.norm(v)
        need(v.shape == (3,) and np.isfinite(length) and length > 0, "axis")
        return v / length

    def rotation(axis, deg):
        # sweep.rot_about: degrees, active, right-handed, fixed pivot in metres.
        x, y, z = unit(axis)
        skew = np.array([[0., -z, y], [z, 0., -x], [-y, x, 0.]])
        radians = np.radians(deg)
        r = np.eye(3) + np.sin(radians) * skew + (1 - np.cos(radians)) * skew @ skew
        move = np.eye(4)
        move[:3, :3] = r
        move[:3, 3] = center - r @ center
        return move

    ka = unit(np.asarray(knee["axis"], dtype=float))
    tib_dir = unit(axial_direction(np, data_sym, count))
    tax = unit(tib_dir)  # preserve the producer's second normalization in state2
    deltas = []
    for flex, twist in angles:
        rf = rotation(tax, twist) @ rotation(ka, -flex)
        deltas.append(np.linalg.inv(rf).T.ravel().tolist())
    return deltas


def angle_track(generator, manifest):
    raw = pinned(generator / manifest["lower"]["path"], LOWER, "par-lower")
    data = json.loads(raw)
    need(data["schema"]["name"] == "claude-squat-frames/1"
         and data["schema"]["timing_mode"] == "path"
         and len(data["frames"]) == KEYS, "par-format")
    angles, clock = [], []
    for row in data["frames"]:
        joints = row["joints"]
        sample = (joints["knee_flex_deg"], joints["tibial_rotation_deg"])
        need(all(type(x) in (float, int) and math.isfinite(x) for x in sample), "par-angles")
        angles.append(sample)
        key = dict(t=row["t"], phase=row["direction"], pelvisDropMm=row["pelvis_drop_mm"])
        if row.get("hold_until") is not None:
            key["holdUntil"] = row["hold_until"]
        clock.append(key)
    need(sha(json.dumps(clock, separators=(",", ":"), allow_nan=False).encode()) == CLOCK,
         "par-clock")
    return angles, clock


def seek2_pair(path, manifest, binding, clock, angles):
    raw = bounded(path, 56_131_164, "seek2")
    need(len(raw) == 56_131_164 and sha(raw) == ARCHIVE, "seek2-identity")
    with ZipFile(io.BytesIO(raw)) as archive:
        need(len(archive.namelist()) == len(set(archive.namelist())) == 25
             and archive.testzip() is None, "seek2-members")
        script = archive.read("shoulder-replay.js")
    prefix = b"window.CT_REPLAY = "
    need(sha(script) == B_REPLAY and script.startswith(prefix) and script.endswith(b";\n"),
         "seek2-B-identity")
    data = json.loads(script[len(prefix):-2])  # inert JSON, never run JS from a replay
    provenance = data["inputProvenance"]
    need(data["schema"] == "claude-v5d-ct-replay-v1" and data["sourceCommit"] == GENERATOR
         and provenance["shoulder"] == binding
         and all(provenance[k] == manifest[k] for k in ("lower", "lp", "ramp")), "B-binding")
    meshes = data["meshes"]
    need(len(meshes) == len({m["id"] for m in meshes}) == 160
         and sha(canonical(meshes)) == TABLE, "B-table")
    for i, bone in ((19, "femur"), (0, "tibia")):
        mesh = meshes[i]
        need(mesh["id"] == bone + "-r" and mesh["geometry"] == bone
             and mesh["mirrorZ"] is False, "B-slot")
    fields = ("t", "phase", "pelvisDropMm", "holdUntil")
    rows = data["frames"]
    need(len(rows) == KEYS, "B-key-count")
    anchors, targets = [], []
    for row, key, (flex, _) in zip(rows, clock, angles, strict=True):
        need({k: row[k] for k in fields if k in row} == key and row["kneeFlexDeg"] == flex,
             "B-key-registration")
        matrices = row["matrices"]
        need(len(matrices) == 160, "B-slots")
        anchors.append(matrices[19])
        targets.append(matrices[0])
    return anchors, targets


# Only this constant program runs in Node. The private payload goes through stdin.
# The target never enters bindRig, composeMatrixPose, or the calculation of Rf.
DRIVER = r"""
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {bindRig, composeMatrixPose} from './motion-core/kinematics.mjs';
import {Matrix4} from './opensim-lab/vendor/three-anatomy.mjs';

const {bind, anchors, deltas, targets} = JSON.parse(readFileSync(0, 'utf8'));
const parent = 'femur-r', child = 'tibia-r';
const valid = m => Array.isArray(m) && m.length === 16 && m.every(Number.isFinite);
for (const track of [anchors, deltas, targets]) {
  assert(track.length === 571 && track.every(valid));
}
assert(valid(bind));
// First node is an external boundary for this two-link invocation only.
const rig = bindRig([
  {id:parent, restWorld:new Matrix4().toArray()},
  {id:child, parentId:parent, restWorld:bind}
]);
assert(rig.joints.size === 0 && rig.byId.size === 2);
assert(rig.byId.get(child).parent === rig.byId.get(parent));
assert(rig.byId.get(child).bind.elements.every((x, i) => x === bind[i]));

function stats() {
  return {maxAbs:-1, worstKey:-1, maxTranslationM:-1, worstTranslationKey:-1};
}
function compare(result, actual, expected, key) {
  assert(valid(actual));
  const residual = actual.map((x, j) => Math.abs(x - expected[j]));
  const max = Math.max(...residual);
  const metres = Math.hypot(...residual.slice(12, 15));
  assert(Number.isFinite(max) && Number.isFinite(metres));
  if (max > result.maxAbs) {
    result.maxAbs = max;
    result.worstKey = key;
  }
  if (metres > result.maxTranslationM) {
    result.maxTranslationM = metres;
    result.worstTranslationKey = key;
  }
}

const anchor = stats(), prediction = stats();
for (let k = 0; k < 571; k++) {
  const sources = [[parent, anchors[k]], [child, deltas[k]]];
  assert(sources.length === rig.byId.size && sources.every(([id, m], i) =>
    id === [parent, child][i] && rig.byId.has(id) && valid(m)));
  const pose = composeMatrixPose(rig, new Map(sources));
  assert(pose.status === 'solved' && pose.world.size === 2);
  compare(anchor, pose.world.get(parent).elements, anchors[k], k);
  compare(prediction, pose.world.get(child).elements, targets[k], k);
}
assert(anchor.maxAbs === 0);
process.stdout.write(JSON.stringify({anchor, prediction}));
"""


def compose(bind, deltas, anchors, targets):
    payload = dict(bind=bind, deltas=deltas, anchors=anchors, targets=targets)
    child = subprocess.run(["node", "--input-type=module", "-e", DRIVER], cwd=ROOT,
                           env={"PATH": os.environ["PATH"]}, input=canonical(payload),
                           stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=60)
    need(child.returncode == 0, "engine-composition")
    report = json.loads(child.stdout)
    need(set(report) == {"anchor", "prediction"}, "engine-output")
    for stats in report.values():
        need(set(stats) == {"maxAbs", "worstKey", "maxTranslationM", "worstTranslationKey"},
             "engine-fields")
        for key in ("maxAbs", "maxTranslationM"):
            need(type(stats[key]) in (float, int) and math.isfinite(stats[key])
                 and stats[key] >= 0, "engine-residual")
        for key in ("worstKey", "worstTranslationKey"):
            need(type(stats[key]) is int and 0 <= stats[key] < KEYS, "engine-index")
    return report


def main(argv):
    if len(argv) != 5:
        print("usage: pair.py PRODUCER DELIVERY ATLAS_TRACK DATA_SYM SEEK2_ZIP", file=sys.stderr)
        return 2
    stage = "source"
    try:
        generator, delivery, track, data_sym, archive = map(Path, argv)
        manifest, binding = source_pins(generator, delivery)
        stage = "par-angles"
        angles, clock = angle_track(generator, manifest)
        stage = "donor-zero"
        bind, count = donor_tibia(track, data_sym)
        stage = "numpy"
        import numpy as np
        stage = "donor-axes"
        with np.errstate(all="raise"):
            deltas = knee_deltas(np, data_sym, count, angles)
        stage = "seek2-B"
        anchors, targets = seek2_pair(archive, manifest, binding, clock, angles)
        stage = "engine"
        report = compose(bind, deltas, anchors, targets)
    except Exception as error:
        # No tracebacks, pathnames, inputs or partial results on failure.
        reason = str(error) if isinstance(error, Blocked) else "missing-or-invalid-input"
        print(json.dumps(dict(status="BLOCKED", stage=stage, reason=reason, residuals=None)))
        return 2
    print(json.dumps(dict(status="MEASURED", scope="external-19-to-0", verdict=None,
                          method="inverse-Rf-from-donor-and-angles", parentOfFemur=None,
                          generator=GENERATOR, lowerBlob=LOWER, delivery=DELIVERY,
                          archiveSha256=ARCHIVE, replaySha256=B_REPLAY,
                          engine=ENGINE, authorComment=7896611407,
                          atlasTrackSha256=TRACK, kneeReportSha256=KNEE,
                          tibiaPositionsSha256=TIBIA, clockSha256=CLOCK,
                          keys=KEYS, coefficientsPerLink=KEYS * 16, residuals=report),
                     indent=2, allow_nan=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
