"""Reproduce the unscaled Rajagopal / 12-marker e09 feasibility check."""
import argparse
import hashlib
import io
from pathlib import Path

import numpy as np
import opensim as osim

RETURN_FRAMES = (0, 58, 116, 174, 232)
MARKER_MAP = {
    "LASI": 23, "RASI": 24, "LPSI": 25, "RPSI": 26,
    "LLFC": 28, "LLMAL": 30, "LCAL": 31, "LTOE": 32,
    "RLFC": 34, "RLMAL": 36, "RCAL": 37, "RTOE": 38,
}
COORDINATES = (
    "pelvis_tilt", "hip_flexion_r", "hip_flexion_l", "knee_angle_r",
    "knee_angle_l", "ankle_angle_r", "ankle_angle_l",
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("positions", type=Path)
    parser.add_argument("model", type=Path)
    args = parser.parse_args()
    raw = args.positions.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == "cd0eea1102bf245dc9070102696be11c1c1de769bb7e40ea28d0bf5f942cfbf4"
    assert hashlib.sha256(args.model.read_bytes()).hexdigest() == "8f30d0b64750b87eb7f705907862590535212b4afd7e919faa3fd7d1683d22ec"
    raw_positions = np.loadtxt(io.BytesIO(raw), delimiter=",")
    assert raw_positions.shape == (233, 117) and np.isfinite(raw_positions).all()
    positions = raw_positions.reshape(-1, 39, 3) / 1000
    standing = positions[0]
    up = np.array([0, 0, 1])
    forward = standing[[32, 38]].mean(axis=0) - standing[[31, 37]].mean(axis=0)
    forward[2] = 0
    forward /= np.linalg.norm(forward)
    right = np.cross(forward, up)
    source_to_canonical = np.stack([forward, up, right])
    origin = standing[[31, 32, 37, 38]].mean(axis=0)
    origin[2] = 0
    targets = (positions[:, list(MARKER_MAP.values())] - origin) @ source_to_canonical.T

    osim.Logger.setLevelString("error")
    model = osim.Model(str(args.model.resolve()))
    state = model.initSystem()
    table = osim.TimeSeriesTableVec3()
    table.setColumnLabels(list(MARKER_MAP))
    for i, frame in enumerate(targets):
        row = osim.RowVectorVec3(len(MARKER_MAP), osim.Vec3(0))
        for j, point in enumerate(frame):
            row[j] = osim.Vec3(*point)
        table.appendRow(i / 100, row)
    weights = osim.SetMarkerWeights()
    markers = osim.MarkersReference(table, weights)
    solver = osim.InverseKinematicsSolver(model, markers, osim.SimTKArrayCoordinateReference())
    solver.setAccuracy(1e-5)
    solver.assemble(state)
    assert solver.getNumMarkersInUse() == len(MARKER_MAP)
    coords = model.getCoordinateSet()
    errors = []
    for i in range(len(targets)):
        state.setTime(i / 100)
        solver.track(state)
        errors.append([solver.computeCurrentMarkerError(name) for name in MARKER_MAP])
        if i in RETURN_FRAMES:
            degrees = {name: round(float(np.degrees(coords.get(name).getValue(state))), 3)
                       for name in COORDINATES}
            print("pose", i, degrees)
    errors = np.array(errors) * 1000
    print("OpenSim", osim.GetVersion(), "markers", solver.getNumMarkersInUse())
    print("source_to_canonical", source_to_canonical.tolist(), "origin M", origin.tolist())
    print("RMSE MM", float(np.sqrt(np.mean(errors ** 2))), "max MM", float(errors.max()))
    print("RMSE MM by marker", dict(zip(MARKER_MAP, np.sqrt(np.mean(errors ** 2, axis=0)).tolist())))


if __name__ == "__main__":
    main()
