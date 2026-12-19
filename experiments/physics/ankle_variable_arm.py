"""ROADMAP-02 / INTEGRATION-01 (4). SYNTHETIC ONLY, isolated ankle test.

Run from the repository root with Python 3 and NumPy
    python3 -B experiments/physics/ankle_variable_arm.py
    python3 -B -m unittest discover -s experiments/physics -p test_ankle_variable_arm.py -v

The sole coordinate is forward lean q in radians. Foot fixed, subtalar frozen.
One ideal cable, prescribed constant tension F >= 0, no activation or other
actuators. No anatomical anchors, replay, contact, stops or physiological data.
The interval is a fixture domain. An invalid stage or sample aborts the run.

The original sandbox supplies gravity, inertia and the damping law with a test c.
    I q'' = m g L sin(q) + F r(q) - c q',   r = -d(length)/dq.
    length = 0.06 + 0.05 Q_REF + A (cos(Q_REF) - cos(q)) + B (q-Q_REF)^2/2
    r = -A sin(q) - B (q-Q_REF).
The artificial cam cancels gravity at nominal F. The resulting equation is
    x'' + 2 x' + 5 x = 0,  x = q - Q_REF.
This gives an exact moving reference for tests. The integrator never uses
the reduced equation. The linear control is tangent to the cam at Q_REF.
The stage uses the arm. Length provides a separate work check for constant F.
    delta(kinetic + gravitational energy) + integral(c q'^2 dt)
        = -F delta(length) = integral(F r q' dt).
"""

import hashlib
import json
import math
from pathlib import Path
from types import ModuleType
from typing import NamedTuple

import numpy as np


SOURCE = Path(__file__).with_name("ankle_sandbox.py")
BLOB = "c5ff3ab7e7c71cffaa72f3fb2516aa4978655baa"  # ad015a4d
Q_MIN, Q_MAX = -0.1, 0.3  # rad, inclusive
Q_REF = math.asin(0.1)
I = 66.0  # kg m^2, 60 * 1^2 + 6
MGL = 60.0 * 9.81 * 1.0  # N m
C = 2.0 * I  # N m s/rad
F_N = 1177.2  # N, one shared tension
A = 0.5  # m, F_N * A = m g L
B = 330.0 / F_N  # m/rad^2, F_N * B = 5 I


def geometry(q_rad, *, linear=False):
    """Return (length in m, signed arm in m/rad) at this independent angle."""
    if not Q_MIN <= q_rad <= Q_MAX:
        raise ValueError(f"outside synthetic domain [{Q_MIN}, {Q_MAX}] rad: {q_rad}")
    if linear:
        return 0.06 + 0.05 * q_rad, -0.05
    x = q_rad - Q_REF
    length = 0.06 + 0.05 * Q_REF + A * (math.cos(Q_REF) - math.cos(q_rad)) + B * x**2 / 2
    return length, -A * math.sin(q_rad) - B * x


def _sandbox():
    # Private namespace per run. Execute only the pinned bytes, never __main__
    # or a cached import. Other users of the old sandbox see no substitutions.
    source = SOURCE.read_bytes()
    blob = hashlib.sha1(b"blob %d\0" % len(source) + source).hexdigest()
    if blob != BLOB:
        raise ValueError(f"unexpected ankle_sandbox.py blob {blob}")
    model = ModuleType("ankle_sandbox")
    model.__file__ = str(SOURCE)
    exec(compile(source, str(SOURCE), "exec"), model.__dict__)
    return model


