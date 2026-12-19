"""Author's synthetic engineering controls. No donor inputs or acceptance gates."""

import math
import unittest
from unittest.mock import patch

import numpy as np

if __package__:
    from . import ankle_sandbox as old, ankle_variable_arm as arm
else:
    import ankle_sandbox as old
    import ankle_variable_arm as arm


Q = math.asin(0.1)


def exact(t, x0, v0):
    """Closed form at 1177.2 N only. Roots -1 +/- 2i."""
    c, s = np.cos(2 * t), np.sin(2 * t)
    decay = np.exp(-t)
    x = x0 * c + (v0 + x0) * s / 2
    return Q + decay * x, decay * (v0 * c - (5 * x0 + v0) * s / 2)


class Contract(unittest.TestCase):
    def test_linear_limit_matches_pinned_force_and_moving_rk4(self):
        params = dict(old.SYN, c=arm.C)
        state = (0.08, -0.12, 0.2)
        force = old.mtu_force(params, *state)
        rig = arm._driven_model(force, linear=True)
        np.testing.assert_array_equal(rig.rhs(params, state, 0.3), old.rhs(params, state, 0.3))
        # Same prescribed force, old constant arm vs the public linear path.
        fixed = arm._sandbox()
        fixed.mtu_force = lambda *args: force
        reference = fixed.rk4(params, [0.08, -0.12, 0], lambda t: 0, 0.4, 0.001)
        tr = arm.run(0.08, -0.12, tension_N=force, linear=True, steps=400, dt_s=0.001)
        np.testing.assert_array_equal(np.column_stack(tr[:3]), reference[:, :3])

        # Restore the old force law only for this linear-limit regression.
        # With dL/dq = +0.05 the old length and velocity are exact at every stage.
        rig.mtu_force = old.mtu_force
        args = (params, state, lambda t: 0.1 + 0.2 * t, 0.4, 0.001)
        legacy = old.rk4(*args)
        self.assertGreater(np.ptp(legacy[:, 1]), 0.01)
        np.testing.assert_array_equal(rig.rk4(*args), legacy)

    def test_default_isolation(self):
        original = old.rhs, old.mtu_force, old.rk4, old.SYN.copy()
        args = (old.SYN, Q, -0.02, Q, 4, 1, 0.5)
        before, ref = old.simulate_fb(*args)
        arm.example()
        self.assertEqual(original, (old.rhs, old.mtu_force, old.rk4, old.SYN))
        after, new_ref = old.simulate_fb(*args)
        self.assertEqual(ref, new_ref)
        np.testing.assert_array_equal(before, after)

    def test_reject_changed_source_before_execution(self):
        with patch.object(arm, "SOURCE") as source:
            source.read_bytes.return_value = b"raise AssertionError()"
            with self.assertRaisesRegex(ValueError, "blob"):
                arm.run(Q)

    def test_length_derivative_and_sign_reversal(self):
        h = 1e-5
        for linear in (False, True):
            def length(q):
                return arm.geometry(q, linear=linear)[0]

            for q in np.linspace(-0.099, 0.299, 81):
                distance, r = arm.geometry(q, linear=linear)
                self.assertGreater(distance, 0)
                self.assertAlmostEqual(r, (length(q - h) - length(q + h)) / (2 * h), delta=5e-11)
        self.assertGreater(arm.geometry(0.0)[1], 0)
        self.assertLess(arm.geometry(Q)[1], 0)

    def test_one_shared_pull_matches_virtual_work_off_design(self):
        force, h = 333.0, 1e-5
        rig = arm._driven_model(force, linear=False)
        params = dict(old.SYN, c=132.0)
        for q in (0.01, 0.08, 0.23):
            state = (q, 0.17, 0)
            free = old.rhs(params, state, 0, spring=0)
            driven = rig.rhs(params, state, 0)
            torque = 66 * (driven[1] - free[1])
            delta_length = arm.geometry(q + h)[0] - arm.geometry(q - h)[0]
            self.assertAlmostEqual(torque, -force * delta_length / (2 * h), delta=2e-8)

    def test_sign_and_si_faults(self):
        original = arm.geometry
        for length_scale, arm_scale in [(1, -1), (1, 1000), (1, math.pi / 180), (1000, 1000)]:
            def wrong(q, *, linear):
                length, r = original(q, linear=linear)
                return length_scale * length, arm_scale * r

            with self.subTest(length=length_scale, arm=arm_scale):
                with patch.object(arm, "geometry", wrong), self.assertRaisesRegex(ValueError, "signed arm"):
                    arm.run(Q)

    def test_domain_including_stages_and_final_update(self):
        for q in (-0.1, 0.3):
            self.assertGreater(arm.geometry(q)[0], 0)
        for q in (math.degrees(Q), -0.100001, 0.300001, math.nan, math.inf):
            with self.subTest(q=q), self.assertRaisesRegex(ValueError, "domain"):
                arm.run(q, steps=1)
        # k2 at -0.1025, even though a continued final update would be inside.
        with self.assertRaisesRegex(ValueError, "domain"):
            arm.run(0, -0.5, dt_s=0.41, steps=1)
        # All stages inside (k4 at 0.29894), weighted result at 0.30142.
        with self.assertRaisesRegex(ValueError, "domain"):
            arm.run(0, 2, dt_s=0.18, steps=1)

    def test_invalid_load_or_clock(self):
        for bad in (dict(tension_N=-1), dict(tension_N=math.nan), dict(tension_N=math.inf),
                    dict(dt_s=0), dict(dt_s=math.nan), dict(steps=1.5),
                    dict(omega0_rad_s=math.inf), dict(linear="False")):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                arm.run(Q, **bad)
        with self.assertRaisesRegex(ValueError, "even"):
            arm.balance(arm.run(Q, steps=3))


