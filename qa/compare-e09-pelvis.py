"""Compare the pinned UI-PRMD e09 pelvis marker frame to CT virtual markers."""

import argparse
import hashlib
import io
import json
from pathlib import Path

import numpy as np


TRIAL_SHA256 = "cd0eea1102bf245dc9070102696be11c1c1de769bb7e40ea28d0bf5f942cfbf4"
MARKER_ORDER = ["LASI", "RASI", "LPSI", "RPSI"]


def relative_rotation(points):
    right = points[:, 1] - points[:, 0]
    anterior = (points[:, 0] + points[:, 1] - points[:, 2] - points[:, 3]) / 2

    def normalize(vectors):
        lengths = np.linalg.norm(vectors, axis=1)
        if not np.all(np.isfinite(lengths) & (lengths > 0)):
            raise ValueError("Degenerate or non-finite pelvis marker frame")
        return vectors / lengths[:, None]

    right = normalize(right)
    superior = normalize(np.cross(right, anterior))
    frames = np.stack((right, np.cross(superior, right), superior), axis=2)
    return frames[0].T @ frames


def angle_deg(rotations):
    cosine = (np.trace(rotations, axis1=-2, axis2=-1) - 1) / 2
    return np.degrees(np.arccos(np.clip(cosine, -1, 1)))


def compare(raw, ct):
    if hashlib.sha256(raw).hexdigest() != TRIAL_SHA256:
        raise ValueError("Expected the pinned UI-PRMD v1.0 m01_s02_e09 file")
    data = np.loadtxt(io.BytesIO(raw), delimiter=",")
    if data.shape != (233, 117) or not np.isfinite(data).all():
        raise ValueError("Expected 233 frames of 39 finite XYZ points")

    if ct["markerOrder"] != MARKER_ORDER or not ct["landmarkDefinition"].strip():
        raise ValueError("Specify homologous CT virtual markers in LASI, RASI, LPSI, RPSI order")
    rows = ct["frames"]
    times = np.arange(233) / 100
    if not 0 < len(rows) <= len(times):
        raise ValueError("Expected a CT trajectory starting at source frame zero")
    if not np.array_equal([row["t"] for row in rows], times[:len(rows)]):
        raise ValueError("CT timestamps must follow the original 100 Hz grid without gaps")
    virtual = np.asarray([row["markers"] for row in rows], dtype=float)
    if virtual.shape != (len(rows), 4, 3) or not np.isfinite(virtual).all():
        raise ValueError("Expected four finite CT virtual-marker XYZ points per frame")

    source = relative_rotation(data.reshape(-1, 39, 3)[:, 23:27])
    rig = relative_rotation(virtual)
    error = angle_deg(source[:len(rows)].transpose(0, 2, 1) @ rig)
    source_angle = angle_deg(source)
    rig_angle = angle_deg(rig)
    return {
        "trialId": "m01_s02_e09",
        "sourceSha256": TRIAL_SHA256,
        "ctLandmarkDefinition": ct["landmarkDefinition"],
        "evaluatedFrameCount": len(rows),
        "sourceFrameCount": len(times),
        "unevaluatedTimestamps": times[len(rows):].tolist(),
        "geodesicRmseDeg": float(np.sqrt(np.mean(error ** 2))),
        "geodesicMaxDeg": float(error.max()),
        "frames": [
            {
                "t": float(t),
                "sourceRelativeRotation": source[i].tolist(),
                "sourceAngleDeg": float(source_angle[i]),
                "ctRelativeRotation": rig[i].tolist() if i < len(rows) else None,
                "ctAngleDeg": float(rig_angle[i]) if i < len(rows) else None,
                "geodesicErrorDeg": float(error[i]) if i < len(rows) else None,
            }
            for i, t in enumerate(times)
        ],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("raw", type=Path)
    parser.add_argument("ct", type=Path)
    args = parser.parse_args()
    print(json.dumps(compare(args.raw.read_bytes(), json.loads(args.ct.read_text())), indent=2))
