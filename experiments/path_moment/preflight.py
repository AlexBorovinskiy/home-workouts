"""Synthetic-only adapter for the pinned nullable MTU moment-arm interface."""

import argparse
import hashlib
import json
import math
from pathlib import Path
from types import ModuleType

import numpy as np


KERNEL_REV = "b4a8832851a751393d5361bc0e1c5ee5929fefa1"
KERNEL_BLOB = "d984b5121b344dc613f42c263b4720d5b7355115"
MASK_CASES = {"masked_positive": (1, 1e-8), "masked_negative": (-1, 1e-8),
              "long_positive": (1, 1e-2), "long_negative": (-1, 1e-2)}
NET_CASES = ("net_positive", "net_zero", "net_near")
CASES = tuple(MASK_CASES) + NET_CASES + tuple(case + "_asym" for case in NET_CASES) + (
    "collapsed", "near", "moving_via", "scaled_via", "cancellation", "wrap")
USABLE = "USABLE_DIAGNOSTIC_ONLY"


def geometry():
    path = Path(__file__).resolve().parents[1] / "muscle-functional" / "mtu.py"
    source = path.read_bytes()
    blob = hashlib.sha1(b"blob %d\0" % len(source) + source).hexdigest()
    if blob != KERNEL_BLOB:
        raise ValueError(f"unexpected mtu.py blob {blob}, expected {KERNEL_BLOB}")
    mtu = ModuleType("mtu")
    exec(compile(source, str(path), "exec"), mtu.__dict__)
    return mtu, blob


def fixture(name):
    """Identity poses, q=0, positive rotation about +z. Only toy coordinates in metres."""
    kind = name.removesuffix("_asym")
    if name in MASK_CASES:
        # QA #7802708173. A, B, C have IDs "0", "1", "2". Only B rotates.
        sign, gap = MASK_CASES[name]
        x = 1/8
        xyz = [[x, sign * gap, 0.], [x, 0., 0.], [x + .03, -.04, 0.]]
        moving = {1}
    elif kind in NET_CASES:
        # QA #7801224383. Only the middle point rotates. The same positive
        # analytical arm occurs at both scales, but the kernel can still veto it.
        x, k = 1/8, 2**-5
        j = k if name == kind else 2**-11
        if kind == "net_positive":
            dx, dy = 4, -3
        else:
            epsilon = -1e-8 if kind == "net_near" else 0.
            dx, dy = 3, -4 * (1 + epsilon)
        xyz = [[x + 3*k, 4*k, 0.], [x, 0., 0.], [x + dx*j, dy*j, 0.]]
        moving = {1}
    elif name in ("collapsed", "near"):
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


def finite_number(value):
    return (isinstance(value, (float, int, np.floating)) and not isinstance(value, bool)
            and math.isfinite(value))


def permitted_arm(result, reasons):
    """The only reader of kernel r, used for the total and every segment."""
    if result.get("status") != "OK":
        reasons.append("KERNEL_" + str(result.get("status", "MISSING_STATUS")))
        return None
    arm = result.get("r")
    if arm is None:
        reasons.append("KERNEL_NULL_ARM")
        return None
    if not finite_number(arm):
        reasons.append("KERNEL_INVALID_ARM")
        return None
    return arm


def read_kernel(result, path, reasons):
    """Keep the kernel's straight-edge diagnostics separate from the permitted arm."""
    arm = permitted_arm(result, reasons)
    rows = result.get("local_segments")
    # All input edges are straight. Check correspondence before attaching evidence.
    if (not isinstance(rows, list) or len(rows) != len(path) - 1
            or any(not isinstance(row, dict) or row.get("segment") != path[i:i + 2]
                   or not isinstance(row.get("resolved"), bool)
                   or not all(finite_number(row.get(k)) for k in ("r", "spread", "length_m"))
                   for i, row in enumerate(rows))):
        reasons.append("INVALID_LOCAL_SEGMENTS")
        return None, None
    if arm is not None and any(not row["resolved"] for row in rows):
        reasons.append("OK_WITH_UNRESOLVED_SEGMENT")
        arm = None
    return arm, rows


