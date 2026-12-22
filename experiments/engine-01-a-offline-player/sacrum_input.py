"""Local source fields for sacrum-source.mjs. No target, world track or file export."""
import io
from pathlib import Path
import sys
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "engine-01-a-c05-witness"))
try:
    import donor as d
finally:
    sys.path.pop(0)

w, parse = d.w, d.binding.parse
REPORT = "ff3d4290dc0ccb24d32e5ab8895f0c219139470cf3f0dd288d54d3560c51018a"
ART = "fe45bb9867e01ff0fe72f7c48e8665a3c920e9e960b0d939e340cd252a84b91b"


def source_fields():
    e = w.evidence()
    # Read only the build report in the pinned c05 archive. Do not expand replay-data.js.
    raw = w.source(e, None, "c05ShellBlob")
    w.need(w.sha(raw) == w.C05_ZIP, "c05-identity")
    with ZipFile(io.BytesIO(raw)) as z:
        w.need(len(z.namelist()) == len(set(z.namelist())) == 19, "c05-members")
        data = z.read("mvp-report.json")
    w.need(w.sha(data) == REPORT, "c05-report")
    report = parse(data)
    inputs = report["bent"]["inputs"]
    hip = d.record(d.HIP, "ct-hip.json", inputs["ct-hip.json"])
    art = d.record(d.BILATERAL, "bilateral-articulation.json", ART)
    name = hip["referenceSequence"]
    w.need(art["inputsSha256"]["hip"] == inputs["ct-hip.json"] and
           art["rigReference"] == name == "pronation" and hip["schema"] == "ct-isolated-hip-v1" and
           hip["frame"] == "donor registered model, +X anterior, +Y superior, +Z right; metres, column-major matrices",
           "donor-frame")

    # 0dc44430 native_frames and archived: the closed bilateral solution at zero
    # ankle advance supplies the archived socket placement, never the tracked sacrum.
    records = [parse(d.blob(oid)) for oid in (d.TOPOLOGY, d.SEQUENCES, d.WELD)]
    bodies, edges, _ = d.native_frames(*records, name)
    side = hip["sides"]["r"]
    rest = side["meshes"]["pelvis"]["restToWorld"]
    d.arithmetic(d.mat(rest), bodies["pelvis"], "socket-frame")
    zero, = [s for s in art["samples"] if s["ankleAdvanceDeg"] == 0 and s["closed"]]
    placed = zero["pelvisMatrices"]["r"]
    d.arithmetic(d.mat(zero["pelvisMatrix"]) @ d.mat(rest), d.mat(placed), "socket-placement")
    normal = parse(d.blob(d.SYM, inputs["symplane.json"]))["pelvis"]["normal"]

    lower = w.source(e, None, "r5LowerBlob")
    profile = w.source(e, None, "r5PitchBlob")
    w.need(w.sha(lower) == inputs["r5.json"] and
           w.sha(profile) == report["lumbopelvic"]["profileSha256"], "r5-inputs")
    stance = parse(lower)["frames"][0]
    candidate = parse(profile)["rows"]["candidate"][0]
    w.need(stance["t"] == candidate["t"] == 0 and
           stance["pelvis_drop_mm"] == candidate["drop_mm"] == stance["pelvis"]["trunk_pitch_deg"] == 0,
           "r5-placement")
    # Exact par binding and synchronized lower/LP2 fields only. No w.forward or d.read_donor.
    (center, pitch), motion, clock, _, _ = w.tracks(e, None)
    return w.canonical(dict(
        sequence=name, edges=edges[:2], axes=e["axes"], units=e["units"], layout=e["matrixLayout"],
        donorSacrum=bodies["sacrum"].T.ravel().tolist(), socketM=side["centerM"],
        pelvisRest=rest, pelvisPlaced=placed, planeNormal=normal,
        r5RightM=stance["pelvis"]["hip_centre_right"], r5MidM=center.tolist(), r5PitchDeg=pitch,
        clock=clock, drive=[dict(midM=h.tolist(), pitchDeg=angle) for h, angle in motion]))
