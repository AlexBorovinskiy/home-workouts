"""Synthetic straight-path sign and SI units. Run with Python 3 and NumPy."""

import hashlib
import json
import math
from pathlib import Path
from types import ModuleType

import numpy as np


# Toy world frame. e, v, n are right handed, with n the positive rotation axis.
O = np.array([1., -2., 3.])
N = np.array([0., 3/5, 4/5])
E = np.array([1., 0., 0.])
V = np.cross(N, E)
H = 1e-5  # rad, symmetric perturbation of the absolute pose


def geometry():
    path = Path(__file__).resolve().parents[1] / "muscle-functional" / "mtu.py"
    raw = path.read_bytes()
    blob = hashlib.sha1(b"blob %d\0" % len(raw) + raw).hexdigest()
    if blob not in ("1abbf9c2b5b382540ce95ffbade300b910d3d685",   # 751a2d1 via de01e75
                    "307c43a55b6dd54cc8c01e47578102efd76fdd3b"):  # 9ce82ed
        raise ValueError(f"unexpected mtu.py blob {blob}")
    mtu = ModuleType("mtu")
    exec(compile(raw, str(path), "exec"), mtu.__dict__)
    return mtu, blob


def close(actual, expected, tol=1e-8):
    if not math.isclose(actual, expected, rel_tol=0., abs_tol=tol):
        raise AssertionError(f"{actual} != {expected} within {tol}")


def measure(mtu, moving, q, force=13., *, mirror=1, a=3/16, b=4/16, z=12/16):
    """A and B each rotate by q if selected. Tension pulls each toward the other."""
    points = {"A": dict(body="A", xyz=-mirror*b*V + z*N), "B": dict(body="B", xyz=a*E)}
    reg = mtu.load_registry(dict(units="m", points=points, muscles={"line": dict(path=["A", "B"])}))
    mtu.validate(reg, points)
    start = np.eye(4)
    start[:3, 3] = O
    coord = dict(bodies=set(moving), point=O, dir=N)
    pose = mtu.rotate_bodies({"A": start, "B": start}, set(moving), O, N, q)
    length, (A, B), _ = mtu.path_length(reg, "line", pose)
    if length <= 32*np.finfo(float).eps*max(1., np.linalg.norm(O)):
        return dict(status="UNDEFINED", reason="coincident endpoints", length_m=length,
                    moving=list(moving), q_rad=q, tension_N=force, arm_m_per_rad=None,
                    cross_Nm=None, virtual_Nm=None, analytic_Nm=None)

    # Only forces on bodies participating in q perform virtual work.
    fb = force * (A - B) / length
    projected = {"A": float(N @ np.cross(A - O, -fb)), "B": float(N @ np.cross(B - O, fb))}
    cross = sum((projected[k] for k in coord["bodies"]), 0.)
    arm = float(mtu.moment_arm(reg, "line", pose, coord, steps=(H,))["r"])

    # Independent scalar oracle, using only the input dimensions and angles.
    k = int("B" in moving) - int("A" in moving)
    expected_L = math.sqrt(a*a + b*b + z*z + 2*mirror*a*b*math.sin(k*q))
    expected_arm = -mirror*k*a*b*math.cos(k*q) / expected_L
    close(length, expected_L, 1e-12)
    close(arm, expected_arm, 1e-9)
    close(cross, force*expected_arm)
    close(force*arm, force*expected_arm)
    close(cross, force*arm)
    return dict(status="OK", moving=list(moving), q_rad=q, tension_N=force, length_m=length,
                arm_m_per_rad=arm, endpoints_Nm=projected, cross_Nm=cross,
                virtual_Nm=force*arm, analytic_Nm=force*expected_arm)


def check():
    mtu, blob = geometry()
    q = math.pi / 6
    cases = dict(B_moves=measure(mtu, "B", 0.), A_moves=measure(mtu, "A", 0.),
                 both_move=measure(mtu, "AB", q), fixed=measure(mtu, "", q),
                 tilted=measure(mtu, "B", q), mirrored=measure(mtu, "B", -q, mirror=-1),
                 zero_force=measure(mtu, "B", q, 0.), zero_lever=measure(mtu, "B", q, a=0.),
                 coincident=measure(mtu, "B", -math.pi/2, b=3/16, z=0.))
    ref = cases["B_moves"]
    close(ref["length_m"], 13/16, 1e-12)
    close(ref["arm_m_per_rad"], -3/52, 1e-9)
    close(ref["cross_Nm"], -0.75)
    close(cases["A_moves"]["cross_Nm"], 0.75)
    close(cases["both_move"]["endpoints_Nm"]["A"], 0.75)
    close(cases["both_move"]["endpoints_Nm"]["B"], -0.75)
    # Fixed q = pi/6 oracle independent of the angle passed to all three methods.
    tilted_Nm = -39*math.sqrt(3) / (8*math.sqrt(181))
    close(cases["tilted"]["length_m"], math.sqrt(181)/16, 1e-12)
    close(cases["tilted"]["cross_Nm"], tilted_Nm)
    close(cases["tilted"]["cross_Nm"], -cases["mirrored"]["cross_Nm"])
    for name in ("both_move", "fixed", "zero_force", "zero_lever"):
        close(cases[name]["cross_Nm"], 0.)
    collapsed = measure(mtu, "AB", 0., 0., a=0., b=0., z=0.)
    if any(r["status"] != "UNDEFINED" for r in (cases["coincident"], collapsed)):
        raise AssertionError("zero length cannot define a line of action")

    # Faults at the interface. Feeding 30 as radians can fool all three methods.
    arm = ref["arm_m_per_rad"]
    faults = dict(reversed_derivative=13*(-arm), per_degree_as_per_rad=13*math.radians(1)*arm,
                  millimetres_as_metres=13*(1000*arm),
                  degrees_as_radians=measure(mtu, "B", math.degrees(q))["cross_Nm"])
    for name, wrong in faults.items():
        target = tilted_Nm if name == "degrees_as_radians" else -0.75
        if not math.isfinite(wrong) or math.isclose(wrong, target, rel_tol=0., abs_tol=1e-8):
            raise AssertionError(f"undetected fault: {name}")
    spread = max(float(np.ptp([r["cross_Nm"], r["virtual_Nm"], r["analytic_Nm"]]))
                 for r in cases.values() if r["status"] == "OK")
    return dict(scope="synthetic straight segment only", mtu_blob=blob, step_rad=H,
                max_disagreement_Nm=spread,
                cases=cases, rejected_Nm=faults)


if __name__ == "__main__":
    print(json.dumps(check(), indent=2, allow_nan=False))
