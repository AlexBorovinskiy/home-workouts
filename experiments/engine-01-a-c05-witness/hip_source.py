"""Two local points for the CT-selected right hip. Offline donor evidence only."""
from dataclasses import dataclass
import io
import json
from pathlib import Path
import re
import sys
from zipfile import ZipFile

import numpy as np
from scipy.spatial.transform import Rotation

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    import donor as d
    from donor import arithmetic, binding, mat, max_mm, need, sha, w
finally:
    sys.path.pop(0)

PROFILE = "54b1649a6cde64f45999e1e19e439810a898afbc"
CT_COMMIT = "a24e0cfdddbe4b581c241d97d99b0bb50bea3572"
CT_FEMUR_ID = "44cfa9aa07884961d9519a371e989b718435de4842dbee414718aecd5781b3b2"
CT_FEMUR = "8f6d38fc4761d5fc09dc9ab8af9e360065930acbe93589d802abc96a0c6d1a43"
BAKED_FEMUR = "8b9067fa2cc5728c3d445601e8a4db446d5841a1259ff97976b9d086e60b9593"
LOWER_FEMUR = "eb8f73bab265c291bdc90ff49e2f969e373a1760d161242df72b3dac65421513"


@dataclass(frozen=True, repr=False)
class RightHip:
    """Metres, homogeneous columns. Donor reference only. No assignment of a replay parent."""
    pelvis_local: np.ndarray
    femur_r_local: np.ndarray
    baked_femur_local: np.ndarray
    pelvis_to_donor: np.ndarray
    femur_r_to_donor: np.ndarray
    source_sha256: str

    def __post_init__(self):
        for field in vars(self).values():
            if isinstance(field, np.ndarray):
                field.flags.writeable = False


def translation(x):
    t = np.eye(4)
    t[:3, 3] = x[:3]
    return t


def turn_z(deg):
    t = np.eye(4)
    t[:3, :3] = Rotation.from_euler("z", deg, degrees=True).as_matrix()
    return t


def profile():
    # a24e0cf, ankle-qa-ct.html:1131,1193-1194. Parse only the pinned literal, never execute HTML.
    code = d.blob(PROFILE, "1932ed185925c891d591cb0e43844f3f82ce61b0df71b33d88afd182b6400332")
    matches = re.findall(rb"^const hipCenterProfile=\{r:(\[[^]]+\]),l:(\[[^]]+\])\};$", code, re.M)
    need(len(matches) == 1, "ct-profile")
    return dict(zip("rl", map(binding.parse, matches[0]), strict=True))


def _registration(pins):
    meta = d.record(d.HIP, "source.json", "06bc00e61c81114d684188a9956db2044cdf91cdd3953b5aea3230dec7e47286")
    expected = pins["femur19Trace"]["donorOnly"]["fileSha256"]
    need(meta["sourceCommit"] == CT_COMMIT and meta["reportSha256"] == expected, "ct-source")
    hip = d.record(d.HIP, "ct-hip.json", expected)
    need(hip["schema"] == "ct-isolated-hip-v1" and hip["frame"] ==
         "donor registered model, +X anterior, +Y superior, +Z right; metres, column-major matrices", "ct-frame")
    authored = profile()
    need(all(hip["sides"][k]["referenceCenterM"] == authored[k] for k in "rl"), "ct-side-profile")
    top, seq, weld = [binding.parse(d.blob(oid)) for oid in (d.TOPOLOGY, d.SEQUENCES, d.WELD)]
    bodies, _, native = d.native_frames(top, seq, weld, hip["referenceSequence"])
    edge, = [j for j in top["joints"] if j["child"] == "femur_r"]
    need(edge["parent"] == "pelvis" and edge["joint"] == "hip_r" and len(edge["coordinates"]) == 3, "ct-edge")
    surface = d.record(d.BILATERAL, "bilateral-surface.json",
                       "3cf97cf87c330e4e34fb0d60387deb66ecce60e39b9d01437f3609c8fa255f83")
    need(surface["rigReference"] == hip["referenceSequence"] and surface["inputsSha256"]["hip"] == expected,
         "surface-source")
    side = hip["sides"]["r"]
    right, = [m for m in pins["slots"] if m["body"] == "pelvis" and m["side"] == "R"]
    for key, group, body, digest in (("pelvis", "CTPelvis", "pelvis", right["positionsSha256"]),
                                     ("femur", "CTFemur", "femur_r", CT_FEMUR)):
        mesh = side["meshes"][key]
        other = surface["registrations"]["r"][key]
        need(mesh["group"] == group and mesh["body"] == body and
             mesh["positionsSha256"] == other["positionsSha256"] == digest and
             mesh["positionCount"] == other["positionCount"], "ct-identity")
        arithmetic(mat(mesh["restToWorld"]), bodies[body], "ct-body")
    need(side["meshes"]["pelvis"]["file"] == "HIP_RIGHT.stl", "ct-pelvis-side")

    # centerM is the producer's point after rest.moves.get("pelvis"), not the native hip_r.
    c = np.r_[side["centerM"], 1.]
    authored_c = np.r_[authored["r"], 1.]
    arithmetic(c, authored_c, "ct-rest-center")
    p, f = bodies["pelvis"], bodies["femur_r"]
    # Retain the serialized transforms, including their small departure from orthogonality.
    ref = RightHip(np.linalg.solve(p, c), np.linalg.solve(f, c), c, p, f, expected)
    arithmetic(p @ ref.pelvis_local, c, "ct-pelvis-pivot")
    arithmetic(f @ ref.femur_r_local, c, "ct-femur-pivot")
    return ref, side, bodies["sacrum"], weld["surfaceFit"], native


