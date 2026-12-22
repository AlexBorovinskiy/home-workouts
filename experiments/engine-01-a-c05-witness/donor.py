"""Recover the upstream CT reference only. No seek2 input, model promotion or file export."""
import base64
from dataclasses import dataclass
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile

import numpy as np
from scipy.spatial.transform import Rotation

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "engine-01-a-buffer-binding")]
try:
    import binding
    import witness as w
    from witness import need, sha
finally:
    del sys.path[:2]

# All are public Git blobs. Reads cannot trigger partial-clone downloads.
HIP = "a88327a5f35b842a85da965fc10cbfc29739636e"
R3 = "b1197065725d637c0f22ea16a3428d5e6098ed10"
AXIAL = "5340da57e39fb939b08fafeba86af2205f2d4530"
BILATERAL = "e7ba047ef3eb1156ba4c7895b6058cb3a21398e9"
SOFT = "ba37ad9bb75b010f449e83b629d151f75909e026"
LUMBAR = "562d474923f4fda61773e7ae42e991f55c50f20c"
SYM = "0f9949155f45655284edbd31d232cb93b840be0d"
TOPOLOGY = "47ff56cf580752b3b8274b20da50673d1855577b"
SEQUENCES = "ce6b7defb2ae9ef581fbd141cfa101fc4a766418"
WELD = "72aeec14911a013a7b2872cc6063efc1364b7765"
L5S1 = "L5_S1_IVDjnt"


@dataclass(frozen=True, repr=False)
class Donor:
    """Metres. NumPy matrices act on homogeneous columns. No seek2 parent IDs."""
    sequence: str
    edges: tuple
    sacrum_body: np.ndarray
    pelvis_mesh: np.ndarray
    femur_ct_mesh: np.ndarray  # Before baking, never applied to r3's world-space femur.
    hip_in_pelvis: np.ndarray
    hip_in_baked_femur: np.ndarray
    l5s1_in_sacrum: np.ndarray

    def __post_init__(self):
        for value in vars(self).values():
            if isinstance(value, np.ndarray):
                value.flags.writeable = False


def blob(oid, digest=None):
    result = subprocess.run(["git", "--no-lazy-fetch", "--no-replace-objects", "cat-file", "blob", oid],
                            cwd=HERE, capture_output=True, stdin=subprocess.DEVNULL)
    need(result.returncode == 0, "missing-" + oid)
    raw = result.stdout
    need(hashlib.sha1(b"blob %d\0" % len(raw) + raw).hexdigest() == oid
         and (digest is None or sha(raw) == digest), "source-" + oid)
    return raw


def record(oid, name, digest):
    with ZipFile(io.BytesIO(blob(oid))) as z:
        need(z.namelist().count(name) == 1, "member")
        raw = z.read(name)
    need(sha(raw) == digest, "member-sha")
    return binding.parse(raw)


def mat(values):
    return np.asarray(values, dtype=float).reshape(4, 4).T


def max_mm(v):
    return float(1000 * np.linalg.norm(v[..., :3], axis=-1).max())


def arithmetic(a, b, code):
    # Numerical reproduction only, never a joint/seating tolerance.
    err = float(np.max(np.abs(a - b)))
    need(err < 1e-12, code)
    return err


def native_frames(top, seq, weld, name):
    joints = [j for j in top["joints"] if j["source"] not in ("right", "left")]
    edges = tuple((j["joint"], j["parent"], j["child"]) for j in joints
                  if j["parent"] == "ground" or j["child"] in ("sacrum", "pelvis", "femur_r"))
    need(edges == (("ground_sacrum", "ground", "sacrum"), ("pelvis_sacrum", "sacrum", "pelvis"),
                   ("hip_r", "pelvis", "femur_r")), "donor-tree")
    # Explicit registration selected by ctRegister / rigBuild and the isolated hip report.
    seq_ref, = [s for s in seq["sequences"] if s["id"] == name]
    frame = seq_ref["frames"][0]
    need(name == "pronation" and frame["u"] == 0 and weld["anatomicallyValidated"] is False, "reference")
    bodies = {}
    for body in ("sacrum", "pelvis", "femur_r", "lumbar5"):
        i = seq["bodyNames"].index(body)
        t = bodies[body] = np.eye(4)
        t[:3, :3], t[:3, 3] = frame["rotations"][i], frame["bodies"][i]
    # fit_pelvis_block.py:46-55 and sample_sequences.py:15-20. Keep serialized precision.
    mount = np.eye(4)
    fit = weld["surfaceFit"]
    mount[:3, :3], mount[:3, 3] = fit["rotation"], fit["translationM"]
    posed = bodies["sacrum"] @ mount
    need(np.array_equal(np.round(posed[:3, :3], 7), bodies["pelvis"][:3, :3])
         and np.array_equal(np.round(posed[:3, 3], 6), bodies["pelvis"][:3, 3]), "sacrum-weld")
    return bodies, edges, np.r_[frame["points"][seq["jointNames"].index("hip_r")], 1.]


