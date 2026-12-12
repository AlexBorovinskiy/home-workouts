"""Verify source identity and every exported lower-body matrix before browser QA."""
import io
import json
from pathlib import Path
import sys
from zipfile import ZipFile
from build import BASE, blob, source


def payload(archive):
    script = archive.read("replay-data.js")
    return json.loads(script[script.index(b"{"):script.rindex(b"}")+1])


with ZipFile(io.BytesIO(blob(BASE,"frontal-chain-c05/squat-r5-frontal-c05.zip"))) as base, ZipFile(Path(sys.argv[1])) as trial:
    control, data = payload(base), payload(trial)
    assert control["meshes"] == data["meshes"]
    assert base.namelist() == trial.namelist()
    changed = [name for name in base.namelist() if base.read(name) != trial.read(name)]
    assert set(changed) == {"index.html","replay-data.js","mvp-report.json"}
    legs = source("squat_frames_tripod_sup")
    assert data["floorY"] == legs["floor"]["y_m"]
    assert len(legs["frames"]) == len(data["frames"]) == 309
    for frame, row in zip(data["frames"], legs["frames"], strict=True):
        assert frame["t"] == row["t"] and frame.get("holdUntil") == row.get("hold_until")
        for matrix, mesh in zip(frame["matrices"][:42], data["meshes"][:42], strict=True):
            bones = row["bones_left" if mesh["mirrorZ"] else "bones_right"]
            assert matrix == bones.get(mesh["geometry"], bones["forefoot"])
    print("PASS: 12,978 lower matrices, floor, clock, hold, 160-mesh inventory, 13 geometry shards and viewer")
