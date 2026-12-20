"""Run python3 -B test_cylinder_guard.py -v beside the pinned mtu.py.

Base 88db9a9648ac5f977921587771f0020adbebf4f7, mtu.py blob
f85b2343ce7718382afcc79047f93dc244da626f. Synthetic metres and radians only.
"""
from itertools import product
import math
import unittest
from unittest.mock import patch

import numpy as np

import mtu
from cylinder_guard import guarded_stages


R = .025
A = .05
Z = [0, 0, 1]


def legacy(p, q, side, angle, *, wrap=True, radius=R):
    """Direct public calls, independently construct the pose at angle."""
    path = ["p", {"wrap": "c"}, "q"] if wrap else ["p", "q"]
    reg = mtu.load_registry(dict(
        units="m", muscles={"m": dict(path=path)},
        points={"p": dict(body="a", xyz=p), "q": dict(body="b", xyz=q)},
        wraps={"c": dict(type="cylinder", body="a", center=[0, 0, 0],
                         axis=Z, radius=radius, side=side)} if wrap else {}))
    c, s = math.cos(angle), math.sin(angle)
    B = np.eye(4)
    B[:2, :2] = [[c, -s], [s, c]]
    pose = {"a": np.eye(4), "b": B}
    coord = dict(bodies=["b"], point=[0, 0, 0], dir=Z)
    length, _, flags = mtu.path_length(reg, "m", pose)
    return length, flags.get("c"), mtu.moment_arm(reg, "m", pose, coord)


def endpoint(side, end, z=0., a=A, b=A):
    # At zero the perpendicular foot is exactly P or Q, with clearance a-R.
    if end == 0:
        return [a, 0, 0], [a, -side*b, z]
    return [a, side*b, z], [a, 0, 0]


def evaluate(p, q, side, angles, frame=None):
    return guarded_stages(p, q, radius_m=R, side=side, angles_rad=angles, frame=frame)


