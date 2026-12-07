import argparse
import hashlib
import json
from pathlib import Path

import numpy as np


parser = argparse.ArgumentParser(description="Compare both wrist paths in the world frame")
parser.add_argument("inputs", type=Path)
parser.add_argument("control", type=Path)
parser.add_argument("candidate", type=Path, nargs="+")
args = parser.parse_args()


def load(folder):
    data = (folder / "replay-data.js").read_bytes()
    prefix = b"window.CT_REPLAY = "
    assert data.startswith(prefix) and data.endswith(b";\n")
    replay = json.loads(data[len(prefix):-2])
    matrices = np.array([row["matrices"] for row in replay["frames"]])
    matrices = matrices.reshape(len(matrices), -1, 4, 4).swapaxes(2, 3)
    return replay, matrices, hashlib.sha256(data).hexdigest()


source, before, source_hash = load(args.control)
body = {json.loads(row["id"])[2]: i for i, row in enumerate(source["meshes"]) if row["id"].startswith("[")}
arms = json.loads((args.inputs / "appendage-reference.json").read_text())["arms"]
right = np.linalg.inv(before[0, body["RA3L"]]) @ np.r_[arms["R"][2], 1]
left = right * [1, 1, -1, 1]
sternum = body["sternum"]
plane = json.loads((args.control / "mvp-report.json").read_text())["thoraxMirror"]["plane"]
normal = np.array(plane["normal"])
reflection = np.eye(4)
reflection[:3, :3] -= 2 * np.outer(normal, normal)
reflection[:3, 3] = 2 * plane["offset_m"] * normal
local_plane = np.linalg.inv(before[0, sternum]) @ reflection @ before[0, sternum]


def wrists(poses):
    return np.stack([poses[:, body["RA3L"]] @ right, poses[:, body["LA3L"]] @ left], axis=1)


original = wrists(before)
clock = [row["t"] for row in source["frames"]]
bottom = next(i for i, row in enumerate(source["frames"]) if "holdUntil" in row)
middle = min(range(bottom), key=lambda i: abs(clock[i] - clock[bottom] / 2))
depth = np.array([row["pelvisDropMm"] for row in source["frames"]])
deep = depth >= .6 * depth.max()
reports = []
for folder in args.candidate:
    replay, poses, hash_value = load(folder)
    assert [row["t"] for row in replay["frames"]] == clock and replay["meshes"] == source["meshes"]
    current = wrists(poses)
    mirror = poses[:, sternum] @ local_plane @ np.linalg.inv(poses[:, sternum])
    mirror_error = np.linalg.norm((mirror @ current[:, 0, :, None])[:, :3, 0] - current[:, 1, :3], axis=1)
    absolute_pair_mismatch = np.linalg.norm((mirror @ original[:, 0, :, None])[:, :3, 0] - original[:, 1, :3], axis=1)
    shift = 1000 * (current[:, :, :3] - original[:, :, :3])
    distance = np.linalg.norm(shift, axis=2)
    reports.append({
        "candidate": folder.name, "motionSha256": hash_value,
        "maxMirrorErrorMm": 1000 * float(mirror_error.max()),
        "maxWorldShiftFrom60PercentDepthMm": float(distance[deep].max()),
        "bottomMinEqualSideShiftForReflectedOriginalPairMm": 500 * float(absolute_pair_mismatch[bottom]),
        "samplePoses": [
            {"frame": i, "time": clock[i], "rightDeltaMm": shift[i, 0].tolist(),
             "leftDeltaMm": shift[i, 1].tolist(), "rightShiftMm": float(distance[i, 0]),
             "leftShiftMm": float(distance[i, 1])}
            for i in [0, middle, bottom, len(clock) - 1]
        ],
    })
print(json.dumps({
    "sourceMotionSha256": source_hash, "frames": len(clock),
    "landmark": "Archived right wrist anchor in the lunate mesh; reflected local anchor on the left",
    "worldAxes": ["anterior", "up", "right"], "comparisons": reports,
}, indent=2))
