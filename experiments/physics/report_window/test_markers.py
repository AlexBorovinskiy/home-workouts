"""Exercise the signed marker CLI and observe the pinned simulator's actual RK inputs."""

import json
import sys
import unittest

import numpy as np

import adapter
from test_adapter import run_cli


ZERO = "EXCITATION_SATURATED_ZERO"
RESUME = "EXCITATION_RESUMED_POSITIVE"
CROSS = "CROSSED_VERTICAL"


def strict_report(*args):
    def reject(token):
        raise AssertionError(f"non-JSON constant {token}")

    proc = run_cli("markers", *args)
    if proc.returncode:
        raise AssertionError(proc.stderr)
    doc = json.loads(proc.stdout, parse_constant=reject)
    json.dumps(doc, allow_nan=False)
    return doc


def observed_run(model, ms, v):
    """Read u on entry to each rhs call. No change to the controller or rhs."""
    inputs = []
    code = model.rhs.__code__

    def observe(frame, event, _):
        if event == "call" and frame.f_code is code:
            inputs.append(frame.f_locals["u"])

    ref = np.radians(3.)
    previous = sys.getprofile()
    try:
        sys.setprofile(observe)
        raw, a_ref = model.simulate_fb(model.SYN, ref, np.radians(v), ref, 4, 1, 10, ms / 1000)
    finally:
        sys.setprofile(previous)
    return raw, a_ref, np.array(inputs).reshape(len(raw), 4)


class BoundaryTests(unittest.TestCase):
    def test_strict_signs_and_first_positive_after_zero(self):
        ref = np.radians(3.)
        rows = np.zeros((6, 4))
        rows[:, 0] = np.arange(6) * 0.001
        rows[:, 1] = ref
        rows[1, 1] = 0.  # u=0, but qdot=0 and q=0 satisfy neither strict predicate.
        rows[2, 2] = rows[5, 2] = -0.125
        rows[3, 2] = np.nextafter(-0.125, 0.)  # Tiny positive u, still negative qdot.
        rows[4, 1] = np.nextafter(0., -1.)
        self.assertIsNone(adapter.sample_markers(rows[:2], 0.125)[RESUME])
        events = adapter.sample_markers(rows, 0.125)
        self.assertEqual([events[k]["index"] for k in (ZERO, RESUME, CROSS)], [2, 3, 4])

    def test_control_at_last_included_sample(self):
        trace = np.zeros((5001, 4))
        trace[:, 0] = np.arange(5001) * 0.002
        trace[:, 1] = np.radians(3.)
        trace[:-1, 2] = -0.125
        result = adapter.present(trace, dt_ms=2, lower_deg=-5., upper_deg=None, a_ref=0.125)
        self.assertEqual(result["markers"][RESUME]["index"], 5000)
        self.assertEqual(result["markers"][RESUME]["observed_s"], 10.)
        self.assertEqual(result["status"], "NOT_RECOVERED_BY_HORIZON")
        self.assertEqual(result["included_rows"], len(trace))

    def test_no_side_channel_from_stop_or_later_samples(self):
        trace = np.zeros((5001, 4))
        trace[:, 0] = np.arange(5001) * 0.002
        trace[:, 1] = np.radians(3.)
        trace[0, 2] = -0.125
        trace[1, 1] = np.radians(-6.)  # Exclude this crossing and the later positive control.

        def report():
            return adapter.present(trace, dt_ms=2, lower_deg=-5., upper_deg=None, a_ref=0.125)

        saved = report()
        self.assertEqual(saved["markers"][ZERO]["index"], 0)
        self.assertIsNone(saved["markers"][RESUME])
        self.assertIsNone(saved["markers"][CROSS])
        trace[2:] = np.nan
        self.assertEqual(report(), saved)
        trace[0, 3] = np.nan
        self.assertEqual(report()["markers"], {ZERO: None, RESUME: None, CROSS: None})
        json.dumps(report(), allow_nan=False)
        with self.assertRaises(ValueError):
            adapter.sample_markers(trace[:0], np.nan)