class CylinderGuard(unittest.TestCase):
    def refused(self, result, reason):
        # No raw arm, polyline, cached prefix, usable length or torque.
        self.assertEqual(vars(result), dict(status="UNDEFINED", reason=reason, samples=()))

    def test_qa_grid_both_endpoints_and_signs(self):
        # #7877353311 plus the opposite endpoint. At +/-h the entire chord
        # still clears: the displacement of Q is at most hypot(a,b)*h < a-R.
        h = 1e-6
        gaps = []
        grid = product((.01, .025, .04), (1.5, 2, 3), (1, 2, 3), (0, 1, 3), (-1, 1), (0, 1))
        for r, ra, rb, rz, side, end in grid:
            a, b, z = ra*r, rb*r, rz*r
            p, q = endpoint(side, end, z, a, b)
            d = math.hypot(a, b)
            self.assertLess(d*h, a-r)
            left, el, ml = legacy(p, q, side, -side*h, radius=r)
            right, er, mr = legacy(p, q, side, side*h, radius=r)
            self.assertEqual((el, er), (True, False))
            for arm in (ml, mr):
                self.assertEqual(arm["status"], "NONDIFFERENTIABLE_BRACKET")
                self.assertIsNone(arm["r"])
            # Retained long arc on one side, Euclidean chord on the other.
            arc = math.tau - math.atan2(b, a) - math.acos(r/a) - math.acos(r/d) - h
            xy = math.sqrt(a*a-r*r) + math.sqrt(d*d-r*r) + r*arc
            self.assertAlmostEqual(left, math.hypot(xy, z), places=14)
            direct = math.hypot(a*(1-math.cos(h)), b-a*math.sin(h), z)
            self.assertAlmostEqual(right, direct, places=14)
            self.assertGreater(left, right)
            gaps.append(1000*(left-right))

            def batch(*angles):
                return guarded_stages(p, q, radius_m=r, side=side, angles_rad=angles)

            for angle in (-side*.02, side*.02):
                sample, = batch(angle).samples
                self.assertEqual(sample.engaged, side*angle < 0)
            for angles in ((0.,), (-.02, .02), (.02, -.02), (.02, .02 + math.tau)):
                self.refused(batch(*angles), f"PROJECTION_T{end}")
        if __name__ == "__main__":
            print(f"{len(gaps)} fixtures, legacy gap {min(gaps):.3f}–{max(gaps):.3f} mm")

    def test_closed_bracket_includes_projection_boundary(self):
        for side in (-1, 1):
            for end in (0, 1):
                p, q = endpoint(side, end)
                _, _, arm = legacy(p, q, side, 0.)
                self.assertEqual(arm["status"], "NONDIFFERENTIABLE_BRACKET")
                self.assertIsNone(arm["r"])
                for angle in (0., -.01, .01, .009):
                    self.refused(evaluate(p, q, side, [angle]), f"PROJECTION_T{end}")

    def test_good_local_arms_cannot_authorize_a_stage_jump(self):
        for side in (-1, 1):
            for end in (0, 1):
                p, q = endpoint(side, end, z=.03)
                a, b = -.02*side, .02*side
                for angle, engaged in ((a, True), (b, False)):
                    length, flag, arm = legacy(p, q, side, angle)
                    self.assertEqual((flag, arm["status"]), (engaged, "OK"))
                    sample, = evaluate(p, q, side, [angle]).samples
                    self.assertEqual(sample.engaged, engaged)
                    self.assertAlmostEqual(sample.length_m, length, places=14)
                    self.assertAlmostEqual(sample.r_m_per_rad, arm["r"], places=12)
                for seq in ([a, b], [b, a], [a, a, b, a]):
                    self.refused(evaluate(p, q, side, seq), f"PROJECTION_T{end}")

    def test_equal_flags_can_hide_interior_cuts(self):
        p, q = endpoint(1, 0)
        for start, stop in ((-.02, 3.5), (.02, math.tau + .02), (-.02, -.02 - 2*math.tau)):
            before, after = [evaluate(p, q, 1, [x]).samples[0] for x in (start, stop)]
            self.assertEqual(before.engaged, after.engaged)
            self.refused(evaluate(p, q, 1, [start, stop]), "PROJECTION_T0")

    def test_cut_between_legacy_stencil_samples(self):
        # The whole straight window fits between the -0.01 and -0.003 probes.
        p, q = [R*(1 + 1e-7), 0, 0], [R*(1 + 5e-7), 0, 0]
        _, _, arm = legacy(p, q, 1, .006)
        self.assertEqual(arm["local_segments"][0]["engaged"], "always")
        self.assertFalse(arm["nondifferentiable_bracket"])
        self.refused(evaluate(p, q, 1, [.006]), "PROJECTION_T0")

    def test_true_tangency_is_continuous_but_bracket_has_no_legacy_arm(self):
        h = 1e-6
        for side in (-1, 1):
            p, q = [A, side*R, 0], [-A, side*R, 0]
            left, el, _ = legacy(p, q, side, -side*h)
            right, er, _ = legacy(p, q, side, side*h)
            self.assertEqual((el, er), (False, True))
            self.assertAlmostEqual(left, 2*A - R*h, places=12)
            self.assertAlmostEqual(right, 2*A + R*h, places=12)
            self.assertEqual(legacy(p, q, side, 0.)[2]["status"], "NONDIFFERENTIABLE_BRACKET")
            for seq in ([0.], [.009], [-.02, 0., .02]):
                self.refused(evaluate(p, q, side, seq), "TANGENCY_BRACKET")
            result = evaluate(p, q, side, [-side*.02, side*.02])
            self.assertEqual(result.status, "OK")
            self.assertEqual([x.engaged for x in result.samples], [False, True])

    def test_allowed_side_projection_equals_the_direct_route(self):
        for side in (-1, 1):
            for end in (0, 1):
                p, q = endpoint(-side, end, z=.03)
                result = evaluate(p, q, side, [-.02, 0., .02])
                self.assertEqual(result.status, "OK")
                self.assertEqual(len(result.samples), 3)
                for x in result.samples:
                    length, _, arm = legacy(p, q, side, x.angle_rad, wrap=False)
                    self.assertFalse(x.engaged)
                    self.assertEqual(arm["status"], "OK")
                    self.assertAlmostEqual(x.length_m, length, places=14)
                    self.assertAlmostEqual(x.r_m_per_rad, arm["r"], places=12)

    def test_helical_pulley_across_atan2_cut_repeated_stages_and_world_frames(self):
        z = .03
        p, q = [A, 0, 0], [-A, 0, z]
        angles = [.08, -.04, -.04, .08]
        # A non-axis-aligned rotation and the kernel's alternate basis (+z -> +x).
        for rot in (np.array([[2, -2, 1], [1, 2, 2], [-2, -1, 2]]) / 3,
                    np.array([[0, 0, 1], [1, 0, 0], [0, 1, 0]])):
            world = np.eye(4)
            world[:3, :3], world[:3, 3] = rot, [.8, -.4, .15]
            for side in (-1, 1):
                result = evaluate(p, q, side, angles, world)
                self.assertEqual(result.status, "OK")
                self.assertEqual([x.angle_rad for x in result.samples], angles)
                self.assertEqual(result.samples, result.samples[::-1])
                for x in result.samples:
                    arc = math.pi + side*x.angle_rad - 2*math.acos(R/A)
                    xy = 2*math.sqrt(A*A - R*R) + R*arc
                    length = math.hypot(xy, z)
                    self.assertTrue(x.engaged)
                    self.assertAlmostEqual(x.length_m, length, places=14)
                    self.assertAlmostEqual(x.r_m_per_rad, -side*R*xy/length, places=9)
                for end in (0, 1):
                    pair = endpoint(side, end, z)
                    self.refused(evaluate(*pair, side, [-.02, .02], world), f"PROJECTION_T{end}")

    def test_reverse_traversal_reverses_side_and_coordinate(self):
        p, q = endpoint(1, 0, z=.03)
        for angles in ([-.04, -.02], [.02, .04]):
            forward = evaluate(p, q, 1, angles)
            reverse = evaluate(q, p, -1, -np.array(angles))
            self.assertEqual((forward.status, reverse.status), ("OK", "OK"))
            for a, b in zip(forward.samples, reverse.samples):
                self.assertEqual(a.engaged, b.engaged)
                self.assertAlmostEqual(a.length_m, b.length_m, places=14)
                self.assertAlmostEqual(a.r_m_per_rad, -b.r_m_per_rad, places=12)
        self.refused(evaluate(p, q, 1, [-.02, .02]), "PROJECTION_T0")
        self.refused(evaluate(q, p, -1, [.02, -.02]), "PROJECTION_T1")

    def test_late_legacy_refusal_discards_successful_prefix(self):
        p, q = [A, 0, 0], [A + .0001, 0, 0]
        self.assertEqual(evaluate(p, q, 1, [.04]).status, "OK")
        reason = "UNRESOLVED_LOCAL_SEGMENT"
        self.assertEqual(legacy(p, q, 1, .002)[2]["status"], reason)
        self.refused(evaluate(p, q, 1, [.04, .002, .04]), reason)

    def test_inconsistent_kernel_result_cannot_escape_with_ok_status(self):
        # Negative controls only. Corrupt the second actual arm after evaluation.
        original = mtu.moment_arm
        p, q = endpoint(1, 0)
        for fault in ("BRANCH_MISMATCH", "NONFINITE"):
            calls = []

            def faulty(*args, **kwargs):
                arm = original(*args, **kwargs)
                calls.append(arm["status"])
                if len(calls) == 2:
                    if fault == "BRANCH_MISMATCH":
                        arm["local_segments"][0]["engaged"] = "never"
                    else:
                        arm["r"] = math.nan
                return arm

            with patch.object(mtu, "moment_arm", faulty):
                self.refused(evaluate(p, q, 1, [-.04, -.03, -.02]), fault)
            self.assertEqual(calls, ["OK", "OK"])

    def test_degenerate_or_unsupported_geometry_has_no_fallback(self):
        p, q = endpoint(1, 0)
        self.refused(evaluate(p, [A, 0, .1], 1, [-.02, .02]), "DEGENERATE_TRANSVERSE")
        for r in (0., R, R/2):
            self.refused(evaluate(p, [r, 0, .1], 1, [.05]), "ENDPOINT_ON_OR_INSIDE")
        for frame in (np.diag([-1, 1, 1, 1]), np.diag([1, 2, 1, 1]), np.eye(3)):
            self.refused(evaluate(p, q, 1, [.05], frame), "INVALID_FRAME")
        far = np.eye(4)
        far[0, 3] = 1e15
        self.refused(evaluate(p, q, 1, [.05], far), "UNRESOLVED_GEOMETRY")

    def test_invalid_inputs_are_not_coerced_to_another_route(self):
        p, q = endpoint(1, 0)
        valid = dict(p_m=p, q0_m=q, radius_m=R, side=1, angles_rad=[.05])
        for name, bad in (
            ("side", [True, 0, 1.5, 2, "1", None, [1]]),
            ("radius_m", [0., -.1, 25., None, math.inf, math.nan, True]),
            ("p_m", [[A, 0], [A, True, 0], [math.nan, 0, 0], [50, 0, 0], [1e308, 0, 0]]),
            ("q0_m", [[A, 0, 1j], [A, -A, math.inf], np.ma.array(q, mask=[1, 0, 0])]),
            ("angles_rad", [[], .02, [.05, math.nan], [None], [[.02]], {.02, .04},
                            [np.timedelta64(1, "s")], np.ma.array([.02], mask=True)]),
        ):
            for value in bad:
                with self.subTest(field=name, value=value):
                    self.refused(guarded_stages(**{**valid, name: value}), "INVALID_INPUT")


if __name__ == "__main__":
    unittest.main()
