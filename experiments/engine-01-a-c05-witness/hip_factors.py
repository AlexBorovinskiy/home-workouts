"""Offline right-femur orientation and CT placement at the 571 producer keys. No player registration."""
from dataclasses import dataclass
import json
from pathlib import Path
import re
import sys
from typing import Literal

import numpy as np
from numpy.typing import NDArray

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    import hip_source as hip
    from hip_source import arithmetic, binding, max_mm, need, sha, w
finally:
    sys.path.pop(0)

# #7934728471. The factors file has no timestamps, side, units or commit fields.
# Only the exact author-bound bytes may use the producer metadata below.
EXPORTER = "70f84f66a1ab79bb85091dcb34fa7ecf11e89fe6"
FACTORS_SHA = "7a9a2698406b9abe0274a46c4dd9bfa711efb93bee200932bcd70d9c95fb3df0"
LOWER_SHA = "faeaa581dd84ad8caebdfa7d514c1320e2cf4888076027dd8aaae10220191443"
PRODUCT = "STANCE @ W[k] @ Rf[k] (4x4, row-major here)"
FRAME = "symmetric world (data_sym): metres, +X anterior, +Y up, +Z right, pelvic plane z=0"
LAYOUT = ("4x4 local->world, column-major; right: donor-reference local buffers; "
          "left: buffers S*p (S=diag(1,1,-1), reversed winding), matrix S*M*S")
Array = NDArray[np.float64]


@dataclass(frozen=True, repr=False)
class ProducerFactors:
    """Only the three rotation blocks needed from claude-producer-factors/1."""
    stance: Array
    planted_w: Array
    knee_rf: Array
    frame_to_key: tuple[int, ...]


@dataclass(frozen=True, repr=False)
class World19:
    """Active right femur rotations in the symmetric world. No factor translations."""
    rotation: Array
    clock_sha256: str


@dataclass(frozen=True, repr=False)
class HipDriver:
    ref: hip.RightHip
    pelvis_world: Array
    offset_m: Array
    right_m: Array
    clock_sha256: str
    body: Literal["pelvis"] = "pelvis"  # donor body, never a slot ID
    side: Literal["r"] = "r"
    units: Literal["m"] = "m"


def _proper(r: Array) -> None:
    # Numerical checks from the producer verifier. Do not project to SO(3).
    need(np.isfinite(r).all() and np.max(np.abs(r.swapaxes(-1, -2) @ r - np.eye(3))) <= 1e-9
         and np.max(np.abs(np.linalg.det(r) - 1)) <= 1e-9, "factor-rotation")


def _block(rows: list) -> Array:
    need(type(rows) is list and len(rows) == 4 and
         all(type(row) is list and len(row) == 4 and all(type(x) in (int, float) for x in row)
             for row in rows), "factor-shape")
    a = np.asarray(rows, dtype=float)
    need(np.isfinite(a).all() and np.array_equal(a[3], [0, 0, 0, 1]), "factor-homogeneous")
    return a[:3, :3].copy()


def check_time(clock: list, expected: str) -> None:
    binding.check_clock(clock)
    need(sha(w.canonical(clock)) == expected, "time-identity")
    need(all(row["phase"] == ("descent" if i <= 285 else "ascent")
             for i, row in enumerate(clock)) and
         all(clock[570-i]["t"] == 4.5 - clock[i]["t"] for i in range(285)), "time-direction")


def decode(factors: dict) -> ProducerFactors:
    """Validate the row-major representation. Source identity is checked before parsing on disk."""
    need(type(factors) is dict and set(factors) == {"schema", "femur_world", "STANCE", "keys", "frame_to_key"}
         and factors["schema"] == "claude-producer-factors/1" and factors["femur_world"] == PRODUCT,
         "factor-contract")
    keys, index = factors["keys"], factors["frame_to_key"]
    need(type(keys) is list and len(keys) == 286 and
         all(type(k) is dict and set(k) == {"W", "Rf"} for k in keys), "factor-keys")
    need(type(index) is list and len(index) == 571 and
         all(type(k) is int and k == min(i, 570-i) for i, k in enumerate(index)), "factor-map")
    stance = _block(factors["STANCE"])
    planted = np.stack([_block(k["W"]) for k in keys])
    knee_rf = np.stack([_block(k["Rf"]) for k in keys])
    for r in (stance, planted, knee_rf):
        _proper(r)
        r.flags.writeable = False
    return ProducerFactors(stance, planted, knee_rf, tuple(index))


