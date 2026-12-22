"""Local source fields for sacrum-source.mjs. No target, world track or file export."""
import hashlib
import io
import math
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
HIP_SHA = "99ac7d7d833c44c13928aac85d27ff9295f8c6a5bcc0a31202019290ab5d2cbc"
SUBSET_SHA = "0c64a5ed34c9c2555920f554c8f2e0393c8f5cdcb85a34dedd193df98aa21a7b"
DRIVER = "08b5395db2429e2f1f0c12ac22f02d4ea097eb3d"
SOURCE_BLOB = "2516a432657217ea1241b5f8d83b6bcae3d3daf5"
REPORT_NAME, HIP_NAME, ART_NAME = "mvp-report.json", "ct-hip.json", "bilateral-articulation.json"
DONOR_FILES = {
    d.TOPOLOGY: ("topology.json", 34397),
    d.SEQUENCES: ("sequences-head-neck.json", 5836291),
    d.WELD: ("pelvis-block.json", 3261),
    d.SYM: ("symplane.json", 329),
}


def source_fields():
    """Archive route only. A missing object always aborts this route."""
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
    return _assemble(e, report, hip, art, None)


def _projection(doc, e):
    """Validate declared origins and actual projected bytes separately (#7942065338)."""
    w.need(doc["format"] == "engine-01-a/sacrum-source-subset/1" and doc["driverCommit"] == DRIVER
           and doc["driverGitBlob"] == SOURCE_BLOB and doc["completeArchives"] is False
           and doc["completeMembers"] is False, "subset-format")
    w.need(doc["selection"] == dict(member=ART_NAME, array="samples", side="r", sourceIndex=0,
           sourceLength=9, matchCount=1, predicate=dict(closed=True, ankleAdvanceDeg=0)), "subset-selection")
    # The three raw-member/ZIP digests identify the extraction. Only the
    # projection digests can be recomputed here without the original ZIPs.
    pins = {
        REPORT_NAME: (e["c05Commit"], e["c05ShellBlob"], w.C05_ZIP, REPORT,
                      "caa216b22f287c152f6b72c6bc16a640d6505d7f83fde450a1fd62f3f4c23a42"),
        HIP_NAME: ("169b76f07659ab42af49269371012bfa35414e73", d.HIP,
                   "62c09c7b0649d487f33002ab18c584aee15740fe61d3bc86bf58b3ce8f4af43d", HIP_SHA,
                   "4cd83428fd3b477ebd45c808756543f8c049e6fad5529f58d857d4f06102792d"),
        ART_NAME: ("43de134bd29e5d02819a404cb70bdde22d0a6c9e", d.BILATERAL,
                   "9b9a2bbe99053eef3dd00f82863c3412ea3de7fb7c81b6a6cb5834980f9a11f9", ART,
                   "f3895d9beee47fecd1824a0811b62f731beae39f2d005974f47dcbef9afa5f27"),
    }
    fields = doc["fields"]
    w.need(set(fields) == set(doc["provenance"]) == set(pins), "subset-members")
    for name, expected in pins.items():
        record = doc["provenance"][name]
        w.need(tuple(record[k] for k in ("commit", "gitBlob", "archiveSha256", "rawMemberSha256",
                                         "projectionSha256")) == expected, "subset-provenance")
        w.need(w.sha(w.canonical(fields[name], True)) == expected[-1], "subset-projection")
    report, hip, art = fields[REPORT_NAME], fields[HIP_NAME], fields[ART_NAME]
    w.need(report["bent"]["inputs"][HIP_NAME] == art["inputsSha256"]["hip"] == HIP_SHA,
           "subset-hip-source")
    zero, = art["samples"]
    w.need(art["version"] == 1 and zero["closed"] is True and zero["ankleAdvanceDeg"] == 0,
           "subset-closed")
    side = hip["sides"]["r"]
    for size, values in ((3, side["centerM"]), (16, side["meshes"]["pelvis"]["restToWorld"]),
                         (16, zero["pelvisMatrix"]), (16, zero["pelvisMatrices"]["r"])):
        w.need(len(values) == size and all(type(n) in (float, int) and math.isfinite(n) for n in values)
               and (size == 3 or values[3::4] == [0, 0, 0, 1]), "subset-columns")
    return report, hip, art


