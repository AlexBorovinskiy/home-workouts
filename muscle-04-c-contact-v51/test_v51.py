"""Run with no artifacts for synthetic controls, or set M04_QA to the private receipt."""
from dataclasses import replace
from itertools import permutations
import os
from pathlib import Path
import unittest
from unittest.mock import patch

import numpy as np
from shapely import box

from v51_io import (GEOMETRY_SHA, GL, GM, HEADS, SOL, check_qa, ci, contact_mask, replay,
                    sha, validate, validate_hold, weights)
from evidence51 import plane_table, shape_tables
from inclusive import classify, scan
from metrics5 import offsets_csv, probes_csv
from neighbours5 import Mesh
from planes51 import budget
from profiles import LEVELS
from run51 import preflight, producer
from shape51 import STATES, stretches
from visibility51 import nearest

RECEIPT = "e3982a46f4485d9f4e50a5dac548dcfe9158f54a3aa4f116b992ffd0c863f78e"


class Analytic(unittest.TestCase):
    def test_rotated_maps(self):
        rng = np.random.default_rng(51)
        raw = np.array([[0., 0., 0.], [2., -1., 0.], [1., 3., 0.]])
        for i in range(10):
            q0, q1 = (np.linalg.qr(rng.normal(size=(3, 3)))[0] for _ in range(2))
            a = raw @ q0 + rng.normal(size=3)
            for major, minor in ((1., 1.), (3., .25)):
                b = (raw*[major, minor, 1.]) @ q1 + rng.normal(size=3)
                hi, lo = stretches(a[None], b[None])
                self.assertAlmostEqual(hi.item(), major, 12)
                self.assertAlmostEqual(lo.item(), minor, 12)
        with self.assertRaises(np.linalg.LinAlgError):
            stretches(np.zeros((1, 3, 3)), raw[None])
        with self.assertRaisesRegex(ci.Rejected, "stretch-finite"):
            stretches(raw[None], np.zeros((1, 3, 3)))

    def test_views(self):
        base = np.array([[0., 0., 0.], [1., 0., 0.], [0., 1., 0.]])
        p = base.mean(0)
        self.assertEqual(nearest(p, base[None]), 0)
        for offset, expected in [([0, 0, 2], 2), ([3, 0, 2], 0), ([0, 0, -3], 0)]:
            self.assertEqual(nearest(p, np.stack([base, base+offset])), expected)
        self.assertEqual(nearest(p, np.zeros((1, 3, 3))), -np.inf)
        self.assertEqual(nearest(p, np.stack([base, base[::-1]+[0, 0, 3]])), 3)

    def test_centroid_partition_and_loss(self):
        raw = box(19, -3, 21, -1)
        new = box(19, -4, 22, -2)
        z = budget(raw, new)
        self.assertEqual(z["sectors_mm2"]["gain"], dict(AM=0, AL=0, PM=1, PL=3))
        self.assertEqual(z["sectors_mm2"]["loss"], dict(AM=1, AL=1, PM=0, PL=0))
        self.assertEqual(z["net_mm2"], 2)

    def test_taper_and_wrap(self):
        lu = np.zeros(5*32+2)
        self.assertTrue((weights(lu) == 1).all())
        ring = lu[1:-1].reshape(-1, 32)
        ring[:, 0] = -1.
        w = weights(lu)
        self.assertTrue((w[:, 0] == 0).all())
        np.testing.assert_array_equal(w[:, 1], w[:, -1])
        self.assertAlmostEqual(w[0, 1], (2-np.exp(-1/2.5)-np.exp(-2/2.5))/3)
        self.assertGreater(w[1, 2], w[1, 1])
        ring[2, :] = -.1
        self.assertFalse(weights(lu)[2].any())
        self.assertLess(weights(lu)[1, 2], w[1, 2])
        np.testing.assert_array_equal(weights(lu)[0], w[0])

    def test_inclusive_and_shared_id(self):
        a = ((0, 0, 0), (4, 0, 0), (0, 4, 0))
        b = ((0, 0, 0), (4, 0, 0), (0, 0, 2))
        protected = (True, True, False)
        self.assertEqual(classify(a, b, 1000, protected, protected), ("segment", 4., True))
        self.assertEqual(classify(a, b, 1000, protected), ("segment", 4., False))
        self.assertEqual(classify(a, a, 1000)[0], "coplanar_area")
        same = Mesh(np.array([*a, b[-1]], float), np.array([[0, 1, 2], [0, 1, 3]], dtype="<i4"))
        duplicate = Mesh(same.V[same.F].reshape(-1, 3), np.arange(6, dtype="<i4").reshape(2, 3))
        self.assertEqual(scan(same), {})
        self.assertEqual(scan(duplicate)[0, 1][0], "segment")

    def test_rejected_inputs(self):
        with self.assertRaisesRegex(ci.Rejected, "receipt"):
            check_qa(b"altered", RECEIPT)
        with self.assertRaisesRegex(ci.Rejected, "emulation"):
            with patch.dict(os.environ, MUSCLE04_EMULATE_RIM="1"), producer(None):
                self.fail("emulated rim")