def _driven_model(tension_N, linear):
    """Connect the fixture at the force and arm slots of the existing rhs."""
    if isinstance(tension_N, bool) or not math.isfinite(tension_N) or tension_N < 0:
        raise ValueError("expected finite nonnegative synthetic tension in N")
    if not isinstance(linear, bool):
        raise ValueError("linear must be a boolean")
    model = _sandbox()
    original_rhs = model.rhs

    # Both profiles must match the pinned linear law in SI at the tangent.
    # A derivative check alone misses length and arm scaled together.
    length, arm = geometry(Q_REF, linear=linear)
    expected = model.SYN["l_opt0"] + model.SYN["r"] * Q_REF
    if not (math.isclose(length, expected, rel_tol=1e-12)
            and math.isclose(arm, -model.SYN["r"], rel_tol=1e-12)):
        raise ValueError("expected tangent length in m and signed arm in m/rad")

    def stage(params, state, u, spring=None):
        if spring is not None:
            raise ValueError("synthetic cable and spring modes are separate")
        _, arm = geometry(state[0], linear=linear)
        # Original rhs subtracts P['r'] * F. Its r slot takes +dL/dq,
        # so -arm gives +F*arm exactly once, including across a sign change.
        return original_rhs(dict(params, r=-arm), state, u)

    model.mtu_force = lambda params, q, qd, a: tension_N
    model.rhs = stage
    return model


class Trace(NamedTuple):
    t_s: np.ndarray
    q_rad: np.ndarray
    omega_rad_s: np.ndarray
    length_m: np.ndarray
    arm_m_rad: np.ndarray
    tension_N: float


def run(q0_rad, omega0_rad_s=0.0, *, tension_N=F_N, linear=False, steps=800, dt_s=0.005):
    """Solve with the pinned RK4. The third (unused) state and excitation stay zero."""
    if (type(steps) is not int or steps < 1 or isinstance(dt_s, bool)
            or not math.isfinite(dt_s) or dt_s <= 0):
        raise ValueError("expected positive steps and finite positive dt_s")
    if not math.isfinite(omega0_rad_s):
        raise ValueError("expected finite angular speed in rad/s")
    model = _driven_model(tension_N, linear)
    tr = model.rk4(dict(model.SYN, c=C), [q0_rad, omega0_rad_s, 0.0],
                   lambda t: 0.0, steps * dt_s, dt_s)
    # A final weighted RK update need not coincide with its fourth stage.
    length, arm = np.array([geometry(q, linear=linear) for q in tr[:, 1]]).T
    if not np.isfinite(tr).all():
        raise ValueError("nonfinite synthetic state")
    return Trace(tr[:, 0], tr[:, 1], tr[:, 2], length, arm, tension_N)


def balance(trace):
    """Independent, cumulative power quadrature at every second accepted step."""
    t, q, w, length, arm, force = trace
    if (len(t) - 1) % 2:
        raise ValueError("Simpson balance needs an even number of steps")

    def integral(power):
        pairs = power[:-2:2] + 4 * power[1::2] + power[2::2]
        return np.cumsum(pairs) * (t[1] - t[0]) / 3

    energy = I * w**2 / 2 + MGL * np.cos(q)
    delta = energy[2::2] - energy[0]
    work = -force * (length[2::2] - length[0])
    by_power = integral(force * arm * w)
    loss = integral(C * w**2)
    return dict(delta_E_J=delta[-1], work_length_J=work[-1],
                work_torque_J=by_power[-1], dissipation_J=loss[-1],
                max_work_gap_J=np.max(np.abs(by_power - work)),
                max_balance_gap_J=np.max(np.abs(delta + loss - work)))


def example():
    trace = run(Q_REF - 0.08, -0.04)
    t, q, w, length, arm, force = trace
    rows = np.column_stack((t, q, w, length, arm, force * arm))
    return dict(status="SYNTHETIC ONLY", sandbox_blob=BLOB, subtalar="frozen",
                I_kg_m2=I, mgL_Nm=MGL, c_Nm_s_rad=C, tension_N=force,
                cam=dict(A_m=A, B_m_rad2=B, length_at_ref_m=geometry(Q_REF)[0]),
                q_ref_rad=Q_REF, domain_rad=[Q_MIN, Q_MAX], dt_s=t[1], steps=len(t) - 1,
                columns=["t_s", "q_rad", "omega_rad_s", "length_m", "arm_m_rad", "torque_Nm"],
                samples=rows[[0, 50, 100, 200, 400, 800]].tolist(), balance=balance(trace))


if __name__ == "__main__":
    print(json.dumps(example(), indent=2, allow_nan=False))