def read_right_hip():
    """Return both body-local points and their baked-buffer counterpart without reading squat rows."""
    return _registration(binding.pins()[0])[0]


def _isolated(ref, side):
    # ct-hip-audit.mjs:19-26. The sweep axis belongs ONLY to the isolated CT fixture.
    samples = side["samples"]
    need([s["angleDeg"] for s in samples] == list(range(-25, 101)), "ct-sweep")
    c = np.r_[side["referenceCenterM"], 1.]
    max_coeff = max_closure = 0.
    for row in samples:
        world = row["world"]
        p, f = mat(world["pelvis"]), mat(world["femur"])
        expected = translation(c) @ turn_z(row["angleDeg"]) @ translation(-c) @ ref.femur_r_to_donor
        max_coeff = max(max_coeff, arithmetic(p, ref.pelvis_to_donor, "ct-fixed-body"),
                        arithmetic(f, expected, "ct-child-frame"))
        error = p @ ref.pelvis_local - f @ ref.femur_r_local
        arithmetic(error, np.zeros(4), "ct-sweep-pivot")
        max_closure = max(max_closure, max_mm(error))
    return dict(samples=len(samples), worldMaxAbs=max_coeff, pivotMaxMm=max_closure)


def _standing(ref, e):
    # The producer's explicit closed zero-advance body placement, before creation of render slots.
    axial = binding.parse(d.blob(d.AXIAL))
    art = d.record(d.BILATERAL, "bilateral-articulation.json", axial["inputsSha256"]["articulation"])
    need(art["rigReference"] == axial["rigReference"] == "pronation" and
         art["inputsSha256"]["hip"] == ref.source_sha256, "bilateral-source")
    key, = [k for k in art["meshKeys"]["r"] if json.loads(k)[2] == "femur_r"]
    need(sha(key.encode()) == CT_FEMUR_ID and key in axial["meshKeys"], "ct-child-id")
    zero, = [s for s in art["samples"] if s["closed"] and s["ankleAdvanceDeg"] == 0]
    body = mat(zero["pelvisMatrix"])
    for k in "rl":
        arithmetic(body @ ref.pelvis_to_donor, mat(zero["pelvisMatrices"][k]), "one-pelvis")

    # r5 explicitly anchors the right hip, c07s uses the midpoint. No squat row supplies a local point.
    normal = np.asarray(binding.parse(d.blob(d.SYM))["pelvis"]["normal"])
    normal /= np.linalg.norm(normal)
    align = np.eye(4)
    align[:3, :3] = Rotation.from_quat(np.r_[np.cross(normal, [0., 0., 1.]), 1 + normal[2]]).as_matrix()
    leg = binding.parse(w.source(e, None, "r5LowerBlob"))["frames"][0]
    need(leg["t"] == 0 and leg["pelvis_drop_mm"] == 0, "r5-reference")
    right = np.asarray(leg["pelvis"]["hip_centre_right"])
    # The common translation of the symmetric alignment cancels on subtracting the archived centre.
    align_to_stance = translation(right) @ align @ translation(-(body @ ref.baked_femur_local))
    return align_to_stance, body, right