class Dynamics(unittest.TestCase):
    def test_hold_and_tangent_control(self):
        for linear in (True, False):
            held = arm.run(Q, linear=linear, steps=2000)
            np.testing.assert_allclose(held.q_rad, Q, rtol=0, atol=1e-13)
            np.testing.assert_allclose(held.omega_rad_s, 0, atol=1e-13)
        for dq in (-0.04, 0.04):
            variable = arm.run(Q + dq, steps=80)
            tangent = arm.run(Q + dq, linear=True, steps=80)
            self.assertGreater(abs(variable.q_rad[-1] - tangent.q_rad[-1]), 0.03)
            self.assertLess(abs(variable.q_rad[-1] - Q), abs(dq))
            self.assertGreater(abs(tangent.q_rad[-1] - Q), abs(dq))

    def test_perturbations_return_with_damping(self):
        for sign in (-1, 1):
            tr = arm.run(Q + sign * 0.08, sign * 0.04, steps=2000)
            tail = tr.t_s >= 8.0
            self.assertLess(np.max(np.abs(tr.q_rad[tail] - Q)), 5e-5)
            self.assertLess(np.max(np.abs(tr.omega_rad_s[tail])), 5e-5)

    def test_zero_and_double_pull_keep_gravity_and_damping(self):
        zero = arm.run(Q, tension_N=0, steps=80)
        free = old.rk4(dict(old.SYN, c=132.0), [Q, 0, 0], lambda t: 0, 0.4, 0.005, spring=0)
        np.testing.assert_array_equal(zero.q_rad, free[:, 1])
        np.testing.assert_array_equal(zero.omega_rad_s, free[:, 2])
        report = arm.balance(zero)
        self.assertEqual(report["work_length_J"], 0)
        self.assertEqual(report["work_torque_J"], 0)
        self.assertGreater(report["dissipation_J"], 1)
        self.assertLess(report["max_balance_gap_J"], 1e-8)
        half = arm.run(Q, tension_N=588.6, steps=80)
        double = arm.run(Q, tension_N=2354.4, steps=80)
        self.assertGreater(zero.q_rad[-1], half.q_rad[-1])
        self.assertGreater(half.q_rad[-1], Q)
        self.assertLess(double.q_rad[-1], Q)

    def test_fourth_order_state_work_and_dissipation(self):
        for x0, v0 in [(-0.08, -0.04), (0.08, 0.04), (0, -0.1), (0, 0.1)]:
            errors = []
            for dt in (0.04, 0.02, 0.01, 0.005):
                tr = arm.run(Q + x0, v0, dt_s=dt, steps=round(4 / dt))
                q, w = exact(tr.t_s, x0, v0)
                report = arm.balance(tr)
                self.assertGreater(report["dissipation_J"], 0.1)
                self.assertGreater(abs(report["delta_E_J"] - report["work_length_J"]), 0.1)
                errors.append([max(abs(q - tr.q_rad)), max(abs(w - tr.omega_rad_s)),
                               report["max_work_gap_J"], report["max_balance_gap_J"]])
            with self.subTest(x0=x0, v0=v0):
                orders = np.log2(np.array(errors[:-1]) / errors[1:])
                np.testing.assert_allclose(orders, 4, atol=0.15, rtol=0)
                np.testing.assert_array_less(errors[-1], [2e-11, 5e-11, 1e-8, 5e-9])


if __name__ == "__main__":
    unittest.main()
