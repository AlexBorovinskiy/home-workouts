"""Synthetic and hash-pinned evidence tests. Set M04_QA for the private regression suite."""
from dataclasses import replace
from itertools import permutations
import os
from pathlib import Path
import unittest
from unittest.mock import patch

import numpy as np

from v5_io import (GL, GM, HEADS, SOL, GEOMETRY_SHA, check_qa, ci, contact_mask,
                   replay, sha, spread, validate, validate_hold)
from inclusive import classify, scan
from metrics5 import matched_csv, offsets_csv, probes_csv, rings_csv, sections_csv
from neighbours5 import Mesh, against, locator
from profiles import LEVELS
from run_v5 import preflight, producer
from shape5 import degrees, edge_map, ring_area
from rings import frame

RECEIPT = "bdb25eb056ebb793ae8350306406035359f0dbd5ca22a69a4d8d8e6170e8465e"


class Controls(unittest.TestCase):
    def test_inclusive_edge_and_cap(self):
        a = ((0, 0, 0), (4, 0, 0), (0, 4, 0))
        b = ((0, 0, 0), (4, 0, 0), (0, 0, 2))
        fixed = (True, True, False)
        self.assertEqual(classify(a, b, 1000, fixed, fixed), ("segment", 4., True))
        self.assertEqual(classify(a, b, 1000, fixed), ("segment", 4., False))
        self.assertEqual(classify(a, a, 1000)[0], "coplanar_area")
        self.assertIsNone(classify(a, tuple((x, y, z+1) for x, y, z in b), 1000))

    def test_mesh_indices(self):
        x = np.array([[0, 0, 0], [4, 0, 0], [0, 4, 0], [0, 0, 2]], dtype=float)
        same = Mesh(x, np.array([[0, 1, 2], [0, 1, 3]], dtype="<i4"))
        self.assertEqual(scan(same), {})
        a, b = Mesh(x, same.F[:1]), Mesh(x, same.F[1:])
        self.assertEqual(scan(a, b)[0, 0][0], "segment")
        duplicated = Mesh(x[same.F].reshape(-1, 3), np.arange(6, dtype="<i4").reshape(2, 3))
        self.assertEqual(scan(duplicated)[0, 1][0], "segment")

    def test_blur_wrap_and_locks(self):
        need = np.zeros(2+32*6)
        need[1] = -1
        eligible = np.zeros_like(need, bool)
        eligible[1:-33] = True
        values = spread(need, eligible)
        self.assertEqual(values[1], -1)
        self.assertAlmostEqual(values[32], -1.5*3/25)
        self.assertEqual(values[4], 0.)
        self.assertFalse(values[~eligible].any())

    def test_angles(self):
        x = np.array([[1., 0., 0.]]*3)
        y = np.array([[1., 0., 0.], [0., 0., -1.], [-1., 0., 0.]])
        np.testing.assert_array_equal(degrees(x, y), [0., 90., 180.])

    def test_actual_triangle_distance(self):
        v = np.array([[0., 0., 0.], [.004, 0., 0.], [0., .004, 0.]])
        f = np.arange(3, dtype="<i4").reshape(1, 3)
        a, b = Mesh(v, f), Mesh(v+[0., 0., .010], f)
        record = against(a, b, locator(b), np.array([True]))
        self.assertEqual(record["min_sample_mm"], 10.)
        self.assertEqual(record["all_pairs"], 0)
        self.assertGreater(record["conservative_lower_mm"], 0.)
        self.assertLessEqual(record["conservative_lower_mm"], 10.)

    def test_untrusted_archives(self):
        with self.assertRaisesRegex(ci.Rejected, "receipt"):
            check_qa(b"untrusted", RECEIPT)
        with self.assertRaisesRegex(ci.Rejected, "emulation"):
            with patch.dict(os.environ, MUSCLE04_EMULATE_RIM="1"), producer(None):
                self.fail("emulated rim")


