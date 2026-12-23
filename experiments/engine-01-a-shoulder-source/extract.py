"""Extract only the six C05 placements, identity evidence and missing par A drive fields."""
import argparse
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import sys
from zipfile import ZipFile

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "engine-01-a-c05-witness"))
try:
    import witness as w
finally:
    sys.path.pop(0)

RAMP = "183cf8ec791235d2ee717efc020c150ad0237bbd"
RAMP_SHA = "0322929d3555c591342081c9f1e7eff994a42a9abc8c02337026b174e6591164"
REPORT = "ff3d4290dc0ccb24d32e5ab8895f0c219139470cf3f0dd288d54d3560c51018a"
ASSETS = "07aa4af2bf5b0384054c932edff348c4cf28b1519051da2208b17ad8bcef5220"
UPPER_SHA = "98895f06e505d70dd7129b9e60ca5b18cf4d7fd941a8b34d954ad7109492d1f0"
ROLES = {"left": (129, 130, 42), "right": (131, 132, 72)}
BODIES = ("A_clavicle", "A_scapula", "A1H")


def buffer(item, mirrored):
    """Reproduce the importer's local reflection/winding for hashes only."""
    count = item["positionCount"]
    raw = base64.b64decode(item["positionsF32LE"], validate=True)
    w.need(type(count) is int and count > 0 and len(raw) == 12 * count and
           w.sha(raw) == item["positionsSha256"], "positions")
    xyz = np.frombuffer(raw, dtype="<f4").reshape(count, 3).copy()
    w.need(np.isfinite(xyz).all(), "nonfinite-geometry")
    index = None
    if "indicesLE" in item:
        bits, n = item["indexBits"], item["indexCount"]
        indices = base64.b64decode(item["indicesLE"], validate=True)
        w.need(bits == 16 and 0 < n and n % 3 == 0 and len(indices) == 2*n, "index-format")
        index = np.frombuffer(indices, dtype="<u2").copy()
        w.need(index.max() < count, "index-range")
    else:
        w.need(count % 3 == 0 and not {"indexBits", "indexCount"}.intersection(item), "nonindexed")
    if mirrored:
        xyz[:, 2] *= -1
        corners = index if index is not None else xyz
        corners[1::3], corners[2::3] = corners[2::3].copy(), corners[1::3].copy()
    return dict(count=count, rawXYZ=w.sha(raw), localXYZ=w.sha(xyz.tobytes()),
                indices=None if index is None else
                dict(bits=bits, count=n, raw=w.sha(indices), local=w.sha(index.tobytes())))


def standing(e, folder):
    raw = w.source(e, folder, "c05ShellBlob")
    data = w.member(raw, w.C05_ZIP, 19, "replay-data.js", w.C05_JS)
    w.table(data, e)
    first = data["frames"][0]
    w.need(data["modelRevision"] == 5 and len(data["frames"]) == 337 and
           first["t"] == first["pelvisDropMm"] == 0 and len(first["matrices"]) == 160, "c05-stance")
    roles = []
    for side, slots in ROLES.items():
        for i, slot in enumerate(slots):
            m = data["meshes"][slot]
            role = side[0].upper() + BODIES[i]
            group = "AAH" if i == 2 else "CTShoulder"
            key = json.loads(m["id"])
            w.need(key[:4] == [group, side, role, None] and key[-1] == "mesh" and
                   m["mirrorZ"] is (side == "left") and m["group"] == ("arm" if i == 2 else "shoulder")
                   and m["geometry"] == data["meshes"][ROLES["right"][i]]["id"], "role")
            world = first["matrices"][slot]
            w.need(len(world) == 16 and np.isfinite(world).all(), "c05-placement")
            roles.append(dict(slot=slot, side=side, role=role, mesh=m, world=world))
    w.need(len({tuple(r["world"]) for r in roles}) == 6, "separate-placements")

    with ZipFile(io.BytesIO(raw)) as z:
        report = z.read("mvp-report.json")
        w.need(w.sha(report) == REPORT, "c05-report")
        doc = json.loads(report)
        w.need(doc["motionSha256"] == w.C05_JS and doc["upperAssetManifestSha256"] == ASSETS
               and doc["mode"] == "mvp11-frontal-chain-c05" and doc["frames"] == 337, "upper-lineage")
        # Exact C05 chunk locations. Only the three relevant raw buffers are decoded.
        prefix = b"window.CT_REPLAY.geometry.push("
        for n in (1, 7):
            name = f"ct-geometry-{n:02}.js"
            part = z.read(name)
            w.need(part.startswith(prefix) and part.endswith(b");\n"), "geometry-wrapper")
            for item in json.loads(b"[" + part[len(prefix):-3] + b"]"):
                for row in roles:
                    m = row["mesh"]
                    if m["geometry"] != item["id"]:
                        continue
                    w.need("buffer" not in row, "duplicate-geometry")
                    b = buffer(item, m["mirrorZ"])
                    w.need((b["indices"] is not None) == (m["group"] == "arm"), "indexed-role")
                    row["buffer"] = dict(chunk=name, chunkSha256=w.sha(part), **b)
    w.need(all("buffer" in row for row in roles) and
           len({r["buffer"]["localXYZ"] for r in roles}) == 6, "local-identities")
    return roles


