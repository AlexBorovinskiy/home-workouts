"""Local engineering controls only. No whole-trace contact sweep or RK stage audit."""

import importlib.util
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import numpy as np

if __package__:
    from . import heel_landing as land
else:
    import heel_landing as land


class ConstantInertia:
    """Manufactured problem in SI, I=2, constant torque -4, q=5/16-t-t²."""

    @staticmethod
    def descending(s):
        return s[0] > 0 and s[1] < 0

    @staticmethod
    def free(s, duration, parts):
        def derivative(z):
            return np.array([z[1], -2., 0., -4., 0.])
        return land.rk4(derivative, np.r_[s, 0., 0.], duration)

    @staticmethod
    def invariants(s):
        return np.array([2*s[1], 4*s[0] + s[1]**2])

    @staticmethod
    def remainder(a, duration):
        return dict(end=land.state([0., 0., a]), reaction_integral_Nms=4*duration,
                    external_integral_Nms=-4*duration)


def cli(script, *args):
    return subprocess.run([sys.executable, "-B", str(script), *args], text=True, capture_output=True)


class LandingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.script = Path(land.__file__).resolve()
        cls.model = land.load_pinned()
        proc = cli(cls.script)
        if proc.returncode or proc.stderr:
            raise AssertionError(proc.stderr)
        cls.doc = json.loads(proc.stdout)
        json.dumps(cls.doc, allow_nan=False)

    def test_manufactured_descending_solution(self):
        r = land.localize(ConstantInertia(), np.array([5/16, -1., .5]), 0., .5)
        self.assertEqual(r["status"], land.OK)
        lo, hi = r["root"]["bracket_s"]
        self.assertLessEqual(lo, .25)
        self.assertGreaterEqual(hi, .25)
        self.assertAlmostEqual(r["pre"]["v_rad_s"], -1.5, places=12)
        self.assertAlmostEqual(r["jump_J_Nms"], 3., places=12)
        self.assertAlmostEqual(r["jump_delta_E_J"], -2.25, places=12)
        self.assertAlmostEqual(r["total_contact"]["momentum_Nms"], 4., places=12)
        self.assertAlmostEqual(r["omit_jump_residual"]["momentum_Nms"], 3., places=12)
        self.assertAlmostEqual(r["omit_jump_residual"]["energy_J"], -2.25, places=12)

    def test_no_bracket_or_wrong_direction_unknown(self):
        for v in (-1., 1., 0.):
            r = land.localize(ConstantInertia(), np.array([5/16, v, .5]), 0., .1)
            self.assertEqual(r["status"], "UNKNOWN")
            self.assertNotIn("post", r)

    def test_reject_release_during_remainder(self):
        # A test input to the local constraint only. No producer parameters change.
        system = land.Heel(self.model, 1.)
        release = self.model.a_floor(self.model.SYN_HR)
        bad = system.remainder(.99 * release, .001)
        self.assertGreater(bad["required_start_Nm"], 0.)
        self.assertLess(bad["required_end_Nm"], 0.)
        self.assertIsNone(bad["end"])
        self.assertIsNone(bad["reaction_integral_Nms"])
        fixture = ConstantInertia()
        fixture.remainder = system.remainder
        r = land.localize(fixture, np.array([5/16, -1., .99 * release]), 0., .5)
        self.assertEqual(r["status"], "INADEQUATE")
        self.assertNotIn("total_contact", r)
        self.assertIsNone(r["remainder"]["end"])

    def test_provenance_and_equal_width_shift(self):
        self.assertEqual(self.doc["producer"], "170bf732f4367d66661c0ef0973df2aa28f32cf2")
        self.assertEqual(self.doc["git_blobs"], {"heel_raise.py": "2007f5b9e28ca13ee9d8e528aa51515afb60712f",
                                                 "ankle_sandbox.py": "c5ff3ab7e7c71cffaa72f3fb2516aa4978655baa"})
        self.assertFalse(self.doc["prefixes_replayed"])
        self.assertEqual([c["anchor"]["dt_us"] for c in self.doc["cases"]], [1000, 500, 250, 125])
        for c in self.doc["cases"]:
            dt = c["anchor"]["dt_us"] / 1e6
            base, shifted = c["windows"]
            self.assertEqual(base["start"], c["anchor"]["state"])
            self.assertEqual(abs(shifted["shift_dt"]), .5)
            self.assertNotEqual(shifted["start"], base["start"])
            for x, y in zip(base["grid_s"], shifted["grid_s"], strict=True):
                self.assertAlmostEqual(y - x, dt * shifted["shift_dt"], places=14)
            for w in (base, shifted):
                lo, hi = w["grid_s"]
                self.assertAlmostEqual(hi - lo, dt, places=14)
                self.assertTrue(lo < w["localized"]["root"]["time_s"] < hi)
            self.assertAlmostEqual(base["localized"]["root"]["time_s"],
                                   shifted["localized"]["root"]["time_s"], places=12)

    def test_same_q_jump_and_omission(self):
        p = self.model.SYN_HR
        inertia = p["m"] * (p["l_f"] * math.cos(p["beta"]))**2
        for case in self.doc["cases"]:
            for w in case["windows"]:
                r = w["localized"]
                self.assertEqual(r["status"], land.OK)
                pre, post = r["pre"], r["post"]
                v = pre["v_rad_s"]
                self.assertEqual((pre["q_rad"], post["q_rad"], post["v_rad_s"]), (0., 0., 0.))
                self.assertEqual(pre["activation"], post["activation"])
                self.assertLess(v, 0.)
                self.assertAlmostEqual(r["jump_J_Nms"], -inertia*v, places=14)
                self.assertAlmostEqual(r["jump_delta_E_J"], -inertia*v*v/2, places=14)
                self.assertLessEqual(r["root"]["width_s"], land.ROOT_WIDTH_S)
                before, after = r["root"]["bracket_q_rad"]
                self.assertTrue(before > 0 >= after)
                for key, jump in [("momentum_Nms", r["jump_J_Nms"]), ("energy_J", r["jump_delta_E_J"])]:
                    full = r["balance_residual"][key]
                    omitted = r["omit_jump_residual"][key]
                    self.assertAlmostEqual(full, 0., places=11)
                    self.assertAlmostEqual(omitted, jump, places=11)
                    self.assertGreater(abs(omitted), abs(full))

    def test_reaction_separate_from_jump(self):
        p = self.model.SYN_HR
        for c in self.doc["cases"]:
            u = c["anchor"]["u"]
            for w in c["windows"]:
                r = w["localized"]
                rem = r["remainder"]
                self.assertGreaterEqual(rem["required_min_Nm"], 0.)
                self.assertEqual(rem["reaction_work_J"], 0.)
                force_moment = p["r"] * p["Fmax"]
                gravity = p["m"] * p["g"] * p["l_f"] * math.cos(p["beta"])
                # Independent Gauss-Legendre quadrature of the held reaction.
                x, weights = np.polynomial.legendre.leggauss(8)
                half = rem["duration_s"] / 2
                a0 = r["post"]["activation"]
                a = u + (a0 - u) * np.exp(-half*(1+x)/p["tau"])
                integral = half * (weights @ (gravity - force_moment*a))
                self.assertAlmostEqual(rem["reaction_integral_Nms"], integral, places=14)
                self.assertAlmostEqual(r["total_contact"]["momentum_Nms"], r["jump_J_Nms"] + integral, places=14)

    def test_projection_phase_contrast(self):
        base, shifted = self.doc["cases"][0]["windows"]
        self.assertGreater(base["projection_step"]["projection_only"]["energy_J"], 0)
        self.assertLess(shifted["projection_step"]["projection_only"]["energy_J"], 0)
        for w in (base, shifted):
            self.assertLess(w["localized"]["jump_delta_E_J"], 0.)

    @unittest.skipUnless(importlib.util.find_spec("scipy"), "optional local DOP853 comparison")
    def test_dop853_in_momentum_coordinates(self):
        from scipy.integrate import solve_ivp
        m = self.model
        p = m.SYN_HR

        def stop(t, z):
            return z[0]

        stop.terminal = True
        stop.direction = -1

        def inertia(q):
            return p["m"] * (p["l_f"] * math.cos(q + p["beta"]))**2

        for c in self.doc["cases"]:
            h, u = c["anchor"]["dt_us"] / 1e6, c["anchor"]["u"]
            for w in c["windows"]:
                s, result = w["start"], w["localized"]

                def derivative(t, z):
                    q, momentum = z
                    v = momentum / inertia(q)
                    a = u + (s["activation"] - u) * math.exp(-t / p["tau"])
                    motor = p["r"] * m.force(p, q, v, a)[0]
                    gravity = p["m"] * p["g"] * p["l_f"] * math.cos(q + p["beta"])
                    return [v, motor - gravity - p["c"]*v - momentum*v*math.tan(q + p["beta"])]

                initial = [s["q_rad"], inertia(s["q_rad"]) * s["v_rad_s"]]
                sol = solve_ivp(derivative, (0, h), initial, method="DOP853", events=stop,
                                rtol=1e-12, atol=1e-16, max_step=h/24)
                self.assertEqual(sol.status, 1)
                lo, hi = result["root"]["offset_bracket_s"]
                self.assertTrue(lo <= sol.t_events[0][0] <= hi)
                p_hit = sol.y_events[0][0, 1]
                self.assertAlmostEqual(-p_hit, result["jump_J_Nms"], places=11)
                self.assertAlmostEqual(-p_hit**2 / (2*inertia(0.)), result["jump_delta_E_J"], places=12)

    def test_modified_source_dependency_and_seed_refused(self):
        names = [*land.BLOBS, "heel_landing_seeds.json"]
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            script = root / self.script.name
            script.write_bytes(self.script.read_bytes())
            for bad in names:
                for name in names:
                    data = (self.script.parent / name).read_bytes()
                    (root / name).write_bytes(data + (b"!" if name == bad else b""))
                proc = cli(script)
                self.assertEqual((proc.returncode, proc.stdout), (2, ""))
                self.assertIn(bad, proc.stderr)


if __name__ == "__main__":
    unittest.main()
