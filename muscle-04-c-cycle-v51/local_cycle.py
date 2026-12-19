"""Complement the preregistered world measurements with the TRAINER #7857854637 convention."""
import numpy as np

from cycle_io import HEADS, ci, require
from geometry import mm
from metrics5 import table


def frame(pose):
    mat = np.reshape(pose["body_to_world"]["tibia"], (4, 4), order="F")
    require(np.array_equal(mat[3], [0, 0, 0, 1]), "tibia-affine")
    return mat[:3, :3], 1000*mat[:3, 3]


def sample(study, sid, k):
    rotation, offset = frame(study.poses[sid])
    raw = mm(study.states[sid]["C"][k])
    final = mm(study.states[sid]["F64"][k])
    return ((raw-offset) @ rotation, (final-offset) @ rotation, (final-raw) @ rotation)


def local(study):
    result = {}
    for label, series in study.temporal["F64"].items():
        records = result[label] = []
        for z in series:
            k, a, b = z["head"], z["left"], z["right"]
            x, y, d = (v-u for u, v in zip(sample(study, a, k), sample(study, b, k), strict=True))
            err = float(np.max(np.abs(y-x-d)))
            lx, ly, ld = [np.linalg.norm(delta, axis=1) for delta in (x, y, d)]
            sx, sy, sd = [float(np.sqrt(np.mean(row*row))) for row in (lx, ly, ld)]
            i, j = int(ld.argmax()), z["peak_change_id"]
            records.append(dict(left=a, right=b, phase=z["phase"], head=k, dt_s=z["dt_s"],
                                identity_error_mm=err, raw_rms_mm=sx, final_rms_mm=sy, delta_rms_mm=sd,
                                rms_ratio=sd/sx if sx else None, max_delta_mm=float(ld[i]), local_id=i,
                                max_secant_mm_per_s=float(ld[i]/z["dt_s"]),
                                world_id=j, raw_at_world_mm=float(lx[j]), final_at_world_mm=float(ly[j]),
                                delta_at_world_mm=float(ld[j])))
    return result


def csv(measures):
    return table([dict(sequence=which, **line) for which, rows in measures.items() for line in rows])