def _public_target(pins, e, ref, clock):
    # Held-out c05 witness, used only AFTER the local points and body transport have been built.
    raw = w.source(e, None, "c05ShellBlob")
    data = w.member(raw, w.C05_ZIP, 19, "replay-data.js", w.C05_JS)
    w.table(data, e)
    need(data["meshes"][19] == pins["femur19Trace"]["mesh"], "baked-id")
    with ZipFile(io.BytesIO(raw)) as z:
        inputs = binding.parse(z.read("mvp-report.json"))["bent"]["inputs"]
        need(inputs["ct-hip.json"] == ref.source_sha256 and inputs["standing.json"] == sha(d.blob(d.AXIAL))
             and inputs["symplane.json"] == sha(d.blob(d.SYM)) and
             inputs["r5.json"] == sha(w.source(e, None, "r5LowerBlob")), "builder-inputs")
        parts = binding.geometry_parts(z, {"femur"})
        binding.check_buffer(parts["femur"], dict(positionCount=652212, positionsSha256=BAKED_FEMUR))
    standing = w.select(data["frames"][0])
    need(w.fingerprint(standing) == w.STANDING, "c05-target")
    reference, motion, stamps, _, _ = w.tracks(e, None)
    need(stamps == clock, "witness-clock")
    return w.forward(standing, reference, motion)


def place_baked(ref, pelvis_world, side_change_m, external_rotation):
    """Producer diagnostic. The entire 3D orientation is external, the translation is withheld."""
    need(pelvis_world.shape == (4, 4) and side_change_m.shape == (3,) and np.isfinite(pelvis_world).all()
         and np.isfinite(side_change_m).all() and np.array_equal(pelvis_world[3], [0, 0, 0, 1])
         and np.linalg.det(pelvis_world[:3, :3]) > 0, "parent-frame")
    need(external_rotation.shape == (3, 3) and np.isfinite(external_rotation).all()
         and np.max(np.abs(external_rotation.T @ external_rotation - np.eye(3))) < 1e-9
         and np.linalg.det(external_rotation) > 0, "external-rotation")
    basis = pelvis_world[:3, :3]
    local = np.eye(4)
    # A coordinate change, not an orthogonal projection of the rounded donor basis.
    local[:3, :3] = np.linalg.solve(basis, external_rotation)
    destination = ref.pelvis_local[:3] + np.linalg.solve(basis, side_change_m)
    pivot = ref.femur_r_to_donor @ ref.femur_r_local
    return pelvis_world @ translation(destination) @ local @ translation(-pivot)


def _driver(e, right_ref):
    reference, movement, clock, manifest, _ = w.tracks(e, None)
    need(manifest["lower"]["commit"] == e["lowerOrigin"] and manifest["lp"]["commit"] == e["lp2Origin"],
         "producer-lineage")
    binding.check_clock(clock)
    lower = binding.parse(w.source(e, None, "lowerBlob"))
    need(lower["schema"]["frame"] ==
         "symmetric world (data_sym): metres, +X anterior, +Y up, +Z right, pelvic plane z=0"
         and lower["schema"]["matrices"].startswith("4x4 local->world, column-major; right: donor-reference")
         and e["units"] == "m,deg,s" and e["matrixLayout"] == "column-major", "producer-frame")
    rows = lower["frames"]
    right = np.asarray([f["pelvis"]["hip_centre_right"] for f in rows])
    femur = np.stack([mat(f["bones_right"]["femur"]) for f in rows])
    need(w.fingerprint(femur) == LOWER_FEMUR, "producer-19")
    change, side_change = pelvis_transport(reference, movement, right_ref, right)
    return clock, change, side_change, right, femur


def pelvis_transport(reference, movement, right_ref, right):
    """The two hip centres and LP2 pitch drive this path. No femur matrix is an input."""
    hip_ref, angle_ref = reference
    mid = np.stack([h for h, _ in movement])
    angle = np.asarray([angle_ref - theta for _, theta in movement])
    turns = np.stack([turn_z(a) for a in angle])
    change = np.stack([translation(h) for h in mid]) @ turns @ translation(-hip_ref)
    # The offset uses two bilateral centres, never an observed child-matrix residual.
    side_change = (right - mid) - turns[:, :3, :3] @ (right_ref - hip_ref)
    arithmetic(side_change[:, :2], np.zeros_like(side_change[:, :2]), "bilateral-axis")
    return change, side_change


def _mount(fit):
    mount = np.eye(4)
    mount[:3, :3], mount[:3, 3] = fit["rotation"], fit["translationM"]
    return mount


def _predict(ref, parent, shift, external_rotations):
    return np.stack([place_baked(ref, p, s, r) for p, s, r in
                     zip(parent, shift, external_rotations, strict=True)])


