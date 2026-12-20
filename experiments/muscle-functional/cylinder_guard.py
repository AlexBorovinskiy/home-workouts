"""Opt-in synthetic diagnostic for the one-sided cylinder in mtu.py (#3, 7877353311).

    from cylinder_guard import guarded_stages
    result = guarded_stages([.05, 0, 0], [.05, -.05, 0], radius_m=.025,
                            side=1, angles_rad=[-.02, .02])
    assert (result.status, result.reason, result.samples) == ("UNDEFINED", "PROJECTION_T0", ())

P and Q0 are local xyz in metres. P is fixed. Q rotates from Q0 by each
unwrapped angle in radians about the cylinder's local +z axis through the
origin. The 4x4 frame is one fixed proper rigid local-to-world transform.
Use side +1 or -1 and the same bounds as mtu.validate (local norms <= 1 m,
0 < radius < 0.2 m). Pass the entire ordered sequence, including the prior
stage for a transition. A single angle checks only its derivative bracket.
Angles between successive stages span the closed interval, without overshoot.

Only consume samples on OK. Any failure discards the whole sequence. A
PROJECTION_T0/T1 refusal covers the discontinuous cut or its numerical
uncertainty band. TANGENCY_BRACKET means a continuous route but an
uncertified derivative. Neither returns a substitute length or arm.

This narrow contract cannot certify arbitrary poses, vias, multiple wraps,
registered paths or solver trajectories. No alternate route or force model.
"""
from dataclasses import dataclass
import math

import numpy as np

import mtu


# Pin the legacy step study explicitly so its full support is guarded.
_STEPS = (1e-2, 3e-3, 1e-3, 3e-4)
# Roundoff allowance for composing and applying the rigid transforms.
_ROUND = 128 * np.finfo(float).eps


@dataclass(frozen=True)
class Sample:
    angle_rad: float
    length_m: float
    r_m_per_rad: float
    engaged: bool


@dataclass(frozen=True)
class Result:
    status: str
    reason: str | None
    samples: tuple[Sample, ...] = ()


def _numeric(value, depth=2):
    # Check before casting. bool, timedelta, complex and masked arrays can
    # otherwise become ordinary floats, silently changing the geometry.
    if type(value) in (list, tuple):
        return depth > 0 and all(_numeric(v, depth - 1) for v in value)
    if type(value) is np.ndarray or isinstance(value, np.generic):
        return value.dtype.kind in "iuf"
    return type(value) in (float, int)


def _numbers(values):
    if not _numeric(values):
        raise ValueError
    out = np.array(values, dtype=float)
    if not np.isfinite(out).all():
        raise ValueError
    return out


def _check_interval(p, q, radius, side, angles, frame):
    """Return a refusal reason, or the expected legacy engagement per stage.

    Write u = side * (azimuth(Q0) - azimuth(P) + angle), a,b = transverse
    radii. For distinct projected points, 0 < t < 1 iff cos(u) < min(a,b) /
    max(a,b). In one turn that is alpha < u < 2*pi - alpha. At +alpha the
    line clears on the allowed side. Within the projection interval signed
    clearance a*b*sin(u)/|Qxy-Pxy| decreases through R at beta (the two
    tangent angles add).
    Thus the legacy winding has angle u - beta on (beta, 2*pi - alpha).
    It tends to zero at beta, but jumps to straight at -alpha mod 2*pi.
    Equal radii make that last boundary a transverse coincidence instead.
    """
    a, b = math.hypot(*p[:2]), math.hypot(*q[:2])
    small, large = sorted((a, b))
    if small <= radius:
        return "ENDPOINT_ON_OR_INSIDE"

    # Conservative numerical exclusion band, not a physical jump threshold.
    # acos near 1 loses square-root precision. Allow for world translation
    # cancellation, angle reduction and mtu's dd < 1e-24 transverse shortcut.
    scale = max(np.linalg.norm(p), np.linalg.norm(q), max(abs(frame[:3, 3])))
    noise = _ROUND * scale
    pad = 4 * math.sqrt(noise / small) + 1e-12 / small + _ROUND * max(abs(angles))
    if min(radius, small - radius) <= noise or pad >= min(_STEPS):
        return "UNRESOLVED_GEOMETRY"

    alpha = math.acos(small / large)
    beta = math.acos(radius / a) + math.acos(radius / b)
    offset = math.atan2(q[1], q[0]) - math.atan2(p[1], p[0])
    u = side * (offset + angles)

    # The union of stage intervals and all centered brackets is connected.
    # Count periodic cuts on this *unwrapped* interval, even when endpoint
    # flags agree. Never take the shorter angular difference.
    reach = max(_STEPS) + pad
    first = math.floor((min(u) - reach + alpha) / math.tau)
    last = math.floor((max(u) + reach + alpha) / math.tau)
    if first != last:
        if large - small <= noise:
            return "DEGENERATE_TRANSVERSE"
        return "PROJECTION_T0" if a < b else "PROJECTION_T1"

    # One continuous chart remains. A true tangent between resolved stages
    # is allowed. A stencil touching it cannot supply a legacy arm.
    tangent = first * math.tau + beta
    if any(abs(u - tangent) <= reach):
        return "TANGENCY_BRACKET"
    return u > tangent