def assess(mtu, reg, pose, coord, *, single_step=False):
    """Only usable_r_m_per_rad may carry a candidate. The oracle is never substituted."""
    path = reg["muscles"]["toy"]["path"]
    if reg.get("wraps") or any(not isinstance(p, str) for p in path):
        return dict(status="UNSUPPORTED_WRAP", kernel_status=None, net_status=None,
                    usable_r_m_per_rad=None, usable_torque_Nm=None, diagnostic=None)
    reg = mtu.load_registry(reg)
    mtu.validate(reg, pose)
    length, points, _ = mtu.path_length(reg, "toy", pose)
    options = {"steps": (0.0003,)} if single_step else {}
    reasons = []
    raw = mtu.moment_arm(reg, "toy", pose, coord, **options)
    arm, local_segments = read_kernel(raw, path, reasons)
    h = np.array(sorted(raw["per_step"], reverse=True))
    comparison = len(h) > 1
    if not comparison:
        reasons.append("NO_STEP_COMPARISON")
    axis = coord["dir"] / np.linalg.norm(coord["dir"])
    vel = np.cross(axis, points - coord["point"])
    for i, pid in enumerate(path):
        if reg["points"][pid]["body"] not in coord["bodies"]:
            vel[i] = 0.

    segments = []
    oracle = []
    total_bound = np.zeros_like(h)
    noise_sum = 0.
    for i, (d, dv) in enumerate(zip(np.diff(points, axis=0), np.diff(vel, axis=0))):
        size, speed = math.hypot(*d), math.hypot(*dv)
        row = dict(index=i, length_m=size, relative_speed_m_per_rad=speed)
        segments.append(row)
        if size == 0.:
            row.update(kernel_status=None, kernel_r_m_per_rad=None, oracle_r_m_per_rad=None,
                       motion_over_length=None, smooth_bound_m_per_rad=None, issues=["ZERO_LENGTH"])
            continue

        # Signed virtual work per unit tension, including motion of every via point.
        r = -float((d / size) @ dv)
        oracle.append(r)
        pair = dict(reg, muscles={"toy": dict(path=path[i:i + 2])})
        issues = []
        fd = mtu.moment_arm(pair, "toy", pose, coord, **options)
        local, _ = read_kernel(fd, path[i:i + 2], issues)
        # Rejected estimates stay null. Geometry-only diagnostics remain available.
        samples = error = None
        if local is not None:
            samples = np.array([fd["per_step"][step] for step in h])
            error = np.abs(samples - r)
        rho = 2 * np.sin(h / 2) * speed / size
        bound = None
        if np.any(rho >= 1):
            issues.append("STENCIL_CAN_SPAN_SEGMENT")
        else:
            # Local smooth-branch error envelope, see PREFLIGHT.md. No fixed length cutoff.
            scale = size + sum(math.hypot(*p) for p in points[i:i + 2])
            noise = 32 * np.finfo(float).eps * scale / h
            bound = abs(r) * (h*h/6 + rho*h/2 + rho*rho/2) / (1 - rho*h/2) + noise
            if local is not None:
                if (local != samples[-1] or np.any(error > bound)
                        or np.any(np.diff(error) > noise[1:] + noise[:-1])):
                    issues.append("LOCAL_STENCIL_DISAGREES")
                if r and (abs(r) <= noise[-1] or r * local <= 0):
                    issues.append("LOCAL_SIGN_UNRESOLVED")
            total_bound += bound
            noise_sum += noise[-1]
        row.update(kernel_status=fd.get("status"), kernel_r_m_per_rad=local,
                   oracle_r_m_per_rad=r, motion_over_length=rho.tolist(),
                   stencil_r_m_per_rad=samples.tolist() if local is not None else None,
                   abs_error_m_per_rad=error.tolist() if local is not None else None,
                   selected_relative_error=float(error[-1] / abs(r)) if local is not None and r else None,
                   smooth_bound_m_per_rad=bound.tolist() if bound is not None else None,
                   issues=issues)

    if raw["nondifferentiable_bracket"]:
        reasons.append("WRAP_FLAG")
    collapsed = len(oracle) != len(segments)
    signed_sum = None if collapsed else math.fsum(oracle)
    local_veto = any(row["issues"] for row in segments)
    if local_veto:
        reasons.append("SEGMENT_REFUSED")
    elif arm is not None:
        totals = np.array([raw["per_step"][step] for step in h])
        if np.any(np.abs(totals - signed_sum) > total_bound) or arm != totals[-1]:
            reasons.append("PATH_STENCIL_DISAGREES")
        if signed_sum != 0. and (abs(signed_sum) <= noise_sum or signed_sum * arm <= 0):
            reasons.append("PATH_SIGN_UNRESOLVED")

    # Keep the previous local envelope. No finite-difference sign is resolved
    # if this existing error scale can account for the entire signed sum.
    complete = all(s["smooth_bound_m_per_rad"] is not None for s in segments)
    radius = float(total_bound[-1]) if complete else None
    overlaps_zero = (abs(signed_sum) <= radius) if complete else None
    if complete and (overlaps_zero or (arm is not None and abs(arm) <= radius)):
        reasons.append("NET_ENVELOPE_INCLUDES_ZERO")

    if collapsed or raw.get("status") == "UNDEFINED_COLLAPSED_SEGMENT":
        status, net = "UNDEFINED", "UNDEFINED"
    elif not comparison:
        status, net = "UNRESOLVED", "NO_STEP_COMPARISON"
    elif (local_veto or raw.get("status") == "UNRESOLVED_LOCAL_SEGMENT"
          or local_segments is None or any(not row["resolved"] for row in local_segments)):
        status, net = "UNRESOLVED", "LOCAL_VETO"
    elif signed_sum == 0.:
        status, net = "UNRESOLVED", "ZERO_COMPATIBLE"
    elif reasons:
        status, net = "UNRESOLVED", "UNRESOLVED_NET"
    else:
        status, net = USABLE, "SIGN_SEPARATED"
    diagnostic = dict(length_m=length, steps_rad=h.tolist(), segments=segments,
                      local_segments=local_segments,
                      has_step_comparison=comparison, kernel_r_m_per_rad=arm,
                      oracle_r_m_per_rad=signed_sum, raw_r_m_per_rad=raw["r_raw"],
                      net_bound_m_per_rad=radius, oracle_envelope_includes_zero=overlaps_zero,
                      raw_spread_m_per_rad=raw["spread"],
                      nondifferentiable_bracket=raw["nondifferentiable_bracket"], reasons=reasons)
    return dict(status=status, kernel_status=raw.get("status"), net_status=net,
                usable_r_m_per_rad=arm if status == USABLE else None,
                usable_torque_Nm=None, diagnostic=diagnostic)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", required=True, choices=CASES)
    parser.add_argument("--single-step", action="store_true",
                        help="negative control at 0.0003 rad, always withheld")
    args = parser.parse_args()
    try:
        mtu, blob = geometry()
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    result = assess(mtu, *fixture(args.case), single_step=args.single_step)
    print(json.dumps(dict(synthetic_only=True, case=args.case, mtu_revision=KERNEL_REV, mtu_blob=blob, **result),
                     indent=2, allow_nan=False))
    return 0 if result["status"] == USABLE else 1


if __name__ == "__main__":
    raise SystemExit(main())
