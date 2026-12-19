"""Opt-in P1 path diagnostic, synthetic only. Issue #3, #7874178426 / #7874060189.
Base 18b8f711. KNOWLEDGE-03 ROUTING 6f27d7da, Force-driven ankle and Moment arm.

From the repository root, Python 3 + the sandbox's NumPy
    python3 -B experiments/physics/ankle_path_harness.py
    python3 -B -m unittest -v experiments.physics.test_ankle_path_harness

To test a future provider on this geometry, call measure(provider, analytic).
provider(t_s, q_rad) returns (full length in m, signed arm r = -dL/dq in m/rad).
Recompute from q, including the shared chord once. With one constant tension F,
torque = F r in N m and work = integral(torque dq) = -F delta(length) in J.
Time is metadata. No playback key, interpolation fraction or phase correction.
For another path supply an independent reference(q_rad) -> (length, dL/dq)
valid over [-0.06001, 0.18001] rad. Propagate undefined paths, never fill gaps.

The original sandbox supplies free RK4 stages only. Its positive q is forward
lean, foot fixed, subtalar frozen. The observer never feeds torque back into
motion. All cable dimensions and the single 16 N tension are invented for this
test. No registration, physiology, contact, player or acceptance criteria.
"""

import json
import math

if __package__:
    from . import ankle_variable_arm as sandbox
else:
    import ankle_variable_arm as sandbox


SHARED_M = 0.125
FORCE_N = 16.0
Q_A, Q_B = -0.06, 0.18  # rad, asymmetric to give nonzero net work


def synthetic(t_s, q_rad):
    """Rotating point at radius 1/4 m to (1/2, 0) m, then a rigid shared chord."""
    x, y = 0.25 * math.cos(q_rad), 0.25 * math.sin(q_rad)
    dx, dy = x - 0.5, y
    distance = math.hypot(dx, dy)
    # Project point velocity per radian (-y, x) onto the variable segment.
    return distance + SHARED_M, -(dx * -y + dy * x) / distance


def analytic(q_rad):
    """Independent cosine rule and its derivative, with absolute SI dimensions."""
    root = math.sqrt(5 - 4 * math.cos(q_rad))
    return (1 + 2 * root) / 8, math.sin(q_rad) / (2 * root)


def _stages(sample):
    # Fresh, blob-checked module. Only this instance sees the observer.
    model = sandbox._sandbox()
    rhs = model.rhs
    rows = []
    clock = None

    def excitation(t_s):
        nonlocal clock
        clock = t_s  # rk4 calls u_of_t immediately before each rhs
        return 0.0

    def observe(params, state, u, spring):
        q = float(state[0])
        length, arm, torque = sample(clock, q)
        rows.append(dict(t_s=clock, q_rad=q, length_m=length, arm_m_rad=arm,
                         torque_Nm=torque))
        return rhs(params, state, u, spring)

    model.rhs = observe
    model.rk4(model.SYN, [0.12, 0.2, 0.0], excitation, 0.08, 0.04, spring=0.0)
    return rows


def _pair(values):
    length, rate = values
    if not (math.isfinite(length) and length > 0 and math.isfinite(rate)):
        raise ValueError("expected positive finite length and finite signed rate")
    return float(length), float(rate)


def measure(provider, reference):
    """Return observations and SI errors. Only the fixture tests set tolerances."""
    errors = dict(length_m=0.0, arm_m_rad=0.0, torque_Nm=0.0, dL_dq_m_rad=0.0)

    def sample(t, q):
        length, arm = _pair(provider(t, q))
        torque = FORCE_N * arm
        expected, slope = _pair(reference(q))
        errors["length_m"] = max(errors["length_m"], abs(length - expected))
        errors["arm_m_rad"] = max(errors["arm_m_rad"], abs(arm + slope))
        errors["torque_Nm"] = max(errors["torque_Nm"], abs(torque + FORCE_N * slope))
        return length, arm, torque

    # Keep the live stage calls contiguous. Probe the same provider afterwards.
    stages = _stages(sample)
    repeated = [(a, b) for a, b in zip(stages, stages[1:])
                if a["t_s"] == b["t_s"] and a["q_rad"] != b["q_rad"]]
    live_distinct = all(a["length_m"] != b["length_m"] or a["arm_m_rad"] != b["arm_m_rad"]
                        for a, b in repeated)
    groups = [[sample(t, q) for q in (Q_A, Q_A, Q_B, Q_A)] for t in (0.0, 0.02)]
    h = 1e-5  # rad, fixed clock on both sides
    probes = [(row["t_s"], row["q_rad"]) for row in stages]
    for t, q in probes + [(0.0, Q_A), (0.0, 0.0), (0.0, Q_B)]:
        slope = (sample(t, q + h)[0] - sample(t, q - h)[0]) / (2 * h)
        _, expected = _pair(reference(q))
        errors["dL_dq_m_rad"] = max(errors["dL_dq_m_rad"], abs(slope - expected))

    # Work in angle space at fixed time, independent of the free trajectory.
    n = 64
    step = (Q_B - Q_A) / n
    sweep = [sample(0.0, Q_A + i * step) for i in range(n + 1)]
    torques = [torque for _, _, torque in sweep]
    integral = step / 3 * math.fsum(torques[i] + 4 * torques[i + 1] + torques[i + 2]
                                    for i in range(0, n, 2))
    return dict(stages=stages, max_abs_error=errors,
                deterministic=all(a == repeat == revisit for a, repeat, _, revisit in groups),
                distinct=live_distinct and all(a != b for a, _, b, _ in groups),
                clock_invariant=groups[0] == groups[1],
                work_J=dict(by_length=-FORCE_N * (sweep[-1][0] - sweep[0][0]),
                            by_torque=integral,
                            reference=-FORCE_N * (reference(Q_B)[0] - reference(Q_A)[0])))


if __name__ == "__main__":
    print(json.dumps(dict(scope="SYNTHETIC ONLY", sandbox_blob=sandbox.BLOB,
                          tension_N=FORCE_N, shared_m=SHARED_M, work_bounds_rad=[Q_A, Q_B],
                          **measure(synthetic, analytic)), indent=2, allow_nan=False))
