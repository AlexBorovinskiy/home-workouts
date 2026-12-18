"""Why a rigid display closure is not a cross-knee attachment or tendon length."""
import argparse
import json
from pathlib import Path

import numpy as np

from verify_pop import POP, inspect, matrix, halfway, require, samples


def compare(model, extra):
    # Start with the actual upper closing vertex of the illustration. A
    # synthetic copy coincides at t=0 and subsequently follows the femur.
    # The copy is not placed on the femoral surface or added to the scene.
    p = np.r_[extra["profiles"][POP][0]["local"], 1.]
    frames = model["frames"]
    t_slot, f_slot = (model["bodies"].index(k) for k in ("tibia", "femur"))
    t0, f0 = (matrix(frames[0]["matrices"][slot]) for slot in (t_slot, f_slot))
    same = np.linalg.solve(t0, t0 @ p)
    witness = np.linalg.solve(f0, t0 @ p)
    peak, peak_time, control, residual = 0., 0., 0., 0.
    fixed = {}
    count = 0
    for i, mid, _, time in samples(frames, False):
        count += 1
        a = frames[i]["matrices"]
        tibia, femur = (halfway(a[k], frames[i+1]["matrices"][k]) if mid else matrix(a[k])
                        for k in (t_slot, f_slot))
        tip = tibia @ p
        # World-space distances in mm. Retain the matrix scale rather
        # than assuming a local length is automatically a world length.
        distance = 1000*np.linalg.norm((tip-femur @ witness)[:3])
        control = max(control, 1000*np.linalg.norm((tip-tibia @ same)[:3]))
        local_delta = np.linalg.solve(femur, tip) - witness
        check = 1000*np.linalg.norm(femur[:3, :3] @ local_delta[:3])
        residual = max(residual, abs(check-distance))
        require(np.isfinite([distance, check, control]).all(), "nonfinite rigid-copy test")
        if not mid and i in (0, 154, 308):
            fixed[i] = float(distance)
        if distance > peak:
            peak, peak_time = float(distance), time
    require(count == 617 and fixed[0] == fixed[308] and fixed[154] > fixed[0], "rigid-copy cycle")
    return dict(samples=count, maxSeparationMm=peak, peakTimeS=peak_time,
                bottomMm=fixed[154], returnMm=fixed[308], sameBoneControlMm=float(control),
                worldVsLocalErrorMm=float(residual),
                interpretation="two coincident-at-rest display points, no attachment, length or tension")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original", type=Path)
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()
    _, _, model, extra, _ = inspect(args.original, args.archive)
    print(json.dumps(compare(model, extra), indent=2))
