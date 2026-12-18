"""Tests never run a contact solver. M04_QA and M04_QSHA enable the real regression set."""
from dataclasses import replace
from itertools import permutations
import json
import os
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

from v4_io import (GEOMETRY_SHA, GL, GM, HEADS, SOL, check_qa, ci, read_geometry,
                   replay, sha, validate, validate_hold)
from assess import stages
from inclusive import mixed
from profiles import LEVELS, distribution, shape_notes
from rings import frame, pass_summary, ring_state
from run_v4 import Observer, module, producer, sources
from slices import csv_profile
from test_v3 import closed, fixture, proper  # synthetic primitives only


class Controls(unittest.TestCase):
    def test_strict_and_inclusive(self):
        method = module(sources(), "crossings")
        self.assertEqual(method.EPS, 1e-6)
        for scale in (.8, 1., 1.2):
            a, b = fixture(scale)
            self.assertEqual(proper(method, a, b), scale != 1.)
            self.assertTrue(method._tri_tri(a[None], b[None])[0])
            self.assertEqual(closed(a, b)[0], "segment")
            self.assertIsNone(closed(a, b+[0., 0., .01]))
            self.assertFalse(method._tri_tri(a[None], b[None]+[0., 0., .01])[0])

    def test_coplanar_support(self):
        tri = np.array([[0., 0., 0.], [1., 0., 0.], [0., 1., 0.]])
        cap = (True, True, False)
        self.assertEqual(closed(tri, tri*[1, -1, 1], cap, cap), ("coplanar_edge", 1000., True))
        self.assertEqual(closed(tri, tri[::-1])[0], "coplanar_area")
        self.assertEqual(closed(tri, -tri)[0], "coplanar_point")

    def test_radial_order_and_collapse(self):
        theta = np.arange(32)*np.pi/16
        a = np.arange(32)
        v = np.column_stack((np.cos(theta), np.sin(theta), np.zeros_like(theta)))
        base = SimpleNamespace(V=v, C=np.zeros((4, 3)), count=3,
                               ids=np.column_stack((a, np.ones_like(a), a)),
                               fixed_rim=np.zeros(32, bool), cap=np.zeros(32, bool))
        ref = frame(base)
        positive = ring_state(v*np.linspace(.2, 1.05, 32)[:, None], ref)
        self.assertAlmostEqual(positive["min_degrees"], 11.25)
        self.assertAlmostEqual(positive["min_fraction"], .2)
        bad = v.copy()
        bad[[10, 11]] = bad[[11, 10]]
        self.assertIn(10, ring_state(bad, ref)["nonpositive_steps"])
        bad[7] = 0
        collapsed = ring_state(bad, ref)
        self.assertEqual(collapsed["zero_slots"], [7])
        self.assertEqual(collapsed["undefined_angles"], [6, 7])

    def test_fallback_observation(self):
        # Fabricated traces, no invocation of _exit_fraction or either resolve.
        observer = Observer.__new__(Observer)
        observer.row = {}
        caller = SimpleNamespace(f_lineno=195, f_locals={"ids": np.array([3, 8])})
        f = SimpleNamespace(f_back=caller, f_locals={"wc": np.array([.1, .9])})
        observer.fractions(f, "return", np.array([.6, np.nan]))
        self.assertEqual(observer.row["fallback"], [8])
        caller.f_lineno = 201
        caller.f_locals = {"ins": np.array([0, 7]), "fk": np.array([1, 2]),
                           "own": np.tile([1, 2], 4)}
        observer.fractions(f, "return", np.array([.7, np.nan]))
        self.assertEqual(observer.row["facet_no_exit"], [[2, 3]])
        self.assertEqual(observer.row["fallback"], [8])
        observer.row["reverse_clamps"] = []
        observer.pending = None
        f.f_locals = {"t_": 1., "f_": 7}
        for f.f_lineno in (209, 210, 210, 210, 210):
            observer.line(f, "line", None)
        self.assertEqual(observer.row["reverse_clamps"], [7])

    def test_emulation_and_wrong_receipt_rejected(self):
        with self.assertRaisesRegex(ci.Rejected, "receipt"):
            read_geometry(b"untrusted", GEOMETRY_SHA)
        with patch.dict(os.environ, MUSCLE04_EMULATE_RIM="1"):
            with self.assertRaisesRegex(ci.Rejected, "emulation-forbidden"):
                with producer(None):
                    self.fail("emulated input was accepted")