@unittest.skipUnless(os.environ.get("M04_QA"), "private archive not provided")
class Recorded(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        raw = Path(os.environ["M04_QA"]).read_bytes()
        cls.batch, cls.rows, cls.report, cls.files = check_qa(raw, RECEIPT)
        cls.data = cls.report["sections_and_shape"]

    def test_binding_and_locks(self):
        self.assertEqual(sha(self.files["geometry.zip"]), GEOMETRY_SHA)
        with producer(self.batch) as tc:
            with patch.object(tc, "run_key", side_effect=AssertionError):
                preflight(tc, self.batch)
        for sid, (current, heads, _, _) in self.rows.items():
            source = self.batch.surfaces[sid]
            for k in ci.NAMES:
                for field in (*ci.STATIC, "C"):
                    self.assertTrue(ci.identical(getattr(source[k], field), getattr(current[k], field)))
                if k in (SOL, ci.ACH) or sid == "standing":
                    source[k].check_input(current[k])
            for k in HEADS:
                validate(source[k], heads[k])
                s = source[k]
                self.assertEqual(int((s.junction & contact_mask(s)).sum()), 224)
            locks = self.report["poses"][sid]["locks"]
            self.assertEqual((locks["ids"], locks["full_cap_slots"], locks["fixed_rim_unique"],
                              locks["declared_rim_pairs"]), (8392, 99, 32, 35))

    def test_ulp_cap_and_ids(self):
        source = self.batch.surfaces["key154"][GM]
        head = self.rows["key154"][1][GM]
        for mask in (source.fixed_rim, source.cap & ~source.fixed_rim & (source.ids[:, 2] >= 0)):
            i = np.flatnonzero(mask)[0]
            v = head.V64.copy()
            v[i, 2] = np.nextafter(v[i, 2], np.inf)
            self.assertTrue(ci.identical(v.astype("<f4"), head.surface.V))
            with self.assertRaisesRegex(ci.Rejected, "fixed-f64"):
                validate(source, replace(head, V64=v))
        ids = source.ids.copy()
        ids[[3, 7]] = ids[[7, 3]]
        with self.assertRaisesRegex(ci.Rejected, "changed-ids"):
            validate(source, replace(head, surface=replace(head.surface, ids=ids)))

    def test_compensation_and_hold(self):
        validate_hold(self.rows)
        r = self.rows["hold154"]
        with self.assertRaisesRegex(ci.Rejected, "hold-history"):
            validate_hold({**self.rows, "hold154": (*r[:2], r[2][1:], r[3])})
        source = self.batch.surfaces["key154"]
        _, heads, events, _ = self.rows["key154"]
        e, need, logs = events[0]
        s = source[e["mesh"]]
        movable = s.junction & contact_mask(s)
        self.assertTrue((logs[1, movable] != logs[0, movable]).any())
        self.assertTrue(ci.identical(logs[1, movable], logs[2, movable]))
        with self.assertRaisesRegex(ci.Rejected, "weight-field"):
            replay(source, heads, [(dict(e, weights_sha256="wrong"), need, logs), *events[1:]])
        for stage, mask, expected in ((1, s.cap, "trace-area"), (2, movable, "trace-global")):
            bad = logs.copy()
            bad[stage, np.flatnonzero(mask)[0]] += .001
            with self.assertRaisesRegex(ci.Rejected, expected):
                replay(source, heads, [(e, need, bad), *events[1:]])

    def test_six_directions_and_intersections(self):
        keys = {a+"_in_"+b for a, b in permutations(ci.BELLIES, 2)}
        for sid, expected in zip(ci.POSES, (0, 209, 209, 245, 245), strict=True):
            rec = self.report["poses"][sid]
            passes = rec["rings"]["passes"]
            self.assertEqual(passes["reverse"], expected)
            for name in ("vertex_no_exit", "facet_no_exit", "reverse_clamps", "vertex_floor", "facet_floor"):
                self.assertEqual(passes[name], 0)
            for stage in ("F64", "F32"):
                s = rec["states"][stage]
                for field in ("directed", "probes", "mixed"):
                    self.assertEqual(set(s[field]), keys)
                self.assertEqual(sum(d["tested"] for d in s["mixed"].values()), 1536)
                self.assertEqual(s["metrics"]["all_strict"], 18 if expected else 0)
                self.assertEqual(sum(t["groups"]["mixed"]["proper"] for t in s["inter"].values()),
                                 17 if expected else 0)
                for c in s["segment_counts"].values():
                    self.assertEqual(c["segments"], c["touches_cap"])
                for k in HEADS:
                    self.assertEqual(s["self"][k]["pairs"], [])
                    self.assertEqual(s["self"][k]["vtk"]["segments"], 0)
                    self.assertEqual(s["mesh"][k]["normal_turn_over_90"], 0)
                    for name in ("non_simple", "nonpositive_steps", "center_outside", "zero_slots"):
                        self.assertEqual(rec["rings"]["stages"][stage][k][name], [])
            for phase in rec["phases"]:
                self.assertTrue(all(not r["self_pairs"] for r in phase["stages"].values()))

    def test_face_and_window_controls(self):
        for k, counts in ((GM, [0, 0, 0, 1, 1]), (GL, [0, 5, 5, 5, 5])):
            for sid, n in zip(ci.POSES, counts, strict=True):
                for mode in ("F64", "F32"):
                    stage = self.data[sid]["shape"][k]["stages"][mode]
                    self.assertEqual(stage["newly_at_terminal"], n)
                    self.assertEqual(stage["newly_sharp"], n)
                    self.assertEqual(stage["distortion"]["count"], 5024)
        low = self.data["key154"]["shape"]
        gm, gl = low[GM]["stages"], low[GL]["stages"]
        for mode, angle, stretch in (("v5", 110.19485, 6.16373), ("F64", 54.18084, 2.55423)):
            self.assertAlmostEqual(gm[mode]["windows"]["GM"]["edge_deg"], angle, 4)
            self.assertAlmostEqual(gl[mode]["distortion"]["target"]["large"], stretch, 4)
            self.assertAlmostEqual(gm[mode]["distortion"]["target"]["area_ratio"], .25502, 4)
        self.assertEqual(gl["F64"]["radial_peak_label"], [71, 3])
        self.assertEqual(gl["F64"]["distortion"]["maximum"]["face"], 4764)

    def test_matched_views(self):
        for sid, rec in self.report["visibility"].items():
            for mode in ("C", "v4", "v5", "F64"):
                inner = int(mode == "F64" or (mode == "v5" and sid == "key120"))
                for label, iso, group in (("GM", 16, 0), ("GL_in", 36, inner), ("GL_out", 24, 24)):
                    r = rec["windows"][label]["stages"][mode]
                    self.assertEqual((r["isolated"], r["assembled"]), (iso, group))
            self.assertEqual(rec["outline"]["F64"]["defining_mesh"], [SOL]*13)

    def test_plane_partition(self):
        for rec in self.data.values():
            for k in HEADS:
                self.assertEqual(len(rec["shape"][k]["stages"]["C"]["ring_area_mm2"]), 79)
            for frame in ("author", "anatomy"):
                data = rec["planes"][frame]
                self.assertEqual(set(int(h) for h in data), set(LEVELS))
                for levels in data.values():
                    self.assertEqual(set(levels), set(STATES))
                    for p in levels.values():
                        self.assertTrue(all(x["valid"] for x in p["muscles"].values()))
                        u = p["union"]
                        self.assertAlmostEqual(u["gain_mm2"]-u["loss_mm2"], u["net_mm2"], 9)
                        for label in ("gain", "loss"):
                            self.assertAlmostEqual(sum(u["sectors_mm2"][label].values()), u[label+"_mm2"], 9)
                    if frame == "anatomy":
                        g = levels["F64"]["union"]["sectors_mm2"]["gain"]
                        self.assertEqual(g["AM"] + g["AL"], 0.)
        low = self.data["key154"]["planes"]["anatomy"]["40"]
        for name, pm, pl in (("v5", 18.992, 24.099), ("F64", 20.368, 21.386)):
            g = low[name]["union"]["sectors_mm2"]["gain"]
            self.assertAlmostEqual(g["PM"], pm, 3)
            self.assertAlmostEqual(g["PL"], pl, 3)

    def test_scene_scope(self):
        for sid, scene in self.report["neighbours"]["poses"].items():
            self.assertEqual(set(scene), {"tibialis_post", "tibia", "fibula"})
            for target in scene.values():
                for k in HEADS:
                    h = target["heads"][k]
                    self.assertEqual(set(h), {"C", "F64", "F32"})
                    for rec in h.values():
                        self.assertTrue(rec["exterior_witness"])
                        self.assertEqual(rec["all_pairs"], 0)
                        self.assertEqual(rec["matched_face"]["face"], 4625 if k == GM else 4636)
                        self.assertEqual(len(rec["matched_face"]["samples_mm"]), 7)
                        if sid == "standing":
                            self.assertIsNone(rec["min_sample_mm"])
                        else:
                            self.assertGreater(rec["conservative_lower_mm"], 0.)

    def test_all_tables(self):
        tables = {**shape_tables(self.data), "planes.csv": plane_table(self.data),
                  "offsets.csv": offsets_csv(self.batch, self.rows),
                  "directions.csv": probes_csv(self.report["poses"])}
        for name, content in tables.items():
            self.assertEqual(self.files[name], content, name)


if __name__ == "__main__":
    unittest.main()