def subset_fields(path, folder=None):
    """Read only the fixed private projection and ten independent public JSON blobs."""
    path = Path(path)
    w.need(path.is_file() and not path.is_symlink(), "subset-file")
    w.need(path.stat().st_size == 3291, "subset-size")
    raw = w.read_file(path, 3291, "subset")
    w.need(w.sha(raw) == SUBSET_SHA, "subset-identity")
    doc = parse(raw)
    w.need(w.canonical(doc, True) == raw, "subset-encoding")
    e = w.evidence()
    report, hip, art = _projection(doc, e)
    if folder is not None:
        folder = Path(folder)
        w.need(folder.is_dir() and not folder.is_symlink(), "source-dir")
    fields = _assemble(e, report, hip, art, folder)
    # Only public identifiers, without paths or any numerical source fields.
    origins = {name: {k: rec[k] for k in ("gitBlob", "rawMemberSha256", "projectionSha256")}
               for name, rec in doc["provenance"].items()}
    info = dict(subsetSha256=SUBSET_SHA, driverCommit=DRIVER, driverGitBlob=SOURCE_BLOB, origins=origins,
                rawMembersRehashed=False, sourceMode="source-dir" if folder is not None else "local-git",
                donorBlobs={name: oid for oid, (name, _) in DONOR_FILES.items()},
                producerBlobs={k: e[k] for k in w.PUBLIC if k != "c05ShellBlob"},
                profileSha256=report["lumbopelvic"]["profileSha256"], producerClockSha256=e["clockSha256"])
    return fields, w.canonical(info)


def _donor_blob(oid, folder, digest=None):
    if folder is None:
        return d.blob(oid, digest)
    filename, size = DONOR_FILES[oid]
    label = filename.removesuffix(".json")
    raw = w.read_file(folder / filename, size, label)
    w.need(hashlib.sha1(b"blob %d\0" % size + raw).hexdigest() == oid and
           (digest is None or w.sha(raw) == digest), label + "-identity")
    return raw


def _assemble(e, report, hip, art, folder):
    inputs = report["bent"]["inputs"]
    name = hip["referenceSequence"]
    w.need(art["inputsSha256"]["hip"] == inputs["ct-hip.json"] and
           art["rigReference"] == name == "pronation" and hip["schema"] == "ct-isolated-hip-v1" and
           hip["frame"] == "donor registered model, +X anterior, +Y superior, +Z right; metres, column-major matrices",
           "donor-frame")

    # 0dc44430 native_frames and archived: the closed bilateral solution at zero
    # ankle advance supplies the archived socket placement, never the tracked sacrum.
    records = [parse(_donor_blob(oid, folder)) for oid in (d.TOPOLOGY, d.SEQUENCES, d.WELD)]
    bodies, edges, _ = d.native_frames(*records, name)
    side = hip["sides"]["r"]
    rest = side["meshes"]["pelvis"]["restToWorld"]
    d.arithmetic(d.mat(rest), bodies["pelvis"], "socket-frame")
    zero, = [s for s in art["samples"] if s["ankleAdvanceDeg"] == 0 and s["closed"]]
    placed = zero["pelvisMatrices"]["r"]
    d.arithmetic(d.mat(zero["pelvisMatrix"]) @ d.mat(rest), d.mat(placed), "socket-placement")
    normal = parse(_donor_blob(d.SYM, folder, inputs["symplane.json"]))["pelvis"]["normal"]

    lower = w.source(e, folder, "r5LowerBlob")
    profile = w.source(e, folder, "r5PitchBlob")
    w.need(w.sha(lower) == inputs["r5.json"] and
           w.sha(profile) == report["lumbopelvic"]["profileSha256"], "r5-inputs")
    stance = parse(lower)["frames"][0]
    candidate = parse(profile)["rows"]["candidate"][0]
    w.need(stance["t"] == candidate["t"] == 0 and
           stance["pelvis_drop_mm"] == candidate["drop_mm"] == stance["pelvis"]["trunk_pitch_deg"] == 0,
           "r5-placement")
    # Exact par binding and synchronized lower/LP2 fields only. No w.forward or d.read_donor.
    (center, pitch), motion, clock, _, _ = w.tracks(e, folder)
    d.binding.check_clock(clock)
    return w.canonical(dict(
        sequence=name, edges=edges[:2], axes=e["axes"], units=e["units"], layout=e["matrixLayout"],
        donorSacrum=bodies["sacrum"].T.ravel().tolist(), socketM=side["centerM"],
        pelvisRest=rest, pelvisPlaced=placed, planeNormal=normal,
        r5RightM=stance["pelvis"]["hip_centre_right"], r5MidM=center.tolist(), r5PitchDeg=pitch,
        clock=clock, drive=[dict(midM=h.tolist(), pitchDeg=angle) for h, angle in motion]))
