"""Synthetic-only moment-arm preflight for the default MTU difference stencil."""

import argparse
import json
import math

import numpy as np

if __package__:
    from .check import geometry
else:
    from check import geometry


CASES = ("collapsed", "near", "moving_via", "scaled_via", "cancellation", "wrap")
USABLE = "USABLE_DIAGNOSTIC_ONLY"


def fixture(name):
    """Identity poses, q=0, positive rotation about +z. Only toy coordinates in metres."""
    if name in ("collapsed", "near"):
        gap = 0. if name == "collapsed" else 1e-8
        # The first and last segments have constant length on different bodies.
        xyz = [[.1, gap, .15], [.1, gap, 0.], [.1, 0., 0.], [.1, 0., -.15]]
        moving = {2, 3}
    elif name == "cancellation":
        xyz = [[.1, 1e-8, 0.], [.1, 0., 0.], [.1, -1e-8, 0.]]
        moving = {1}
    elif name in ("moving_via", "scaled_via", "wrap"):
        scale = 5e-8 if name == "scaled_via" else 1.
        xyz = scale * np.array([[.1, .2, 0.], [.1, 0., 0.], [.1, -.12, .16]])
        moving = {1}
    else:
        raise ValueError("unknown synthetic fixture")
    points = {str(i): dict(body="turn" if i in moving else "base", xyz=x) for i, x in enumerate(xyz)}
    path = list(points)
    if name == "wrap":
        path.insert(1, {"wrap": "unsupported"})
    reg = dict(units="m", points=points, muscles={"toy": dict(path=path)})
    pose = {key: np.eye(4) for key in ("base", "turn")}
    coord = dict(point=np.zeros(3), dir=np.array([0., 0., 1.]), bodies={"turn"})
    return reg, pose, coord


def assess(mtu, reg, pose, coord):
    """Only usable_r_m_per_rad may carry a candidate. The oracle is never substituted."""
    path = reg["muscles"]["toy"]["path"]
    if reg.get("wraps") or any(not isinstance(p, str) for p in path):
        return dict(status="UNSUPPORTED_WRAP", usable_r_m_per_rad=None, diagnostic=None)
    reg = mtu.load_registry(reg)
    mtu.validate(reg, pose)
    length, points, _ = mtu.path_length(reg, "toy", pose)
    # Observe the unmodified default, even when it returns a misleading finite value.
    raw = mtu.moment_arm(reg, "toy", pose, coord)
    h = np.array(sorted(raw["per_step"], reverse=True))
    axis = coord["dir"] / np.linalg.norm(coord["dir"])
    vel = np.cross(axis, points - coord["point"])
    for i, pid in enumerate(path):
        if reg["points"][pid]["body"] not in coord["bodies"]:
            vel[i] = 0.

    segments = []
    reasons = []
    oracle = []
    total_bound = np.zeros_like(h)
    noise_sum = 0.
    for i, (d, dv) in enumerate(zip(np.diff(points, axis=0), np.diff(vel, axis=0))):
        size, speed = math.hypot(*d), math.hypot(*dv)
        row = dict(index=i, length_m=size, relative_speed_m_per_rad=speed)
        segments.append(row)
        if size == 0.:
            row.update(oracle_r_m_per_rad=None, motion_over_length=None, issues=["ZERO_LENGTH"])
            continue

        # Signed virtual work per unit tension, including motion of every via point.
        r = -float((d / size) @ dv)
        oracle.append(r)
        pair = dict(reg, muscles={"toy": dict(path=path[i:i + 2])})
        fd = mtu.moment_arm(pair, "toy", pose, coord)
        samples = np.array([fd["per_step"][step] for step in h])
        error = np.abs(samples - r)
        rho = 2 * np.sin(h / 2) * speed / size
        issues = []
        bound = None
        if np.any(rho >= 1):
            issues.append("STENCIL_CAN_SPAN_SEGMENT")
        else:
            # Local smooth-branch error envelope, see PREFLIGHT.md. No fixed length cutoff.
            scale = size + sum(math.hypot(*p) for p in points[i:i + 2])
            noise = 32 * np.finfo(float).eps * scale / h
            bound = abs(r) * (h*h/6 + rho*h/2 + rho*rho/2) / (1 - rho*h/2) + noise
            if (fd["r"] != samples[-1] or np.any(error > bound)
                    or np.any(np.diff(error) > noise[1:] + noise[:-1])):
                issues.append("LOCAL_STENCIL_DISAGREES")
            if r and (abs(r) <= noise[-1] or r * fd["r"] <= 0):
                issues.append("LOCAL_SIGN_UNRESOLVED")
            total_bound += bound
            noise_sum += noise[-1]
        row.update(oracle_r_m_per_rad=r, motion_over_length=rho.tolist(),
                   stencil_r_m_per_rad=samples.tolist(), abs_error_m_per_rad=error.tolist(),
                   selected_relative_error=float(error[-1] / abs(r)) if r else None,
                   smooth_bound_m_per_rad=bound.tolist() if bound is not None else None,
                   issues=issues)

    if raw["nondifferentiable_bracket"]:
        reasons.append("WRAP_FLAG")
    collapsed = len(oracle) != len(segments)
    signed_sum = None if collapsed else math.fsum(oracle)
    if any(row["issues"] for row in segments):
        reasons.append("SEGMENT_REFUSED")
    else:
        totals = np.array([raw["per_step"][step] for step in h])
        if np.any(np.abs(totals - signed_sum) > total_bound) or raw["r"] != totals[-1]:
            reasons.append("PATH_STENCIL_DISAGREES")
        if signed_sum and (abs(signed_sum) <= noise_sum or signed_sum * raw["r"] <= 0):
            reasons.append("PATH_SIGN_UNRESOLVED")

    status = "UNDEFINED" if collapsed else "UNRESOLVED" if reasons else USABLE
    diagnostic = dict(length_m=length, steps_rad=h.tolist(), segments=segments,
                      oracle_r_m_per_rad=signed_sum, raw_r_m_per_rad=raw["r"],
                      raw_spread_m_per_rad=raw["spread"],
                      nondifferentiable_bracket=raw["nondifferentiable_bracket"], reasons=reasons)
    return dict(status=status, usable_r_m_per_rad=raw["r"] if status == USABLE else None,
                diagnostic=diagnostic)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", required=True, choices=CASES)
    args = parser.parse_args()
    mtu, blob = geometry()
    result = assess(mtu, *fixture(args.case))
    print(json.dumps(dict(synthetic_only=True, case=args.case, mtu_blob=blob, **result),
                     indent=2, allow_nan=False))
    return 0 if result["status"] == USABLE else 1


if __name__ == "__main__":
    raise SystemExit(main())
