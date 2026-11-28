"""Reassemble between the solved native poses and measure support."""
import argparse
import json
from pathlib import Path

import numpy as np
import opensim as osim
from scipy.spatial import ConvexHull
from scipy.spatial.transform import Rotation

from solve_rajagopal_squat_reference import array, transform


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("model", type=Path)
    parser.add_argument("report", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    data = json.loads(args.report.read_text())
    model = osim.Model(str(args.model))
    baseline = model.initSystem()
    model.assemble(baseline)
    model.realizePosition(baseline)
    bodies, coords = model.getBodySet(), model.getCoordinateSet()
    feet = [bodies.get(f"{part}_{side}") for side in ("r", "l") for part in ("calcn", "toes")]
    reference = [transform(foot, baseline) for foot in feet]
    hull = ConvexHull(np.asarray(data["supportHullXZ"]))
    rows = []
    for index, (before, after) in enumerate(zip(data["frames"], data["frames"][1:])):
        for fraction in (.25, .5, .75):
            pose = osim.State(baseline)
            for name, start in before["coordinates"].items():
                end = after["coordinates"][name]
                coords.get(name).setValue(pose, start + fraction * (end - start), False)
            knee = before["kneeDeg"] + fraction * (after["kneeDeg"] - before["kneeDeg"])
            for side in ("r", "l"):
                coords.get(f"knee_angle_{side}").setValue(pose, np.deg2rad(knee), False)
            model.assemble(pose)
            model.realizePosition(pose)
            actual = [transform(foot, pose) for foot in feet]
            drift = max(np.linalg.norm(p - p0) for (p, _), (p0, _) in zip(actual, reference))
            roll = max(Rotation.from_matrix(r0.T @ r).magnitude()
                       for (_, r), (_, r0) in zip(actual, reference))
            com = array(model.calcMassCenterPosition(pose))[[0, 2]]
            margin = -(hull.equations[:, :2] @ com + hull.equations[:, 2]).max()
            rows.append({"afterKey": index, "fraction": fraction, "kneeDeg": knee,
                         "driftMm": float(1000 * drift), "rotationDeg": float(np.rad2deg(roll)),
                         "marginMm": float(1000 * margin)})
    result = {"sampleCount": len(rows), "maxDriftMm": max(r["driftMm"] for r in rows),
              "maxRotationDeg": max(r["rotationDeg"] for r in rows),
              "minMarginMm": min(r["marginMm"] for r in rows), "samples": rows}
    args.output.write_text(json.dumps(result, indent=2))
    print({k: v for k, v in result.items() if k != "samples"})
    if result["maxDriftMm"] > 5 or result["maxRotationDeg"] > 2 or result["minMarginMm"] < 0:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
