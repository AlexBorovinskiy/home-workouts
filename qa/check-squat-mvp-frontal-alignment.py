import argparse
import hashlib
import json
import math
from pathlib import Path

import numpy as np


parser = argparse.ArgumentParser(description="Measure the frontal MVP-12 trial on registered CT surfaces")
parser.add_argument("inputs", type=Path)
parser.add_argument("control", type=Path)
parser.add_argument("candidate", type=Path)
args = parser.parse_args()


def load_replay(directory):
    script = (directory / "replay-data.js").read_text()
    prefix = "window.CT_REPLAY = "
    assert script.startswith(prefix) and script.endswith(";\n")
    return json.loads(script[len(prefix):-2])


def poses(replay):
    matrices = np.array([frame["matrices"] for frame in replay["frames"]], dtype=float)
    return matrices.reshape(len(matrices), -1, 4, 4).swapaxes(2, 3)


def sha256(contents):
    return hashlib.sha256(contents).hexdigest()


control, candidate = [load_replay(folder) for folder in (args.control, args.candidate)]
assert control.keys() == candidate.keys()
assert all(candidate[key] == control[key] for key in control if key != "frames")
assert len(control["frames"]) == len(candidate["frames"]) == 337
for left, right in zip(control["frames"], candidate["frames"], strict=True):
    assert left.keys() == right.keys()
    assert all(right[key] == left[key] for key in left if key != "matrices")
before, after = [poses(replay) for replay in (control, candidate)]
np.testing.assert_array_equal(after[0], after[-1])

assets = json.loads((args.inputs / "upper-assets.json").read_text())["meshes"]
by_body = {row["body"]: row for row in assets}
index = {row["id"]: i for i, row in enumerate(control["meshes"])}
upper = [i for i, row in enumerate(control["meshes"]) if row["group"] in ("arm", "hand", "shoulder")]
lower = []
for i, row in enumerate(control["meshes"]):
    if not row["id"].startswith("["):
        lower.append(i)
        continue
    group, _, body, *_ = json.loads(row["id"])
    if group == "CTPelvis" or body in ("sacrum", "lumbar5"):
        lower.append(i)
assert len(upper) == 64 and len(lower) == 46
np.testing.assert_array_equal(after[:, lower], before[:, lower])

sternum = index[by_body["sternum"]["id"]]
arms_before = np.linalg.inv(before[:, sternum, None]) @ before[:, upper]
arms_after = np.linalg.inv(after[:, sternum, None]) @ after[:, upper]
upper_local_residual = float(np.max(np.abs(arms_after - arms_before)))
assert upper_local_residual < 1e-10
assets_before = sorted(args.control.glob("ct-geometry-*.js"))
for file in assets_before:
    assert sha256(file.read_bytes()) == sha256((args.candidate / file.name).read_bytes())


def center_local(body):
    geometry = by_body[body]
    data = (args.inputs / geometry["positionsFile"]).read_bytes()
    assert sha256(data) == geometry["positionsSha256"]
    points = np.frombuffer(data, dtype="<f4").reshape(-1, 3)
    if geometry["indexCount"]:
        data = (args.inputs / geometry["indicesFile"]).read_bytes()
        assert sha256(data) == geometry["indicesSha256"]
        triangle_indices = np.frombuffer(data, dtype="<u2" if geometry["indexType"] == "u16" else "<u4")
        points = points[triangle_indices]
    return np.r_[points.mean(axis=0, dtype=np.float64), 1.0]


bodies = ["lumbar5", "lumbar4", "lumbar3", "lumbar2", "lumbar1",
          "thoracic12", "thoracic9", "thoracic5", "thoracic1", "cerv1", "skull"]
centers = {}
for name in bodies:
    slot = index[by_body[name]["id"]]
    local = center_local(name)
    centers[name] = {label: (frames[0, slot] @ local)[:3].tolist()
                     for label, frames in (("before", before), ("after", after))}

report = json.loads((args.control / "mvp-report.json").read_text())
plane = report["thoraxMirror"]["plane"]
initial_normal = np.array(plane["normal"])
thorax_delta = after[0, sternum] @ np.linalg.inv(before[0, sternum])
corrected_normal = thorax_delta[:3, :3] @ initial_normal
plane_point = initial_normal * plane["offset_m"]
corrected_point = thorax_delta[:3, :3] @ plane_point + thorax_delta[:3, 3]


def roll(normal):
    return math.degrees(math.atan2(-normal[1], normal[2]))


def plane_at_t1_mm(normal, origin, t1):
    return 1000 * (np.dot(normal, origin) - normal[0] * t1[0] - normal[1] * t1[1]) / normal[2]


def axis_row(body):
    return {side: 1000 * centers[body][side][2] for side in ("before", "after")}


t1, head = [axis_row(body) for body in ("thoracic1", "skull")]
roll_degrees = {"before": roll(initial_normal), "after": roll(corrected_normal)}
result = {
    "sourceMotionSha256": sha256((args.control / "replay-data.js").read_bytes()),
    "candidateMotionSha256": sha256((args.candidate / "replay-data.js").read_bytes()),
    "frames": len(after),
    "checkedGeometryChunks": len(assets_before),
    "exactLowerMatricesPerFrame": len(lower),
    "checkedArmAndGirdleMatricesPerFrame": len(upper),
    "maxSternumLocalArmMatrixDelta": upper_local_residual,
    "exactStandingReturn": True,
    "centroidConvention": "Mean of the original CT triangle corners",
    "centroidZMm": {body: axis_row(body) for body in bodies},
    "t1LevelPlaneZMm": {
        "before": plane_at_t1_mm(initial_normal, plane_point, centers["thoracic1"]["before"]),
        "after": plane_at_t1_mm(corrected_normal, corrected_point, centers["thoracic1"]["after"]),
    },
    "thoraxRollDeg": roll_degrees,
    "meetsFrontalTargets": abs(t1["after"]) <= 10 and abs(head["after"]) <= 10 and abs(roll_degrees["after"]) <= 1,
}
print(json.dumps(result, indent=2))