def restore(factors: ProducerFactors, clock: list, clock_sha: str) -> World19:
    """export_frames.py:41–48,66–71,83–85. No pose row, hip or pelvis input."""
    check_time(clock, clock_sha)
    # Rf rotates about the knee in the lower chain. It has no pelvis-relative meaning.
    keys = factors.stance @ factors.planted_w @ factors.knee_rf
    world = keys[list(factors.frame_to_key)]
    _proper(world)
    world.flags.writeable = False
    return World19(world, clock_sha)


def predict(world: World19, driver: HipDriver) -> Array:
    """Use the existing CT placement once. The pelvis must not rotate the world orientation again."""
    need((driver.body, driver.side, driver.units) == ("pelvis", "r", "m"), "ct-driver-frame")
    need(driver.clock_sha256 == world.clock_sha256, "ct-driver-clock")
    need(world.rotation.shape == (571, 3, 3) and driver.pelvis_world.shape == (571, 4, 4)
         and driver.offset_m.shape == driver.right_m.shape == (571, 3), "ct-driver-length")
    ref = driver.ref
    arithmetic((driver.pelvis_world @ ref.pelvis_local)[:, :3] + driver.offset_m, driver.right_m,
               "ct-parent-pivot")
    poses = hip._predict(ref, driver.pelvis_world, driver.offset_m, world.rotation)
    arithmetic(poses[:, :3, :3], world.rotation, "ct-double-rotation")
    arithmetic((poses @ ref.baked_femur_local)[:, :3], driver.right_m, "ct-child-pivot")
    poses.flags.writeable = False
    return poses


def compare(world: World19, poses: Array, target_columns: list, clock: list) -> dict:
    """Consume a held-out column-major track only after all predictions are ready."""
    check_time(clock, world.clock_sha256)
    values = np.asarray(target_columns, dtype=float)
    need(values.shape == (571, 16) and np.isfinite(values).all(), "target-shape")
    target = values.reshape(571, 4, 4).transpose(0, 2, 1)
    need(np.all(target[:, 3, :] == [0, 0, 0, 1]), "target-columns")
    rot = target[:, :3, :3]
    error = arithmetic(world.rotation, rot, "world-orientation")
    origin = arithmetic(poses[:, :3, 3], target[:, :3, 3], "ct-translation")
    return dict(keys=571, coefficients=5139, rotationMaxAbs=error,
                bottomRotationMaxAbs=float(np.max(np.abs(rot[285] - world.rotation[285]))),
                returnRotationMaxAbs=float(np.max(np.abs(rot[-1] - world.rotation[-1]))),
                ctTranslationMaxAbsM=origin, ctOriginMaxMm=max_mm(poses[:, :3, 3] - target[:, :3, 3]))


def _clock(rows: list, drop: str) -> list:
    clock = []
    for row in rows:
        key = dict(t=row["t"], phase=row["direction"], pelvisDropMm=row[drop])
        if "hold_until" in row:
            key["holdUntil"] = row["hold_until"]
        clock.append(key)
    return clock