@unittest.skipUnless(os.environ.get("M04_QA"), "use the private receipt to enable fixture tests")
class Delivery(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.batch, cls.rows, cls.report, cls.files = check_qa(
            Path(os.environ["M04_QA"]).read_bytes(), os.environ["M04_QSHA"])
        cls.r = cls.report["poses"]

    def test_prior_control_only(self):
        ref = json.loads(self.files["control.json"])
        self.assertEqual(sha(self.files["geometry.zip"]), GEOMETRY_SHA)
        self.assertEqual([ref[k]["v3"]["gl_proper"] for k in ci.POSES], [0, 64, 64, 85, 85])
        self.assertFalse(any(ref[k]["input"]["gl_proper"] for k in ci.POSES))

    def test_lock_subfloat_and_identity(self):
        src = self.batch.surfaces["key154"][GL]
        out = self.rows["key154"][1][GL]
        for locked in (src.fixed_rim, src.cap & ~src.fixed_rim):
            i = np.flatnonzero(locked)[0]
            v = out.V64.copy()
            v[i, 0] = np.nextafter(v[i, 0], np.inf)
            self.assertTrue(ci.identical(v.astype("<f4"), out.surface.V))
            with self.assertRaisesRegex(ci.Rejected, "fixed-f64"):
                validate(src, replace(out, V64=v), "transition")
        for attr in ("ids", "F"):
            value = getattr(out.surface, attr).copy()
            value[[1, 2]] = value[[2, 1]]
            with self.assertRaisesRegex(ci.Rejected, "changed-"+attr):
                validate(src, replace(out, surface=replace(out.surface, **{attr: value})), "transition")

    def test_trace_contact_and_volume_mask(self):
        src = self.batch.surfaces["key154"]
        _, heads, events, stats = self.rows["key154"]
        for label, stage in (("shrink", "trace-fixed"), ("volume", "volume-mask")):
            event, idx, v = next(e for e in events if e[0]["phase"] == label)
            s = src[event["mesh"]]
            wrong = s.cap if label == "shrink" else s.junction & ~s.cap
            forbidden = np.flatnonzero(wrong)[:1]
            with self.assertRaisesRegex(ci.Rejected, stage):
                next(replay(src, heads, [(event, forbidden, v[:1])]))
        with self.assertRaisesRegex(ci.Rejected, "trace-end"):
            list(replay(src, heads, events[:-1]))
        forged = [dict(p) for p in stats["passes"]]
        forged[0]["fallback"] = [1]
        with self.assertRaisesRegex(ci.Rejected, "fallback-log"):
            pass_summary(src, events, dict(stats, passes=forged))

    def test_ach_and_hold(self):
        rows = dict(self.rows)
        cur, *rest = rows["hold154"]
        v = cur[ci.ACH].V.copy()
        v[0, 0] = np.nextafter(v[0, 0], np.float32(np.inf))
        rows["hold154"] = ({**cur, ci.ACH: replace(cur[ci.ACH], V=v)}, *rest)
        with self.assertRaisesRegex(ci.Rejected, "hold"):
            validate_hold(rows)
        self.assertEqual(self.r["hold154"], self.r["key154"])
        self.assertEqual(self.rows["standing"][2], [])

    def test_ids_masks_and_order(self):
        for sid, (surfaces, heads, events, stats) in self.rows.items():
            info = self.r[sid]
            locked = info["locks"]
            self.assertEqual((locked["declared_rim_pairs"], locked["fixed_rim_unique"],
                              locked["ids"], locked["full_cap_slots"]), (35, 32, 8392, 99))
            self.assertEqual(locked["common_cap_parameters"], [5, 5, 7])
            for k in ci.BELLIES:
                self.assertEqual(int(mixed(surfaces[k]).sum()), 64)
            passes = pass_summary(self.batch.surfaces[sid], events, stats)
            for label in ("fallback", "facet_no_exit", "reverse_clamps", "shrink_to_zero"):
                self.assertEqual(passes[label], 0)
            self.assertEqual(stats["calls"], [GM, GL])
            for k in (SOL, ci.ACH):
                self.batch.surfaces[sid][k].check_input(surfaces[k])

    def test_no_degenerate_or_reversed_ring(self):
        for r in self.r.values():
            rings = r["rings"]
            states = [state for g in rings["stages"].values() for state in g.values()]
            states.extend(x["state"] for x in rings["writes"])
            for state in states:
                for k in ("nonpositive_projection_slots", "nonpositive_steps", "zero_slots",
                          "undefined_angles", "non_simple", "center_outside"):
                    self.assertEqual(state[k], [])
                self.assertGreater(state["min_fraction"], 0)
                self.assertGreater(state["min_degrees"], 0)

    def test_both_heads_both_precisions(self):
        for r in self.r.values():
            self.assertFalse(any(x["own_all"] for x in r["rings"]["writes"]))
            for state in r["states"].values():
                for k in HEADS:
                    data = state["self"][k]
                    self.assertEqual(data["pairs"], [])
                    self.assertEqual(data["vtk"]["segments"], 0)
                    self.assertEqual(data["method"]["count"], 0)
                    self.assertEqual(state["mesh"][k]["degenerate_faces"], 0)

    def test_directional_coverage_and_seam(self):
        expected = {a+"_in_"+b for a, b in permutations(ci.BELLIES, 2)}
        for sid, r in self.r.items():
            for q in r["states"].values():
                for label in ("directed", "probes", "mixed"):
                    self.assertEqual(set(q[label]), expected)
                probes = [t for d in q["probes"].values() for t in d.values()]
                self.assertEqual(sum(d["vertices"] for d in q["directed"].values()), 14796)
                self.assertEqual(sum(d["tested"] for d in probes), 73920)
                self.assertEqual(sum(d["tested"] for d in q["mixed"].values()), 1536)
                all_measures = probes + list(q["mixed"].values()) + list(q["directed"].values())
                self.assertFalse(any(d["above_surface_band"] for d in all_measures))
                for g in q["seam"].values():
                    self.assertEqual(g["fixed"]["final"], g["fixed"]["retained"])
                self.assertEqual(sum(p["mixed_strict"] for p in q["inter"].values()),
                                 0 if sid == "standing" else 17)

    def test_sections_csv_and_shape(self):
        self.assertEqual(csv_profile(self.r), self.files["profiles.csv"])
        self.assertEqual(len(self.files["profiles.csv"].splitlines()), 541)
        for sid, r in self.r.items():
            self.assertEqual(distribution(r["profiles"]), self.report["distribution"][sid])
            for stage, levels in r["profiles"].items():
                self.assertEqual(set(map(int, levels)), set(LEVELS))
                for sample in levels.values():
                    for m in sample["muscles"].values():
                        self.assertTrue(m["valid"])
                        self.assertLess(m["shoelace_error_mm2"], 1e-8)
                        self.assertLess(m["polygonize_error_mm2"], 1e-8)
                    if stage != "C":
                        self.assertFalse(any(sample["overlap"]["pairs_mm2"].values()))
            actual = shape_notes(self.batch.surfaces[sid], stages(self.rows[sid])["F64"])
            self.assertEqual(actual, self.report["shape"][sid])


if __name__ == "__main__":
    unittest.main()
