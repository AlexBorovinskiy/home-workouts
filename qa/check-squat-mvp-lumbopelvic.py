"""Measure hip contact proxies and world wrist trajectories on the exported CT meshes."""

import argparse
import base64
import hashlib
import json
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree


def load_player(folder):
    raw = (folder / "replay-data.js").read_bytes()
    prefix = b"window.CT_REPLAY = "
    assert raw.startswith(prefix) and raw.endswith(b";\n")
    replay = json.loads(raw[len(prefix):-2])
    sha = hashlib.sha256(raw).hexdigest()
    assert sha == json.loads((folder / "mvp-report.json").read_text())["motionSha256"]
    poses = np.asarray([frame["matrices"] for frame in replay["frames"]])
    return replay, poses.reshape(len(poses), -1, 4, 4).swapaxes(2, 3), sha


def verified_buffer(row, field, checksum, dtype):
    data = base64.b64decode(row[field])
    assert hashlib.sha256(data).hexdigest() == row[checksum]
    return np.frombuffer(data, dtype=dtype)


def surfaces(folder, meshes):
    wanted = {row["geometry"] for row in meshes}
    shapes = {}
    for path in sorted(folder.glob("ct-geometry-*.js")):
        text = path.read_text().strip()
        prefix = "window.CT_REPLAY.geometry.push("
        assert text.startswith(prefix) and text.endswith(");")
        for row in json.loads("[" + text[len(prefix):-2] + "]"):
            if row["id"] not in wanted:
                continue
            xyz = verified_buffer(row, "positionsF32LE", "positionsSha256", "<f4").reshape(-1, 3)
            if "indicesLE" in row:
                index = verified_buffer(row, "indicesLE", "indicesSha256", {16: "<u2", 32: "<u4"}[row["indexBits"]])
                xyz = xyz[index]
            triangle = xyz.reshape(-1, 3, 3).astype(float)
            keys = np.round(triangle.reshape(-1, 3) * 1e6).astype(int)
            points, inverse = np.unique(keys, axis=0, return_inverse=True)
            normals = np.zeros_like(points, dtype=float)
            face_normals = np.cross(triangle[:, 1] - triangle[:, 0], triangle[:, 2] - triangle[:, 0])
            for corner in range(3):
                np.add.at(normals, inverse[corner::3], face_normals)
            normals /= np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-15)
            shapes[row["id"]] = (points / 1e6, normals)
    assert set(shapes) == wanted
    return [(shapes[row["geometry"]] if not row["mirrorZ"] else
             tuple(values * [1, 1, -1] for values in shapes[row["geometry"]])) for row in meshes]


def signed_nearest(gap, delta, normals):
    return np.where(np.einsum("ij,ij->i", delta, normals) < 0, -gap, gap)


def hip_gaps(matrices, centres, femur, pelvis):
    a, na = femur
    b, nb = pelvis
    tree_a, tree_b = cKDTree(a), cKDTree(b)
    result = []
    for (fem_pose, pel_pose), centre in zip(matrices, centres, strict=True):
        rel = np.linalg.solve(pel_pose, fem_pose)
        a_to_b = a @ rel[:3, :3].T + rel[:3, 3]
        gap_a, near_a = tree_b.query(a_to_b, distance_upper_bound=.035)
        in_a = gap_a < .015
        b_to_a = (b - rel[:3, 3]) @ rel[:3, :3]
        gap_b, near_b = tree_a.query(b_to_a, distance_upper_bound=.015)
        in_b = np.isfinite(gap_b)
        assert in_a.any() and in_b.any()
        art = min(signed_nearest(gap_a[in_a], a_to_b[in_a] - b[near_a[in_a]], nb[near_a[in_a]]).min(),
                  signed_nearest(gap_b[in_b], b_to_a[in_b] - a[near_b[in_b]], na[near_b[in_b]]).min())
        local_centre = np.linalg.solve(fem_pose, np.r_[centre, 1])[:3]
        neck = np.linalg.norm(a - local_centre, axis=1) > .028
        clearance = gap_a[neck].min()
        if not np.isfinite(clearance):
            clearance = tree_b.query(a_to_b[neck])[0].min()
        result.append([float(art * 1000), float(clearance * 1000)])
    return np.asarray(result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("control", "candidate", "fitted", "inputs", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    base, before, base_sha = load_player(args.control)
    new, after, new_sha = load_player(args.candidate)
    fit, fitting, _ = load_player(args.fitted)
    assert new["meshes"] == base["meshes"] == fit["meshes"]
    assert [row["t"] for row in new["frames"]] == [row["t"] for row in base["frames"]]
    assert np.array_equal(before[0], after[0]) and np.array_equal(after[0], after[-1])
    body = {json.loads(row["id"])[2]: i for i, row in enumerate(base["meshes"]) if row["id"].startswith("[")}
    wrist = json.loads((args.inputs / "appendage-reference.json").read_text())["arms"]["R"][2]
    right_local = np.linalg.solve(fitting[0, body["RA3L"]], np.r_[wrist, 1])
    wrist_locals = np.stack((right_local, right_local * [1, 1, -1, 1]))
    wrist_slots = [body["RA3L"], body["LA3L"]]
    delta = (after[:, wrist_slots] - before[:, wrist_slots]) @ wrist_locals[..., None]
    delta = delta[:, :, :3, 0] * 1000
    length = np.linalg.norm(delta, axis=2)
    lower = [i for i, row in enumerate(base["meshes"]) if not row["id"].startswith("[")]
    assert len(lower) == 42 and np.array_equal(before[:, lower], after[:, lower])
    assert np.array_equal(before[:, wrist_slots, :3, :3], after[:, wrist_slots, :3, :3])
    hips = json.loads((args.inputs / "r5.json").read_text())["frames"]
    bottom = next(i for i, row in enumerate(new["frames"]) if "holdUntil" in row)
    report = {"baselineMotionSha256": base_sha, "motionSha256": new_sha, "frames": len(before),
              "unchangedLowerMeshes": len(lower), "wristMaxDisplacementMm": length.max(axis=0).tolist(),
              "wristBottomDeltaMm": delta[bottom].tolist(), "wristBottomDisplacementMm": length[bottom].tolist(),
              "wristDeltaMmPerFrame": delta.tolist(), "wristAxes": ["anterior", "up", "right"], "hips": {}}
    for side, letter in (("right", "R"), ("left", "L")):
        femur = next(i for i, m in enumerate(base["meshes"]) if m["id"] == "femur-" + letter.lower())
        pelvis = next(i for i, m in enumerate(base["meshes"]) if f"HIP_{side.upper()}.stl" in m["id"])
        points = [row["pelvis"]["hip_centre_" + side] for row in hips]
        shapes = surfaces(args.control, [base["meshes"][femur], base["meshes"][pelvis]])
        report["hips"][side] = {}
        for label, poses in (("baseline", before), ("candidate", after)):
            gaps = hip_gaps(poses[:, [femur, pelvis]], points, *shapes)
            report["hips"][side][label] = {"minimumMm": gaps.min(axis=0).tolist(), "bottomMm": gaps[bottom].tolist(),
                "minimumFrame": gaps.argmin(axis=0).tolist(), "perFrameMm": gaps.tolist()}
    report["hipMetricOrder"] = ["signed nearest-vertex proxy within 15 mm", "unsigned clearance outside 28 mm femoral head sphere"]
    args.output.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