@np.errstate(over="raise", invalid="raise", divide="raise")
def guarded_stages(p_m, q0_m, *, radius_m, side, angles_rad, frame=None):
    """Return analytic MTU lengths and signed arms (m/rad) for all stages or none."""
    try:
        p, q, angles = map(_numbers, (p_m, q0_m, angles_rad))
        radius, direction = _numbers([radius_m, side])
        world = np.eye(4) if frame is None else _numbers(frame)
        if (p.shape != (3,) or q.shape != (3,) or angles.ndim != 1 or not angles.size
                or not np.isscalar(radius) or not np.isscalar(direction)
                or not 0 < radius < .2 or direction not in (-1, 1)):
            return Result("UNDEFINED", "INVALID_INPUT")
        if world.shape != (4, 4) or not np.array_equal(world[3], [0, 0, 0, 1]):
            return Result("UNDEFINED", "INVALID_FRAME")
        rot = world[:3, :3]
        if (not np.allclose(rot.T @ rot, np.eye(3), rtol=0, atol=_ROUND/4)
                or np.linalg.det(rot) <= 0):
            return Result("UNDEFINED", "INVALID_FRAME")

        origin, axis = [0, 0, 0], [0, 0, 1]
        pose0 = {"base": world, "turn": world}
        coord = dict(bodies=["turn"], point=world[:3, 3], dir=rot[:, 2])
        registry = mtu.load_registry(dict(
            units="m",
            points={"P": dict(body="base", xyz=p), "Q": dict(body="turn", xyz=q)},
            wraps={"C": dict(type="cylinder", body="base", center=origin, axis=axis,
                             radius=radius, side=int(direction))},
            muscles={"M": dict(path=["P", {"wrap": "C"}, "Q"])}))
        mtu.validate(registry, pose0)
        expected = _check_interval(p, q, radius, direction, angles, world)
    except (ValueError, TypeError, ArithmeticError):
        return Result("UNDEFINED", "INVALID_INPUT")
    if isinstance(expected, str):
        return Result("UNDEFINED", expected)

    try:
        samples = []
        for angle, engaged in zip(angles, expected):
            pose = mtu.rotate_bodies(pose0, coord["bodies"], coord["point"], coord["dir"], angle)
            length, _, flags = mtu.path_length(registry, "M", pose)
            arm = mtu.moment_arm(registry, "M", pose, coord, steps=_STEPS)
            if arm["status"] != "OK":
                return Result("UNDEFINED", arm["status"])
            expected_flag = "always" if engaged else "never"
            if flags["C"] != engaged or arm["local_segments"][0]["engaged"] != expected_flag:
                return Result("UNDEFINED", "BRANCH_MISMATCH")
            if not (math.isfinite(length) and math.isfinite(arm["r"])):
                return Result("UNDEFINED", "NONFINITE")
            # Use the analytic path_length, not moment_arm's display polyline sum.
            samples.append(Sample(float(angle), length, float(arm["r"]), flags["C"]))
        return Result("OK", None, tuple(samples))
    except (ValueError, TypeError, ArithmeticError, LookupError):
        return Result("UNDEFINED", "KERNEL_ERROR")