@unittest.skipUnless(os.environ.get("M04_QA"), "set M04_QA to the private five-record archive")
class ExactC(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        raw = Path(os.environ["M04_QA"]).read_bytes()
        cls.batch, cls.rows, cls.report, cls.files = check_qa(raw, RECEIPT)
        cls.shapes = cls.report["sections_and_shape"]

    def test_method_preflight_without_solving(self):
        with producer(self.batch) as tc:
            with patch.object(tc, "run_key", side_effect=AssertionError):
                preflight(tc, self.batch)
        self.assertEqual(sha(self.files["geometry.zip"]), GEOMETRY_SHA)

    def test_protected_bytes(self):
        for sid, (current, heads, _, _) in self.rows.items():
            source = self.batch.surfaces[sid]
            for k in ci.NAMES:
                for field in (*ci.STATIC, "C"):
                    self.assertTrue(ci.identical(getattr(source[k], field), getattr(current[k], field)))
                if k in (SOL, ci.ACH) or sid == "standing":
                    source[k].check_input(current[k])
            for k in HEADS:
                s, head = source[k], heads[k]
                validate(s, head)
                fixed = ~contact_mask(s)
                self.assertTrue(ci.identical(s.V[fixed].astype("<f8"), head.V64[fixed]))
                self.assertEqual(len(edge_map(s)[0]), 7616)
                self.assertEqual(int((s.junction & ~fixed).sum()), 224)

    def test_reject_one_ulp_inside_cap_and_id_swap(self):
        name = "key154"
        s = self.batch.surfaces[name][GM]
        out = self.rows[name][1][GM]
        for mask in [s.fixed_rim, s.cap & ~s.fixed_rim & (s.ids[:, 2] >= 0)]:
            v = out.V64.copy()
            i = np.flatnonzero(mask)[0]
            v[i, 1] = np.nextafter(v[i, 1], np.inf)
            self.assertTrue(ci.identical(v.astype("<f4"), out.surface.V))
            with self.assertRaisesRegex(ci.Rejected, "fixed-f64"):
                validate(s, replace(out, V64=v))
        ids = s.ids.copy()
        ids[[1, 2]] = ids[[2, 1]]
        with self.assertRaisesRegex(ci.Rejected, "changed-ids"):
            validate(s, replace(out, surface=replace(out.surface, ids=ids)))

    def test_replay_separates_area_and_global(self):
        name = "key154"
        source = self.batch.surfaces[name]
        _, heads, events, _ = self.rows[name]
        replay(source, heads, events)
        e, need, lu = events[0]
        s = source[e["mesh"]]
        transition = s.junction & contact_mask(s)
        self.assertTrue((lu[1, transition] != lu[0, transition]).any())
        self.assertTrue(ci.identical(lu[1, transition], lu[2, transition]))
        bad = lu.copy()
        bad[2, np.flatnonzero(transition)[0]] += .001
        with self.assertRaisesRegex(ci.Rejected, "trace-global"):
            replay(source, heads, [(e, need, bad), *events[1:]])
        bad = lu.copy()
        bad[1, np.flatnonzero(s.cap)[0]] += .001
        with self.assertRaisesRegex(ci.Rejected, "trace-area"):
            replay(source, heads, [(e, need, bad), *events[1:]])

    def test_hold_cannot_be_relabelled(self):
        validate_hold(self.rows)
        row = self.rows["hold154"]
        corrupted = {**self.rows, "hold154": (*row[:2], row[2][1:], row[3])}
        with self.assertRaisesRegex(ci.Rejected, "hold-history"):
            validate_hold(corrupted)


    def test_both_precisions_six_directions(self):
        keys = {a+"_in_"+b for a, b in permutations(ci.BELLIES, 2)}
        for sid, count in zip(ci.POSES, (0, 24, 24, 18, 18), strict=True):
            r = self.report["poses"][sid]
            info = r["rings"]["passes"]
            for name in ("vertex_no_exit", "facet_no_exit", "reverse_clamps", "vertex_floor", "facet_floor"):
                self.assertEqual(info[name], 0)
            for stage in ("F64", "F32"):
                s = r["states"][stage]
                for key in ("directed", "probes", "mixed"):
                    self.assertEqual(set(s[key]), keys)
                self.assertEqual(sum(x["tested"] for x in s["mixed"].values()), 1536)
                self.assertEqual(s["metrics"]["all_strict"], count)
                self.assertEqual(sum(t["groups"]["mixed"]["proper"] for t in s["inter"].values()),
                                 17 if count else 0)
                for k in HEADS:
                    self.assertEqual(s["self"][k]["pairs"], [])
                    self.assertEqual(s["self"][k]["vtk"]["segments"], 0)
                    for field in ("non_simple", "nonpositive_steps", "center_outside", "zero_slots"):
                        self.assertEqual(r["rings"]["stages"][stage][k][field], [])
            for item in self.report["comparison"][sid]["phases"]:
                self.assertTrue(all(not x["self_pairs"] for x in item["stages"].values()))

    def test_matches_training_control_and_new_site(self):
        for k, v4, v5 in [(GM, [0, 0, 0, 1, 1], [0, 8, 8, 9, 9]),
                          (GL, [0, 10, 10, 15, 15], [0, 6, 6, 6, 6])]:
            for label, expected in (("v4", v4), ("F64", v5)):
                self.assertEqual([self.shapes[s]["shape"][k]["stages"][label]["newly_sharp"]
                                  for s in ci.POSES], expected)
        shapes = self.shapes["key154"]["shape"]
        self.assertEqual(shapes[GL]["stages"]["v4"]["newly_in_window"], 9)
        self.assertEqual(shapes[GL]["stages"]["F64"]["newly_in_window"], 0)
        self.assertEqual([len(x["turned"]) for x in shapes[GM]["steps"]], [0, 8, 8])
        self.assertEqual(shapes[GM]["stages"]["F64"]["max_angle"]["labels"], [[70, 2], [71, 2]])
        self.assertAlmostEqual(shapes[GM]["stages"]["F64"]["max_angle"]["angle_deg"], 110.19485, 4)

    def test_fans_and_fixed_planes(self):
        for sid, rec in self.shapes.items():
            for k in HEADS:
                raw = self.batch.surfaces[sid][k]
                areas = ring_area(raw, frame(raw))
                self.assertEqual(len(areas), 79)
                np.testing.assert_allclose(areas, rec["shape"][k]["stages"]["C"]["ring_area_mm2"])
            for stage in ("C", "v4", "F64", "F32"):
                self.assertEqual({int(x) for x in rec["planes"][stage]}, set(LEVELS))
                for h, p in rec["planes"][stage].items():
                    self.assertFalse(p["overlap"]["invalid"])
                    u = p["union"]
                    self.assertAlmostEqual(u["gain_mm2"]-u["loss_mm2"], u["net_mm2"], 9)
                    self.assertAlmostEqual(u["sum_mm2"]-u["area_mm2"], p["overlap"]["excess_mm2"], 9)
        sample = self.shapes["key154"]["planes"]
        self.assertAlmostEqual(sample["C"]["40"]["overlap"]["excess_mm2"], 26.25717, 5)
        self.assertAlmostEqual(sample["F64"]["40"]["union"]["gain_mm2"], 43.62, 2)
        self.assertAlmostEqual(sample["F64"]["60"]["union"]["net_mm2"], 3.80, 2)

    def test_neighbour_limits(self):
        for sid, rec in self.report["neighbours"]["poses"].items():
            self.assertEqual(set(rec), {"tibialis_post", "tibia", "fibula"})
            for target in rec.values():
                self.assertEqual(target["geometry"]["unpaired_edges"], 0)
                self.assertEqual(target["geometry"]["unbalanced_edges"], 0)
                for head in target["heads"].values():
                    self.assertEqual(set(head), {"C", "F64", "F32"})
                    for result in head.values():
                        self.assertTrue(result["exterior_witness"])
                        self.assertEqual(result["all_pairs"], 0)
                        if sid == "standing":
                            self.assertIsNone(result["min_sample_mm"])
                        else:
                            self.assertGreater(result["conservative_lower_mm"], 0.)

    def test_rebuild_all_tables(self):
        for file, data in (("directions.csv", probes_csv(self.report["poses"])),
                           ("offsets.csv", offsets_csv(self.batch, self.rows)),
                           ("planes.csv", sections_csv(self.shapes)), ("rings.csv", rings_csv(self.shapes)),
                           ("matched_edges.csv", matched_csv(self.shapes))):
            self.assertEqual(self.files[file], data, file)


if __name__ == "__main__":
    unittest.main()