def project(folder, ramp):
    w.need(folder.is_dir() and not folder.is_symlink(), "source-dir")
    e = w.evidence()
    _, _, clock, manifest, _ = w.tracks(e, folder)
    spec = manifest["ramp"]
    w.need(spec == dict(commit=e["lowerOrigin"], blob=RAMP,
                        path="experiments/ankle-recalibration/results/trunk_arms_glideBs3par.json")
           and manifest["sourceCommit"] == manifest["lp"]["commit"] == e["lp2Origin"], "manifest")
    raw = w.read_file(ramp, 1207696, "ramp")
    w.need(hashlib.sha1(b"blob %d\0" % len(raw) + raw).hexdigest() == RAMP and
           w.sha(raw) == RAMP_SHA, "ramp-identity")
    arms = json.loads(raw)
    lp = json.loads(w.source(e, folder, "lp2Blob"))
    ref = json.loads(w.source(e, folder, "r5PitchBlob"))["rows"]["control_95_5"][0]
    w.need(arms["revision"] == 3 and arms["source"] == lp["source"]["frames"] and
           Path(arms["source"]).name == Path(manifest["lower"]["path"]).name and
           Path(lp["source"]["trunk"]).name == Path(spec["path"]).name and
           ref["t"] == 0 and len(ref["shoulder"]) == 2, "source-links")
    rows = [a for a in arms["rows"] if a["schedule"] == "arms_forward_ramp"]
    w.need(len(rows) == len(clock) == len(lp["rows"]["candidate"]) == 571, "key-count")
    max_drop = max(c["pelvisDropMm"] for c in clock)
    drive = []
    for c, arm, row in zip(clock, rows, lp["rows"]["candidate"], strict=True):
        w.need((arm["t"], arm["direction"], arm["drop_mm"], arm.get("hold_until")) ==
               (c["t"], c["phase"], c["pelvisDropMm"], c.get("holdUntil")), "ramp-clock")
        angle = arm["shoulder_flexion_deg"]
        w.need(angle == arm["arm_world_angle_deg"] == 90.0 * c["pelvisDropMm"] / max_drop and
               arm["trunk_pitch_deg"] == row["theta_target_deg"] and len(row["shoulder"]) == 2,
               "ramp-angle-or-anchor")
        # c07s/build.py:70–71 uses LP2, not the same-named point in the ramp.
        drive.append(dict(**c, shoulder=row["shoulder"], worldDeg=angle))
    w.need([i for i, c in enumerate(clock) if "holdUntil" in c] == [285] and
           clock[285]["t"] == 2 and clock[285]["holdUntil"] == 2.5 and clock[-1]["t"] == 4.5,
           "hold")
    for i in range(285):
        a, b = drive[i], drive[-1-i]
        w.need(a["t"] + b["t"] == 4.5 and dict(a, t=b["t"], phase=b["phase"]) == b, "return")
    return w.canonical(dict(schema="engine01.par-shoulder/1", builder=e["builderCommit"],
                            c05=e["c05Commit"], blob=e["c05ShellBlob"], archive=w.C05_ZIP,
                            replay=w.C05_JS, report=REPORT, upperManifest=ASSETS, modelRevision=5,
                            lp2=e["lp2Origin"], r5=e["r5Commit"], table=e["meshTableSha256"],
                            ramp=spec["commit"], rampBlob=RAMP, rampSha256=RAMP_SHA,
                            axes=e["axes"], units=e["units"], layout=e["matrixLayout"],
                            placements=standing(e, folder), referenceShoulder=ref["shoulder"], drive=drive))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(allow_abbrev=False, description=__doc__)
    parser.add_argument("--source-dir", required=True, type=Path)
    parser.add_argument("--ramp", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    try:
        w.need(not args.out.resolve().is_relative_to(HERE.parents[1]), "private-output")
        payload = project(args.source_dir, args.ramp)
        w.need(len(payload) == 95388 and w.sha(payload) == UPPER_SHA, "projection-identity")
        with os.fdopen(os.open(args.out, os.O_WRONLY | os.O_CREAT | os.O_EXCL |
                               getattr(os, "O_BINARY", 0), 0o600), "wb") as dest:
            dest.write(payload)
        print(json.dumps(dict(bytes=len(payload), sha256=w.sha(payload))))
    except w.Reject as exc:
        raise SystemExit(str(exc)) from None
    except (OSError, ValueError):
        raise SystemExit("source-or-output") from None