class MarkerCliTests(unittest.TestCase):
    def test_only_fixed_cases(self):
        for args in (("--prefix",), ("--dt-ms", "1"), ("--v0-deg-s", "-7.5"),
                     ("--dt-ms", "1", "--v0-deg-s", "nan"),
                     ("--dt-ms", "1", "--v0-deg-s", "-7.25")):
            proc = run_cli("markers", *args)
            self.assertEqual((proc.returncode, proc.stdout), (2, ""))

    def test_twelve_runs_and_zoh_against_actual_rhs(self):
        model = adapter.load_model()
        matrix = strict_report()
        self.assertEqual(matrix["source"]["blob"], "c5ff3ab7e7c71cffaa72f3fb2516aa4978655baa")
        self.assertTrue(matrix["marker_semantics"]["informational_only"])
        self.assertEqual(len(matrix["runs"]), 12)
        # Indices at 1 ms from QA #7793815191. The other clocks also use observed inputs.
        qa = {-7: (135, 324, None, None), -7.5: (54, 683, None, None),
              -8: (21, None, 880, 1916), -10: (0, None, 386, 915)}
        for i, ms in enumerate((2, 1, 0.5)):
            for j, v in enumerate(qa):
                with self.subTest(ms=ms, v=v):
                    raw, ref, stages = observed_run(model, ms, v)
                    u = stages[:, 0]
                    self.assertTrue(np.all(stages == u[:, None]))
                    self.assertTrue(np.array_equal(u, adapter.reconstruct_excitation(raw, ref)))
                    t, q, speed, a = raw.T
                    # Raw control only. Do not publish post-exit terminal metrics.
                    last = t >= 8.
                    held = (np.degrees(abs(q[last] - np.radians(3.)).max()) < 0.01
                            and np.degrees(abs(speed[last]).max()) < 0.01)
                    self.assertEqual(held, v in (-7, -7.5))
                    zero = next(k for k in range(len(t)) if u[k] == 0 and speed[k] < 0)
                    resume = next((k for k in range(zero + 1, len(t)) if u[k] > 0), None)
                    cross = next((k for k in range(len(t)) if q[k] < 0), None)
                    exit_at = next((k for k in range(len(t)) if q[k] < np.radians(-5.)), None)
                    if ms == 1:
                        self.assertEqual((zero, resume, cross, exit_at), qa[v])
                    self.assertGreater(a[zero], 0.)
                    if zero:
                        self.assertGreater(u[zero - 1], 0.)  # End-state indexing would shift the marker.
                    case = strict_report("--dt-ms", str(ms), "--v0-deg-s", str(v), "--prefix")
                    run, = case["runs"]
                    prefix = np.asarray(run.pop("prefix"), dtype=np.float64)
                    self.assertEqual(run, matrix["runs"][4 * i + j])
                    self.assertEqual((run["dt_ms"], run["v0_deg_s"], run["a_ref"]), (ms, v, ref))
                    stop = len(t) if exit_at is None else exit_at
                    self.assertEqual(run["included_rows"], stop)
                    self.assertEqual(prefix.shape, (stop, 4))
                    self.assertTrue(prefix.tobytes() == raw[:stop].tobytes(), "changed prefix")
                    expected = "RECOVERED" if v in (-7, -7.5) else "OUT_OF_REPORTING_DOMAIN"
                    self.assertEqual(run["status"], expected)
                    self.assertEqual(resume is not None, exit_at is None)
                    self.assertEqual(cross is None, exit_at is None)
                    markers = run.pop("markers")
                    for key, k in ((ZERO, zero), (RESUME, resume), (CROSS, cross)):
                        if k is None:
                            self.assertIsNone(markers[key])
                            continue
                        self.assertLess(k + 1, stop)  # At least one more sample survived the marker.
                        marker = dict(index=k, previous_s=t[k - 1] if k else None, observed_s=t[k])
                        if key != CROSS:
                            marker.update(u_reconstructed=u[k], qdot_rad_s=speed[k], activation=a[k])
                        self.assertEqual(markers[key], marker)
                    plain = adapter.present(raw, dt_ms=ms, lower_deg=-5., upper_deg=None)
                    self.assertEqual({k: run[k] for k in plain}, plain)


if __name__ == "__main__":
    unittest.main()
