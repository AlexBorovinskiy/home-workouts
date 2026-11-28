"""OpenSim reference comparison. Only its native model and rigid foot transforms are used."""
import argparse
import json
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import opensim as osim
from scipy.optimize import least_squares
from scipy.spatial import ConvexHull
from scipy.spatial.transform import Rotation


def array(vector):
    return np.array([vector.get(i) for i in range(3)])


def transform(body, state):
    value = body.getTransformInGround(state)
    return array(value.p()), np.array([[value.R().get(i, j) for j in range(3)] for i in range(3)])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("model", type=Path)
    parser.add_argument("geometry", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--peak-lean", type=float, required=True, help="Peak trunk target in degrees from the initial feasible solve")
    args = parser.parse_args()
    model = osim.Model(str(args.model))
    baseline = model.initSystem()
    model.assemble(baseline)
    model.realizePosition(baseline)
    coordinates = model.getCoordinateSet()
    bodies = model.getBodySet()
    names = ["pelvis_tx", "pelvis_ty", "pelvis_tz", "pelvis_tilt", "pelvis_list", "pelvis_rotation", "lumbar_extension"]
    sides = ("r", "l")
    names += [f"{joint}_{s}" for s in sides for joint in
              ("hip_flexion", "hip_adduction", "hip_rotation", "ankle_angle", "subtalar_angle")]
    names = [name for name in names if not coordinates.get(name).getLocked(baseline)]
    coords = [coordinates.get(name) for name in names]
    knees = [coordinates.get("knee_angle_" + side) for side in sides]
    feet = [bodies.get(kind + "_" + side) for side in sides for kind in ("calcn", "toes")]
    targets = [transform(foot, baseline) for foot in feet]
    initial = np.array([q.getValue(baseline) for q in coords])
    lower = np.array([q.getRangeMin() for q in coords])
    upper = np.array([q.getRangeMax() for q in coords])
    foot_points = []
    for side in sides:
        for kind, suffix in (("calcn", "foot"), ("toes", "bofoot")):
            doc = ET.parse(args.geometry / f"{side}_{suffix}.vtp")
            points = np.fromstring(doc.find("./PolyData/Piece/Points/DataArray").text, sep=" ").reshape(-1, 3)
            position, rotation = transform(bodies.get(f"{kind}_{side}"), baseline)
            foot_points.append(points @ rotation.T + position)
    ground = min(points[:, 1].min() for points in foot_points)
    plantar = np.concatenate([p[p[:, 1] < ground + .005] for p in foot_points])
    hull = ConvexHull(plantar[:, [0, 2]])
    normals = hull.equations[:, :2]
    offsets = hull.equations[:, 2]
    # Centroid target stabilizes the inverse solve. Support margin is checked
    # independently against the convex hull of the fixed source bone samples.
    support_center = plantar[:, [0, 2]].mean(axis=0)
    initial_com = array(model.calcMassCenterPosition(baseline))[[0, 2]]

    def pose(values, angle):
        state = osim.State(baseline)
        for q, val in zip(coords, values):
            q.setValue(state, float(val), False)
        for q in knees:
            q.setValue(state, float(angle), False)
        model.assemble(state)
        model.realizePosition(state)
        foot_transforms = [transform(foot, state) for foot in feet]
        xyz = np.array([p-p0 for (p, _), (p0, _) in zip(foot_transforms, targets)])
        rotation = np.array([Rotation.from_matrix(r0.T @ r).as_rotvec()
                             for (_, r), (_, r0) in zip(foot_transforms, targets)])
        com = array(model.calcMassCenterPosition(state))
        margin = -(normals @ com[[0, 2]] + offsets).max()
        trunk = transform(bodies.get("torso"), state)[1][:, 1]
        lean = np.arctan2(trunk[0], trunk[1])
        return state, xyz, rotation, com, float(margin), lean

    previous = initial
    results = []
    for phase, angles in (("descent", range(0, 91, 5)), ("ascent", range(85, -1, -5))):
        for degrees in angles:
            phase_fraction = degrees / 90
            central = initial_com + (support_center - initial_com) * phase_fraction
            theta = np.deg2rad(degrees)
            target_lean = np.deg2rad(args.peak_lean) * phase_fraction

            def residual(values):
                _, xyz, rotation, com, margin, lean = pose(values, theta)
                change = values - previous
                neutral_bias = values - initial
                return np.r_[1000 * xyz.ravel(), 100 * rotation.ravel(), 100 * (lean - target_lean),
                             10 * (com[[0, 2]] - central), 30 * max(0, -margin),
                             2 * change, .15 * neutral_bias,
                             .4 * neutral_bias[4:6]]

            values_array = initial.copy()
            if degrees != 0:
                lo, hi = lower.copy(), upper.copy()
                if phase == "descent":
                    hi[1] = previous[1]
                else:
                    lo[1], hi[1] = previous[1], initial[1]
                # A locked height at the endpoint is kept fixed while the
                # remaining coordinates are still solved.
                free = lo < hi
                values_array = np.clip(previous, lo, hi)
                def constrained_residual(values):
                    candidate = values_array.copy()
                    candidate[free] = values
                    return residual(candidate)
                values_array[free] = least_squares(
                    constrained_residual, values_array[free], bounds=(lo[free], hi[free]),
                    max_nfev=45, diff_step=.0001
                ).x
            state, xyz, rotation, com, margin, lean = pose(values_array, theta)
            values = dict(zip(names, map(float, values_array)))
            points = {n: transform(bodies.get(n), state)[0].tolist() for n in
                      ("pelvis", "torso", *(f"{body}_{s}" for s in sides for body in ("femur", "tibia", "talus", "calcn", "toes")))}
            tibial_angles = []
            for s in sides:
                lower_leg = np.asarray(points[f"tibia_{s}"]) - points[f"talus_{s}"]
                tibial_angles.append(float(np.rad2deg(np.arctan2(lower_leg[0], lower_leg[1]))))
            foot_drift = float(1000 * np.linalg.norm(xyz, axis=1).max())
            foot_rotation = float(np.rad2deg(np.linalg.norm(rotation, axis=1).max()))
            report = {
                "phase": phase, "kneeDeg": degrees, "pelvisDepthMm": 1000 * (initial[1]-values["pelvis_ty"]),
                "coordinates": values,
                "kneeSolvedDeg": [float(np.rad2deg(q.getValue(state))) for q in knees],
                "maxFootDriftMm": foot_drift, "maxFootRotationDeg": foot_rotation, "comMarginMm": 1000*margin,
                "hipFlexionDeg": [float(np.rad2deg(values[f"hip_flexion_{s}"])) for s in sides],
                "ankleDeg": [float(np.rad2deg(values[f"ankle_angle_{s}"])) for s in sides],
                "shankForwardDeg": tibial_angles, "points": points,
                "torsoLeanDeg": float(np.rad2deg(lean)),
                "withinDiagnosticLimits": foot_drift <= 5 and foot_rotation <= 2 and margin >= 0
                                          and all(abs(q.getValue(state)-theta) < .001 for q in knees),
            }
            results.append(report)
            print(phase, degrees, *(round(report[k], 3) for k in
                                   ("pelvisDepthMm", "comMarginMm", "maxFootDriftMm", "maxFootRotationDeg")), flush=True)
            previous = values_array

    data = {"model": model.getName(), "supportHullXZ": plantar[hull.vertices][:, [0, 2]].tolist(),
            "floorY": float(ground), "frames": results,
            "limits": "Point-sampled native OpenSim reference. Separate model. Bone support hull is a proxy. No dynamics, soft-tissue contact or CT transfer."}
    args.output.write_text(json.dumps(data, indent=2))


if __name__ == "__main__":
    main()
