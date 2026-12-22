"""Project only the public c05 reference and LP2 source fields into the local Node pipe."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine-01-a-c05-witness"))
try:
    import witness as w
finally:
    sys.path.pop(0)

LEVELS = ("L5-S1", "L4-L5", "L3-L4", "L2-L3", "L1-L2")
SLOTS = (107, *range(102, 107), *range(108, 120), *range(135, 160))


def fields(row, mid):
    return dict(mid=mid.tolist(), pitch=row["pelvis_pitch_deg"], s1=row["S1"],
                levels=[row["lumbar_levels_deg"][j] for j in LEVELS],
                l1=row["L1"], up=row["trunk_up_deg"])


def project(folder=None):
    folder = Path(folder) if folder else None
    w.need(folder is None or (folder.is_dir() and not folder.is_symlink()), "source-dir")
    e = w.evidence()
    # Existing witness verifies par_sources, par_binding, blob identities and the paired clock.
    (hip, angle), track, clock, manifest, binding = w.tracks(e, folder)
    w.need(manifest["sourceCommit"] == manifest["lp"]["commit"] == e["lp2Origin"]
           and manifest["lower"]["commit"] == e["lowerOrigin"], "par-snapshot")
    lp = json.loads(w.source(e, folder, "lp2Blob"))
    ref = json.loads(w.source(e, folder, "r5PitchBlob"))["rows"]["control_95_5"][0]
    w.need(ref["pelvis_pitch_deg"] == angle and ref["t"] == 0, "r5-row")
    geom = lp["params"]["geometry"]
    drive = []
    for (mid, pitch), row in zip(track, lp["rows"]["candidate"], strict=True):
        w.need(pitch == row["pelvis_pitch_deg"], "lp2-angle")
        drive.append(fields(row, mid))

    # 368d3b45 c07s/build.py:46–50 names this placement. No other c05 time is used.
    data = w.member(w.source(e, folder, "c05ShellBlob"), w.C05_ZIP, 19, "replay-data.js", w.C05_JS)
    w.table(data, e)
    start = data["frames"][0]
    w.need(len(data["frames"]) == 337 and start["t"] == start["pelvisDropMm"] == 0, "c05-stance")
    placement = {}
    for slot in SLOTS:
        mesh = data["meshes"][slot]
        label, side = json.loads(mesh["id"])[2:4]
        w.need(mesh["group"] == ("spine" if slot < 120 else "thorax") and side is None and
               mesh["id"] == mesh["geometry"] and mesh["mirrorZ"] is False, "c05-id")
        placement[slot] = dict(label=label, id=mesh["id"], world=start["matrices"][slot])
    return w.canonical(dict(builder=e["builderCommit"], lp2=e["lp2Origin"], c05=e["c05Commit"],
                            r5=e["r5Commit"], parSha=binding["replaySha256"], table=e["meshTableSha256"],
                            axes=e["axes"], layout=e["matrixLayout"], units=e["units"],
                            direction=geom["lumbar_dir0"], length=geom["lumbar_len_m"],
                            reference=fields(ref, hip), placement=placement, clock=clock, drive=drive))


def pipe(folder):
    try:
        sys.stdout.buffer.write(project(folder))
    except w.Reject as exc:
        raise SystemExit(str(exc)) from None