def surface_center(points, body, upper):
    # f8d9cd8: ankle-qa-ct.html ctPoints, rigSurface, rigRegion and rigAnchor (lumbar branch).
    sample = points[::max(1, (len(points) + 1099) // 1100)]
    world = sample @ body[:3, :3].T + body[:3, 3]
    front = world[world[:, 0] >= world[:, 0].max() - .42 * np.ptp(world[:, 0])]
    y = front[:, 1]
    region = front[y >= y.max() - .25 * np.ptp(y)] if upper else front[y <= y.min() + .25 * np.ptp(y)]
    return (region.min(axis=0) + region.max(axis=0)) / 2


def points(entry, pin):
    binding.check_buffer(entry, pin)
    return np.frombuffer(base64.b64decode(entry["positionsF32LE"]), dtype="<f4").reshape(-1, 3).astype(float)


def check_buffers(z, names, pins, side, bodies, inputs):
    fresh = binding.geometry_parts(z, set(names.values()) | {"femur"})
    audit = record(LUMBAR, "axial-surface.json", "35850ee74811ade0073bb6eefba8e738a87366e627e64aedcaaa3e4d62451ee9")
    need(audit["rigReference"] == "pronation", "surface-reference")
    registered = audit["registrations"]
    r3 = w.member(blob(R3), "87220c1a47b19092f26366f1ce8f8bf164e914454af536bbe20e59e11062f8fe",
                  17, "replay-data.js", inputs["lower.js"])
    baked = {g["id"]: g for g in r3["geometry"]}
    need(r3["meshes"][19] == pins["femur19Trace"]["mesh"] and fresh["femur"] == baked["femur"], "baked-19")
    # Position digest from the offline importer, independent of the hip report.
    binding.check_buffer(baked["femur"], {
        "positionCount": 652212, "positionsSha256": "8b9067fa2cc5728c3d445601e8a4db446d5841a1259ff97976b9d086e60b9593"})
    residual = {}
    for pin, key in zip(pins["slots"], ("sacrum", "pelvis-l", "pelvis-r"), strict=True):
        slot = pin["slot"]
        src = registered[key.replace("-", "_")]
        need(sha(names[slot].encode()) == pin["fullIdSha256"] and src["key"] == names[slot]
             and src["positionsSha256"] == pin["positionsSha256"] and
             src["positionCount"] == pin["positionCount"], "slot")
        if slot != 107:
            src = side["meshes"]["pelvis" if slot == 128 else "opposite"]
            need(src["positionsSha256"] == pin["positionsSha256"]
                 and src["file"] == json.loads(names[slot])[4], "pelvis-side")
        local = points(fresh[names[slot]], pin)
        # The r5 input list pins the entire r3 script. Preserve vertex order.
        world = points(baked[key], dict(positionCount=len(local), positionsSha256=baked[key]["positionsSha256"]))
        t = bodies[pin["body"]]
        residual[slot] = max_mm(local @ t[:3, :3].T + t[:3, 3] - world)
        if slot == 107:
            lower = surface_center(local, t, True)
    need(registered["lumbar5"]["key"] == names[106], "lumbar-slot")
    p5 = points(fresh[names[106]], registered["lumbar5"])
    upper = surface_center(p5, bodies["lumbar5"], False)
    return np.r_[(lower + upper) / 2, 1.], residual


def archived(names, inputs, hip, rest):
    axial = binding.parse(blob(AXIAL, inputs["standing.json"]))
    hashes = axial["inputsSha256"]
    soft = record(SOFT, "soft-contact-stance.json", hashes["softContact"])
    art = record(BILATERAL, "bilateral-articulation.json", hashes["articulation"])
    track = record(BILATERAL, "bilateral-track.json", hashes["track"])
    lumbar = record(LUMBAR, "ct-bilateral-lumbar-track.json", inputs["lumbar.json"])
    need(all(x["rigReference"] == hip["referenceSequence"] for x in (axial, soft, art, track, lumbar))
         and art["inputsSha256"]["hip"] == inputs["ct-hip.json"], "archive-reference")
    stance = soft["fit"]["comparison"]
    need(stance["id"] == "soft-stance" and names[107] not in track["meshKeys"], "sacrum-route")

    def first(data, i):
        return data["frames"][0]["matrices"][data["meshKeys"].index(names[i])]

    need(first(axial, 107) == stance["matrices"][stance["meshKeys"].index(names[107])], "soft-sacrum")
    zero, = [s for s in art["samples"] if s["ankleAdvanceDeg"] == 0 and s["closed"]]
    for i, side in ((127, "l"), (128, "r")):
        need(first(axial, i) == first(track, i) == zero["pelvisMatrices"][side], "pelvis-route")
        arithmetic(mat(zero["pelvisMatrix"]) @ rest, mat(first(axial, i)), "pelvis-placement")
    point = lumbar["lumbarFlexion"]["standingAnchorsM"][L5S1]
    return np.stack([mat(first(axial, i)) for i in w.SLOTS]), np.r_[point, 1.]


def read_donor():
    """Authenticated donor quantities plus diagnostics. No target or caller-selected reference."""
    pins, e = binding.pins()
    raw = w.source(e, None, "c05ShellBlob")
    data = w.member(raw, w.C05_ZIP, 19, "replay-data.js", w.C05_JS)
    w.table(data, e)
    names = {i: data["meshes"][i]["id"] for i in (106, *w.SLOTS)}
    need(json.loads(names[106])[2] == "lumbar5" and data["meshes"][19] == pins["femur19Trace"]["mesh"],
         "source-slots")
    with ZipFile(io.BytesIO(raw)) as z:
        report = binding.parse(z.read("mvp-report.json"))
        inputs = report["bent"]["inputs"]
        need(inputs["ct-hip.json"] == pins["femur19Trace"]["donorOnly"]["fileSha256"], "hip-source")
        hip = record(HIP, "ct-hip.json", inputs["ct-hip.json"])
        need(hip["schema"] == "ct-isolated-hip-v1" and hip["frame"] ==
             "donor registered model, +X anterior, +Y superior, +Z right; metres, column-major matrices", "ct-frame")
        side = hip["sides"]["r"]
        records = [binding.parse(blob(oid)) for oid in (TOPOLOGY, SEQUENCES, WELD)]
        bodies, edges, old_hip = native_frames(*records, hip["referenceSequence"])
        zero, = [s for s in side["samples"] if s["angleDeg"] == 0]
        for key, mesh in side["meshes"].items():
            need(zero["world"][key] == mesh["restToWorld"], "isolated-rest")
            arithmetic(mat(mesh["restToWorld"]), bodies[mesh["body"]], "body-reference")
        point, residual = check_buffers(z, names, pins, side, bodies, inputs)
    pelvis = mat(side["meshes"]["pelvis"]["restToWorld"])
    hip_world = np.r_[side["centerM"], 1.]
    sacrum = bodies["sacrum"]
    ref = Donor(hip["referenceSequence"], edges, sacrum, pelvis, mat(side["meshes"]["femur"]["restToWorld"]),
                np.linalg.solve(pelvis, hip_world), hip_world, np.linalg.solve(sacrum, point))
    start, archive_point = archived(names, inputs, hip, pelvis)
    need(np.array_equal(start[0], sacrum), "sacrum-reference")
    off_axis = start[0] @ ref.l5s1_in_sacrum
    arithmetic(off_axis, archive_point, "archived-L5S1")
    diag = dict(hipSha256=inputs["ct-hip.json"], reference=ref.sequence, edges=edges,
                oldJointVsChosenMm=max_mm(old_hip - hip_world),
                orderedVerticesVsR3MaxMm=residual, l5s1VsArchiveMm=max_mm(off_axis - archive_point))
    diag.update(check_transport(ref, e, start, report, data["frames"]))
    return ref, diag


def check_transport(ref, e, start, report, frames):
    # c5c5f33 alignment, then d26eef6 candidate correction about the same right hip.
    # The heel/offset translation cancels between G(x) and G(archived hip).
    inputs = report["bent"]["inputs"]
    normal = np.asarray(binding.parse(blob(SYM, inputs["symplane.json"]))["pelvis"]["normal"])
    normal = normal / np.linalg.norm(normal)
    align = Rotation.from_quat(np.r_[np.cross(normal, [0., 0., 1.]), 1 + normal[2]]).as_matrix()
    legs = w.source(e, None, "r5LowerBlob")
    profile = w.source(e, None, "r5PitchBlob")
    need(sha(legs) == inputs["r5.json"] and sha(profile) == report["lumbopelvic"]["profileSha256"],
         "r5-source")
    rows = binding.parse(legs)["frames"]
    angles = binding.parse(profile)["rows"]["candidate"]
    anchor = (start[2] @ ref.hip_in_pelvis)[:3]
    worst = 0.
    need(len(frames) == 337, "c05-count")
    for leg, row, frame in zip(rows, angles, frames, strict=True):
        need(leg["t"] == row["t"] == frame["t"] and
             leg["pelvis_drop_mm"] == row["drop_mm"] == frame["pelvisDropMm"], "r5-clock")
        angle = -row["pelvis_pitch_deg"] if row["drop_mm"] else 0.
        move = np.eye(4)
        move[:3, :3] = Rotation.from_euler("z", angle, degrees=True).as_matrix() @ align
        move[:3, 3] = leg["pelvis"]["hip_centre_right"] - move[:3, :3] @ anchor
        worst = max(worst, arithmetic(move @ start, w.select(frame), "c05-placement"))

    # The builder consumes c05 standing only. Its 571-key driver is a different series.
    original = w.select(frames[0])
    need(w.fingerprint(original) == w.STANDING, "stance")
    reference, movement, clock, _, _ = w.tracks(e, None)
    binding.check_clock(clock)
    predicted = w.forward(original, reference, movement)
    lower = binding.parse(w.source(e, None, "lowerBlob"))["frames"]
    femur = np.stack([mat(f["bones_right"]["femur"]) for f in lower])
    right = np.array([f["pelvis"]["hip_centre_right"] for f in lower])
    moved = (femur @ ref.hip_in_baked_femur)[:, :3]
    arithmetic(moved, right, "baked-hip")
    diff = (predicted[:, 2] @ ref.hip_in_pelvis)[:, :3] - moved
    # Check the bilateral midpoint convention. Keep the nonzero side displacement.
    expected = np.zeros_like(diff)
    mid_z = np.array([mid[2] for mid, _ in movement])
    expected[:, 2] = rows[0]["pelvis"]["hip_centre_right"][2] - reference[0][2] - (right[:, 2] - mid_z)
    arithmetic(diff, expected, "hip-displacement")
    reversed_pitch = [(h, 2 * reference[1] - pitch) for h, pitch in movement]
    wrong = w.forward(original, reference, reversed_pitch)
    shift = (predicted[:, 0] - wrong[:, 0]) @ ref.l5s1_in_sacrum
    need(max_mm(shift) > 0, "on-axis-control")
    return dict(c05Matrices=3 * len(frames), c05MaxAbs=worst, publicKeys=len(clock),
                femurVsRightMaxMm=max_mm(moved - right), hipSeparationMaxMm=max_mm(diff),
                unexplainedMaxMm=max_mm(diff - expected), reversedPitchMaxMm=max_mm(shift),
                reversedPitchKey=int(np.argmax(np.linalg.norm(shift[:, :3], axis=1))),
                reversedPitchHoldMm=max_mm(shift[285]))


if __name__ == "__main__":
    try:
        need(len(sys.argv) == 1, "arguments")
        _, result = read_donor()
        print(json.dumps(dict(source=result, status="DONOR_ONLY", seek2Registration="BLOCKED",
                              root="UNKNOWN", N128="UNKNOWN", parent19="UNKNOWN",
                              anatomicalFrame="UNKNOWN", BKeys=0, registeredFK=0, verdict=None),
                         allow_nan=False))
        sys.exit(2)
    except Exception as exc:
        reason = str(exc) if isinstance(exc, (w.Reject, binding.Reject)) else type(exc).__name__
        print(json.dumps(dict(status="REJECTED", reason=reason)))
        sys.exit(1)