def _lp2(pins, e):
    trace = pins["femur19Trace"]
    need(trace["mesh"] == dict(id="femur-r", group="femur", geometry="femur", mirrorZ=False)
         and trace["motionField"] == "frames[k].bones_right.femur"
         and pins["units"] == "m" and e["units"] == "m,deg,s"
         and e["matrixLayout"] == "column-major", "source-frame")
    raw = w.source(e, None, "parSourcesBlob")
    sources = binding.parse(raw)
    version = binding.parse(w.source(e, None, "parBindingBlob"))
    need(sha(raw) == version["sourcesSha256"] and version["builder"] == e["builderCommit"]
         and version["generator"] == trace["producer"] == e["lowerCommit"]
         and sources["keys"] == e["keyCount"] == 571 and e["lowerSha256"] == LOWER_SHA
         and all(sources[name]["blob"] == e[key+"Blob"] and sources[name]["commit"] == e[key+"Origin"]
                 for name, key in (("lower", "lower"), ("lp", "lp2"))), "source-binding")
    lp = binding.parse(w.source(e, None, "lp2Blob"))
    need(lp["schema"] == "claude-lumbopelvic/1" and
         lp["frame"] == ("symmetric world (data_sym): metres, +X anterior, +Y up; pitch + = forward; "
                         "pelvis rotates about the bilateral hip axis") and
         lp["source"]["frames"] == "results/squat_frames_glideBs3par.json", "lp2-contract")
    rows = lp["rows"]["candidate"]
    clock = _clock(rows, "drop_mm")
    check_time(clock, e["clockSha256"])
    return rows, clock


def _centres(raw: bytes) -> tuple[Array, Array]:
    # Both inputs and the public comparator live in ONE immutable JSON blob. Project just
    # the two adjacent centre fields. Never decode bones_right here or use its translation.
    need(sha(raw) == LOWER_SHA, "lower-identity")
    fields = re.findall(rb'"pelvis": \{"hip_centre_right": (\[[^\[\]]{1,128}\]), '
                        rb'"hip_centre_left": (\[[^\[\]]{1,128}\])', raw)
    need(len(fields) == 571, "centre-count")
    pair = np.asarray([[binding.parse(v) for v in row] for row in fields], dtype=float)
    need(pair.shape == (571, 2, 3) and np.isfinite(pair).all() and np.all(pair[:, 0, 2] > 0)
         and np.array_equal(pair[:, 0] * [1, 1, -1], pair[:, 1]), "centre-side")
    return pair[:, 0], pair.mean(axis=1)


def _ct_driver(e, lp: list) -> HipDriver:
    check_time(_clock(lp, "drop_mm"), e["clockSha256"])
    ref = hip.read_right_hip()
    align, body, right_ref = hip._standing(ref, e)
    leg = binding.parse(w.source(e, None, "r5LowerBlob"))["frames"][0]
    pitch = binding.parse(w.source(e, None, "r5PitchBlob"))["rows"]["control_95_5"][0]
    need(leg["t"] == pitch["t"] == 0, "r5-time")
    reference = w.midhip(leg), pitch["pelvis_pitch_deg"]
    right, mid = _centres(w.source(e, None, "lowerBlob"))
    motion = [(point, row["pelvis_pitch_deg"]) for point, row in zip(mid, lp, strict=True)]
    change, delta = hip.pelvis_transport(reference, motion, right_ref, right)
    parent = change @ align @ body @ ref.pelvis_to_donor
    # Pivot closure alone cannot detect a rotation about the correct hip centre.
    # Check the full archived basis under the source LP2 pitch, independently of placement.
    base = (align @ body @ ref.pelvis_to_donor)[:3, :3]
    angle = np.radians([pitch["pelvis_pitch_deg"] - row["pelvis_pitch_deg"] for row in lp])[:, None]
    c, s = np.cos(angle), np.sin(angle)
    expected = np.broadcast_to(base, (len(lp), 3, 3)).copy()
    expected[:, 0] = c * base[0] - s * base[1]
    expected[:, 1] = s * base[0] + c * base[1]
    arithmetic(parent[:, :3, :3], expected, "ct-parent-basis")
    return HipDriver(ref, parent, delta, right, e["clockSha256"])


