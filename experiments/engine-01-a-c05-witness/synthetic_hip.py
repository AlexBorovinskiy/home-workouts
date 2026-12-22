"""Procedural noncommuting rotations, in metres. No source files or real measurements."""
import numpy as np
from scipy.spatial.transform import Rotation

import hip_source as hip


def _affine(rotation, origin):
    result = np.eye(4)
    result[:3, :3] = rotation.as_matrix()
    result[:3, 3] = origin
    return result


def example(driver_type):
    # Expected world poses are generated with quaternion products and point action,
    # independently of the factor matrix reader, map expansion and CT composition.
    u = np.linspace(0., 1., 286)
    stance = Rotation.from_euler("yx", [.23, -.08])
    planted = Rotation.from_rotvec(np.column_stack((.3*u*u, -.2*u, .1 + .5*u)))
    knee = Rotation.from_rotvec(np.column_stack((.09*u, .2*u**2, -.85*u)))
    keys = [{"W": _affine(w, [.1*v, -.04, .03]).tolist(),
             "Rf": _affine(k, [.02, -.1*v, .04*v]).tolist()}
            for w, k, v in zip(planted, knee, u, strict=True)]
    factors = dict(schema="claude-producer-factors/1", femur_world="STANCE @ W[k] @ Rf[k] (4x4, row-major here)",
                   STANCE=_affine(stance, [.01, .02, -.03]).tolist(), keys=keys,
                   frame_to_key=[*range(286), *range(284, -1, -1)])
    descent = 2*u**2
    times = np.r_[descent, 4.5-descent[-2::-1]]
    clock = [dict(t=float(t), phase="descent" if t <= 2 else "ascent", pelvisDropMm=float(100*v))
             for t, v in zip(times, np.r_[u, u[-2::-1]], strict=True)]
    clock[285]["holdUntil"] = 2.5

    c = np.array([.03, .12, .09, 1.])
    p = _affine(Rotation.from_euler("x", .13), [-.04, .09, .01])
    f = _affine(Rotation.from_euler("y", -.24), [.01, .24, .02])
    ref = hip.RightHip(np.linalg.solve(p, c), np.linalg.solve(f, c), c, p, f, "synthetic")
    pelvis, offsets, centers, target = [], [], [], []
    for v, q in zip(u, (stance * planted) * knee, strict=True):
        center = np.array([.12*v, .62-.1*v, .09+.004*v])
        shift = np.array([0., 0., .004*v])
        parent = Rotation.from_euler("zx", [.1+.37*v, .14*v])
        pelvis.append(_affine(parent, center-shift-parent.apply(ref.pelvis_local[:3].copy())))
        centers.append(center)
        offsets.append(shift)
        pose = _affine(q, center-q.apply(c[:3].copy()))
        target.append(pose.T.ravel().tolist())

    def cycle(rows):
        return np.asarray(rows + rows[-2::-1])

    driver = driver_type(ref, cycle(pelvis), cycle(offsets), cycle(centers), hip.sha(hip.w.canonical(clock)))
    return factors, clock, driver, target + target[-2::-1]