def audit():
    pins, e = binding.pins()
    ref, side, sacrum, fit, native = _registration(pins)
    isolated = _isolated(ref, side)
    to_stance, body, right_ref = _standing(ref, e)
    clock, move, shift, right, femur = _driver(e, right_ref)
    # The pelvis body comes from the closed bilateral solution, not from choosing 127 or 128.
    parent = move @ to_stance @ body @ ref.pelvis_to_donor
    external = move @ to_stance @ sacrum
    mount = _mount(fit)
    welded = external @ mount
    # A separate forward prediction of the effect of the full-precision weld on the chosen pivot.
    # All terms here precede the target read. No fitted translation or inferred mesh parent.
    delta = (sacrum @ mount - body @ ref.pelvis_to_donor) @ ref.pelvis_local
    weld_shift = (move @ to_stance @ delta)[:, :3]
    external_rotations = femur[:, :3, :3].copy()
    child = _predict(ref, parent, shift, external_rotations)
    via_weld = _predict(ref, welded, shift - weld_shift, external_rotations)
    # First inspection of c05 pose rows. Neither the CT points nor the above placement use them.
    target = _public_target(pins, e, ref, clock)
    parent_error = max(arithmetic(parent, target[:, i], "pelvis-body") for i in (1, 2))
    sacrum_error = arithmetic(external, target[:, 0], "sacrum-body")
    a = (parent @ ref.pelvis_local)[:, :3]
    b = (femur @ ref.baked_femur_local)[:, :3]
    wh = (welded @ ref.pelvis_local)[:, :3]
    arithmetic(b, right, "producer-pivot")
    arithmetic(b - a, shift, "declared-side-change")
    # Separate the unrounded weld path from the archived, serialized parent.
    arithmetic(wh - a, weld_shift, "weld-transport")
    arithmetic(b - wh, shift - weld_shift, "weld-side-change")
    coeff = arithmetic(child, femur, "external-orientation-translation")
    via_weld_coeff = arithmetic(via_weld, femur, "external-orientation-weld")
    probe = ref.femur_r_to_donor[:, 3]  # CT frame origin, not a proposed anatomical landmark
    probe_error = max_mm((child - femur) @ probe)
    arithmetic(parent[0], parent[-1], "pelvis-return")
    arithmetic(child[0], child[-1], "child-return")
    return dict(status="CT_SOURCE_ONLY", reference="pronation", side="r", hipSha256=ref.source_sha256,
                ctCommit=CT_COMMIT, lowerCommit=e["lowerCommit"], lp2Commit=e["lp2Origin"],
                builderCommit=e["builderCommit"], metadataCommit=e["seek2Commit"],
                donorBodies=["pelvis", "femur_r"], baked="femur-r", reportedCtPositionSha256=CT_FEMUR,
                checkedBakedPositionSha256=BAKED_FEMUR, nativeVsCtMm=max_mm(native - ref.baked_femur_local),
                isolated=isolated, producerKeys=len(clock), clockSha256=e["clockSha256"],
                lowerFemurSha256=LOWER_FEMUR, pelvisVsPublicMaxAbs=parent_error,
                sacrumVsPublicMaxAbs=sacrum_error, femurPivotVsRightMaxMm=max_mm(b-right),
                sidesMaxMm=max_mm(b-a), sidesAtBottomMm=max_mm(b[285]-a[285]),
                sidesAtReturnMm=max_mm(b[-1]-a[-1]), sidesUnexplainedMaxMm=max_mm(b-a-shift),
                weldVsBodyMaxMm=max_mm(wh-a), weldVsChildMaxMm=max_mm(wh-b),
                weldUnexplainedMaxMm=max_mm(b-wh-shift+weld_shift), rotationSource="external-lower-3x3",
                withExternalRotationMaxAbs=coeff, viaWeldWithExternalRotationMaxAbs=via_weld_coeff,
                withExternalRotationProbeMaxMm=probe_error,
                root="UNKNOWN", N128="UNKNOWN", parent19="UNKNOWN", anatomicalFrame="UNKNOWN",
                interpolatedSamples=0, BKeys=0, registeredFK=0, verdict=None)


if __name__ == "__main__":
    try:
        need(sys.argv[1:] == ["--public"], "arguments")
        print(json.dumps(audit(), allow_nan=False))
    except Exception as exc:
        reason = str(exc) if isinstance(exc, (w.Reject, binding.Reject)) else type(exc).__name__
        print(json.dumps(dict(status="REJECTED", reason=reason, verdict=None)))
        sys.exit(1)