def _lower_target(e):
    data = binding.parse(w.source(e, None, "lowerBlob"))
    schema = data["schema"]
    need(schema["name"] == "claude-squat-frames/1" and schema["revision"] == 7
         and schema["frame"] == FRAME and schema["matrices"] == LAYOUT and schema["timing_mode"] == "path"
         and data["mechanism"]["commit_source"] == "results/squat_v5_A-24_p10_soft_par_tx2.json"
         and data["timing"] == dict(T_DOWN=2., T_HOLD=.5, T_UP=2.), "lower-contract")
    clock = _clock(data["frames"], "pelvis_drop_mm")
    columns = [f["bones_right"]["femur"] for f in data["frames"]]
    need(sha(np.asarray(columns, dtype="<f8").tobytes()) == hip.LOWER_FEMUR, "lower-femur")
    return columns, clock


def _slot19(data, pins, e):
    _, clock, _ = w.target_rows(data, e)
    need(data["meshes"][19] == pins["femur19Trace"]["mesh"], "seek2-femur")
    return [f["matrices"][19] for f in data["frames"]], clock


def _seek2_target(path: Path, pins, e):
    raw = w.read_file(path, 56_131_164, "seek2")
    data = w.member(raw, e["zipSha256"], 25, "shoulder-replay.js", e["replaySha256"])
    return _slot19(data, pins, e)


def _read_factors(path: Path) -> ProducerFactors:
    raw = binding.read(path, 1 << 20, "factors")
    need(sha(raw) == FACTORS_SHA, "factor-identity")
    return decode(binding.parse(raw))


def audit(path: Path, seek2: Path | None) -> dict:
    factors = _read_factors(path)
    pins, e = binding.pins()
    lp, clock = _lp2(pins, e)
    world = restore(factors, clock, e["clockSha256"])
    driver = _ct_driver(e, lp)
    poses = predict(world, driver)
    lower = compare(world, poses, *_lower_target(e))
    b = compare(world, poses, *_seek2_target(seek2, pins, e)) if seek2 is not None else None
    return dict(scope="offline-right-19-producer-ct", exporter=EXPORTER, factorsSha256=FACTORS_SHA,
                factorKeys=286, lowerCommit=e["lowerCommit"], lowerSha256=LOWER_SHA,
                lp2Commit=e["lp2Origin"], seek2Commit=e["seek2Commit"] if b else None,
                ctSha256=driver.ref.source_sha256, clockSha256=world.clock_sha256, lower=lower,
                seek2=b, BKeys=571 if b else 0)


def main(argv=None):
    parser = w.Parser(description=__doc__, allow_abbrev=False)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--factors", type=Path, help="exact local author export, authorized QA machine only")
    group.add_argument("--synthetic", action="store_true", help="procedural quaternion control, no external inputs")
    parser.add_argument("--seek2", type=Path, help="also compare the authorized original B locally")
    try:
        args = parser.parse_args(argv)
        if args.synthetic:
            need(args.seek2 is None, "arguments")
            sys.path.insert(0, str(Path(__file__).resolve().parent))
            try:
                from synthetic_hip import example
            finally:
                sys.path.pop(0)
            factors, clock, driver, target = example(HipDriver)
            world = restore(decode(factors), clock, driver.clock_sha256)
            result = dict(scope="synthetic-only", factorKeys=286, BKeys=0,
                          synthetic=compare(world, predict(world, driver), target, clock))
        else:
            result = audit(args.factors, args.seek2)
        result.update(status="MEASURED", rotationSource="STANCE @ W @ Rf", side="r", slot=19,
                      root="UNKNOWN", N128="UNKNOWN", parent19="UNKNOWN", anatomicalFrame="UNKNOWN",
                      registeredFK=0, interpolatedSamples=0, verdict=None)
        print(json.dumps(result, sort_keys=True, allow_nan=False))
        return 0
    except Exception as exc:
        reason = str(exc) if isinstance(exc, (w.Reject, binding.Reject)) else type(exc).__name__
        print(json.dumps(dict(status="REJECTED", reason=reason, verdict=None)))
        return 1


if __name__ == "__main__":
    sys.exit(main())
