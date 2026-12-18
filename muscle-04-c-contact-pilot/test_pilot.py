"""Public controls and optional regression checks on the frozen private handoff."""
from dataclasses import replace
from itertools import product
import os
from pathlib import Path
import tempfile
import unittest

import numpy as np

from adapter import (BLOBS, GL, GM, HEADS, SOL, STAGES, check_masks, ci, contact_mask,
                     method, method_source, read_method, sha)
from folds import common_chord
from geometry import (PAIRS, box_pairs, crossings, distance_to_surface, hits,
                      transition_only)
from pilot_data import (Result, decode, pack, private_path, surfaces, unpack, validate,
                        validate_batch)
from qa_pack import inspect, radial_check
from sections import section, section_folds
from samples import probes


ARCHIVE = os.environ.get("M04_PILOT")
DIGEST = os.environ.get("M04_PILOT_SHA256")


class GeometryTests(unittest.TestCase):
    def setUp(self):
        self.a = np.array([[[0., 0., 0.], [4., 0., 0.], [0., 4., 0.]]])
        self.b = np.array([[[1., 1., -1.], [1., 1., 1.], [5., 5., 1.]]])

    def test_strict_crossing_both_ways(self):
        for a, b in ((self.a, self.b), (self.b, self.a)):
            np.testing.assert_array_equal(crossings(a, b), [[0, 0]])
            self.assertAlmostEqual(common_chord(a[0], b[0]), np.sqrt(2))

    def test_separation_and_touch(self):
        for b in (self.b + 10, self.a.copy(), self.b + [0, 0, 1],
                  self.a + [4, 0, 0], self.a[:, ::-1]):
            self.assertEqual(len(crossings(self.a, b)), 0)

    def test_margin_rejects_near_endpoint(self):
        b = self.b + [0, 0, 1 - 1e-8]
        self.assertFalse(hits(b, self.a)[0])
        self.assertTrue(hits(self.b, self.a)[0])

    def test_shared_slots_do_not_count_as_self_crossings(self):
        tri = np.concatenate((self.a, self.b))
        f = np.arange(6).reshape(2, 3)
        np.testing.assert_array_equal(crossings(tri, tri, self_faces=f), [[0, 1]])
        f[1, 0] = 0
        self.assertEqual(len(crossings(tri, tri, self_faces=f)), 0)

    def test_broad_phase_matches_exhaustive_boxes_and_predicate(self):
        gen = np.random.default_rng(42)
        a = gen.standard_normal((24, 3, 3))
        b = gen.standard_normal((17, 3, 3))
        all_pairs = np.array(list(product(range(len(a)), range(len(b)))))
        i, j = all_pairs.T
        left, right = a[i], b[j]
        overlap = ((left.min(1) <= right.max(1)) & (left.max(1) >= right.min(1))).all(1)
        np.testing.assert_array_equal(box_pairs(a, b), all_pairs[overlap])
        np.testing.assert_array_equal(crossings(a, b), all_pairs[hits(left, right) | hits(right, left)])
        np.testing.assert_array_equal(crossings(a, b), crossings(a*1000 + 500, b*1000 + 500))

    def test_exact_distance_interior_edge_vertex_degenerate(self):
        points = np.array([[.2, .2, 3.], [3., 3., 0.], [-3., -4., 0.]])
        tri = np.concatenate((self.a + 9, self.a, self.a * 0))
        np.testing.assert_allclose(distance_to_surface(points, tri), [3., np.sqrt(2.), 5.])
        np.testing.assert_allclose(distance_to_surface(points, tri[:, ::-1]), [3., np.sqrt(2.), 5.])

    def test_slice_marks_only_confirmed_self_pairs(self):
        tri = np.array([[[0., -1., 0.], [0., 1., -2.], [0., 1., 2.]],
                        [[0., -1., 0.], [-2., 1., 0.], [2., 1., 0.]]])
        ids, segments = section(tri.reshape(-1, 3), np.arange(6).reshape(2, 3), 0.)
        np.testing.assert_allclose(section_folds(ids, segments, [(0, 1)]), [[0., 0.]])
        self.assertEqual(len(section_folds(ids, segments, [])), 0)


class SurfaceTests(unittest.TestCase):
    def setUp(self):
        ring = np.array([0, 1, 2, 3, 3, 4], dtype="<i4")
        ids = np.column_stack((np.arange(6), ring, [-1, 0, 0, 0, 1, -1])).astype("<i4")
        f = np.array([[0, 1, 2], [1, 2, 3], [3, 4, 5]], dtype="<i4")
        v = np.ones((6, 3), dtype="<f4")
        self.s = ci.Surface("key154", GM, ids, f, ids[:, 0] == 3, ring >= 3, ring > 1,
                            v, np.zeros((5, 3), dtype="<f8"))
        self.r = Result(self.s, v.astype("<f8"), np.zeros(6, bool))

    def test_edge_uniqueness_and_face_order(self):
        v = np.eye(6, 3, dtype="<f4")
        s = replace(self.s, V=v)
        result = probes(s)
        edge_points, edges = result["edges"]
        self.assertEqual(len(edges), 8)
        self.assertTrue((edges[:, 0] < edges[:, 1]).all())
        np.testing.assert_array_equal(result["faces"][1], s.F)
        np.testing.assert_allclose(edge_points, 500. * (v[edges[:, 0]] + v[edges[:, 1]]))
        np.testing.assert_allclose(result["faces"][0], 1000. * v[s.F].astype(float).mean(1))

    def test_single_allowed_transition_slot_only_during_push(self):
        np.testing.assert_array_equal(np.flatnonzero(contact_mask(self.s)), [1, 2])
        self.r.V64[2, 0] = 1.25
        row = replace(self.r, surface=replace(self.s, V=self.r.V64.astype("<f4")))
        with self.assertRaisesRegex(ci.Rejected, "fixed-f64"):
            validate(self.s, row, "transition")
        row.contact[2] = True
        validate(self.s, row, "transition")
        with self.assertRaisesRegex(ci.Rejected, "protected-contact"):
            validate(self.s, row, "exact")

    def test_rim_internal_cap_poles_fixed_even_below_float32(self):
        for slot in (0, 3, 4, 5):
            v = self.r.V64.copy()
            v[slot, 0] = np.nextafter(1., np.inf)
            np.testing.assert_array_equal(v.astype("<f4"), self.s.V)
            for stage in STAGES:
                with self.assertRaisesRegex(ci.Rejected, "fixed-f64"):
                    validate(self.s, replace(self.r, V64=v), stage)

    def test_id_or_index_reorder(self):
        for field in ("ids", "F", "C", "cap", "junction", "fixed_rim"):
            data = getattr(self.s, field).copy()
            data.flat[0] += 1
            if data.dtype == bool:
                data[0] = True
            mutated = replace(self.s, **{field: data})
            with self.assertRaisesRegex(ci.Rejected, "changed-" + field):
                validate(self.s, replace(self.r, surface=mutated), "transition")

    def test_nonfinite_and_width(self):
        for val in (np.nan, np.inf, -np.inf):
            self.r.V64[1, 0] = val
            with self.assertRaisesRegex(ci.Rejected, "V64"):
                validate(self.s, self.r, "exact")
        with self.assertRaisesRegex(ci.Rejected, "V64"):
            validate(self.s, replace(self.r, V64=self.s.V), "exact")

    def test_display_not_derived_from_solve(self):
        data = self.s.V.copy()
        data[1] += 1
        with self.assertRaisesRegex(ci.Rejected, "display-cast"):
            validate(self.s, replace(self.r, surface=replace(self.s, V=data)), "exact")

    def test_reject_legacy_and_modified_method_before_parsing(self):
        with self.assertRaisesRegex(ci.Rejected, "pilot-sha256"):
            decode(b"legacy OUT", "0" * 64)
        with self.assertRaisesRegex(ci.Rejected, "example-sha256"):
            ci.load_bytes(b'{"schema":"muscle-04/triceps-contact-display-v2"}')
        with self.assertRaisesRegex(ci.Rejected, "untrusted-method"):
            method_source(b"malformed", "exact")

    def test_private_output_only(self):
        with self.assertRaisesRegex(ci.Rejected, "private-outside-git"):
            private_path(Path(__file__).parent / "private.zip")
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "taken.zip"
            p.touch()
            with self.assertRaisesRegex(ci.Rejected, "output-exists"):
                private_path(p)


@unittest.skipUnless(os.environ.get("M04_METHOD_TEST"), "optional pinned Git method")
class MethodTests(unittest.TestCase):
    def test_only_mask_variant(self):
        content = read_method()
        self.assertEqual({k: sha(v) for k, v in content.items()}, BLOBS)
        raw = content["triceps_contact.py"]
        self.assertIs(method_source(raw, "exact"), raw)
        self.assertEqual(sha(method_source(raw, "transition")),
                         "521a3312b694cd18b61313ea69efda047081d6b73152a618c8fddee9787acf33")
        with self.assertRaises(ci.Rejected):
            method_source(raw, "third-stage")

    def test_winding_solid_and_empty(self):
        f = np.array([[0, 1, 2], [0, 3, 1], [1, 3, 2], [2, 3, 0]])
        v = np.vstack((np.zeros((1, 3)), np.eye(3)))
        with method("exact") as tc:
            p = np.array([[.2, .2, .2], [1., 1., 1.]])
            np.testing.assert_allclose(tc.winding(p, v, f), [1., 0.], atol=1e-14)


@unittest.skipUnless(ARCHIVE and DIGEST, "optional private frozen package")
class PilotTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = Path(ARCHIVE).read_bytes()
        cls.batch, cls.results, cls.stats = decode(cls.raw, DIGEST)
        cls.report = inspect(cls.raw, DIGEST)

    def test_exact_input_and_clock(self):
        _, files = unpack(self.raw, DIGEST)
        self.assertEqual(sha(files["base.zip"]), ci.SAMPLE_SHA256)
        self.assertEqual(len(files["base.zip"]), 923290)
        poses = self.batch.manifest["poses"]
        self.assertEqual([p["key"] for p in poses], [0, 120, None, 154, 154])
        self.assertEqual(poses[2]["source"], "interpolated-pose")
        self.assertEqual([p["time"] for p in poses[-2:]], [2, 2.25])
        self.assertEqual(self.stats["exact"]["key154"], self.stats["exact"]["hold154"])
        self.assertEqual(self.stats["transition"]["key154"], self.stats["transition"]["hold154"])

    def test_all_unmasked_directions_and_faces(self):
        report = self.report["audit"]["poses"]
        expected = set(f"{i}_in_{j}" for a, b in PAIRS for i, j in [(a, b), (b, a)])
        for sid in ci.POSES:
            for stage in ("input", *STAGES):
                row = report[sid][stage]
                self.assertEqual(set(row["directed"]), expected)
                self.assertEqual(sum(m["vertices"] for m in row["directed"].values()), 14796)
                self.assertEqual(len(row["face_pairs"]), 3)
                for name in ci.NAMES:
                    self.assertEqual(row["mesh"][name]["degenerate_faces"], 0)
                    if name != GL:
                        self.assertEqual(row["mesh"][name]["self_crossings"], 0)
        self.assertEqual(report["key154"], report["hold154"])

    def test_six_directions_of_facet_probes(self):
        probes = self.report["probes"]
        self.assertEqual(probes["key154"], probes["hold154"])
        for sid in ci.POSES:
            for stage in ("input", *STAGES):
                row = probes[sid][stage]
                expected = self.report["audit"]["poses"][sid][stage]["directed"]
                self.assertEqual(set(row), set(expected))
                self.assertEqual(sum(m["tested"] for r in row.values() for m in r.values()), 73920)
                for key, pair in row.items():
                    n = expected[key]["vertices"] - 2
                    self.assertEqual(pair["edges"]["tested"], 3*n)
                    self.assertEqual(pair["faces"]["tested"], 2*n)
        # Reproduce the missed edge interior, independent of the tiny vertex residual.
        k = "gastroc_lat_in_gastroc_med"
        self.assertGreater(probes["key120"]["transition"][k]["edges"]["max_mm"],
                           self.report["audit"]["poses"]["key120"]["transition"]["directed"][k]["max_mm"])

    def test_real_id_partition_and_master(self):
        for stage in STAGES:
            for p in self.batch.manifest["poses"]:
                sid = p["id"]
                src = self.batch.surfaces[sid]
                final = surfaces(self.batch, self.results, stage, sid)
                for name in ci.NAMES:
                    a, b = src[name], final[name]
                    self.assertFalse(b.V.flags.writeable)
                    self.assertEqual(a.ids.tobytes(), b.ids.tobytes())
                    self.assertEqual(a.F.tobytes(), b.F.tobytes())
                    self.assertEqual(a.C.tobytes(), b.C.tobytes())
                    self.assertEqual(a.V[a.cap].tobytes(), b.V[b.cap].tobytes())
                    if name in (SOL, ci.ACH) or sid == "standing":
                        self.assertEqual(a.V.tobytes(), b.V.tobytes())
                mapping = self.batch.manifest["topology"]
                pairs = [(name, i, j) for name in ci.BELLIES
                         for i, j in mapping[name]["rim_to_achilles"]]
                self.assertEqual((len(pairs), len({j for _, _, j in pairs})), (35, 32))
                for name, i, j in pairs:
                    self.assertEqual(final[name].V[i].tobytes(), src[ci.ACH].V[j].tobytes())

    @unittest.skipUnless(os.environ.get("M04_METHOD_TEST"), "optional pinned Git method")
    def test_actual_masks(self):
        for stage in STAGES:
            with method(stage) as tc:
                for p in self.batch.manifest["poses"]:
                    check_masks(tc, self.batch.surfaces[p["id"]], p, stage)

    def test_transition_and_self_regression(self):
        # Observation on this frozen artifact. No target count for future methods.
        expected = {"input": [0, 0, 0, 0, 0], "exact": [0, 11, 11, 33, 33],
                    "transition": [0, 47, 51, 83, 83]}
        for k, sid in enumerate(ci.POSES):
            for stage in ("input", *STAGES):
                row = self.report["audit"]["poses"][sid][stage]
                count = expected[stage][k]
                self.assertEqual(row["mesh"][GL]["self_crossings"], count)
                s = surfaces(self.batch, self.results, stage, sid)
                measured = transition_only(s)
                target = ([0, 0, 0], [70, 65, 50], [70, 65, 50], [70, 66, 51], [70, 66, 51])
                if stage != "transition":
                    self.assertEqual(measured, target[k])
                recorded = [row["face_pairs"][a + "_" + b]["both_transition"] for a, b in PAIRS]
                self.assertEqual(measured, recorded)
                if count:
                    witness = self.report["gl_folds"][sid][stage + "/" + GL]
                    self.assertEqual(witness["retained_after_cast"], count)
                    self.assertEqual(sum(witness["by_transition_faces"]), count)
                    self.assertGreater(witness["max_chord_mm"], 1.)
                    for i, j in witness["pairs"]:
                        self.assertFalse(set(s[GL].F[i]) & set(s[GL].F[j]))

    def test_radial_phase_separate(self):
        self.assertEqual(radial_check(self.batch, self.results, self.stats),
                         self.report["radial_residual_m"])
        for stage in STAGES:
            for sid, row in self.results[stage].items():
                for name, r in row.items():
                    s = self.batch.surfaces[sid][name]
                    fixed = s.junction & ~r.contact
                    self.assertEqual(s.V[fixed].tobytes(), r.surface.V[fixed].tobytes())
                    if stage == "exact":
                        self.assertFalse(r.contact[s.junction].any())
                    elif sid != "standing":
                        self.assertTrue(r.contact[s.junction].any())

    def test_reject_actual_internal_slot_even_if_outer_rim_equal(self):
        for name in HEADS:
            out = self.results["transition"]["key154"][name]
            original = self.batch.surfaces["key154"][name]
            slot = self.batch.manifest["topology"][name]["join_slot"]
            self.assertTrue(original.cap[slot] and not original.fixed_rim[slot])
            v = out.V64.copy()
            v[slot, 0] += .001
            bad = replace(out, V64=v, surface=replace(out.surface, V=v.astype("<f4")))
            self.assertEqual(bad.surface.V[original.fixed_rim].tobytes(),
                             original.V[original.fixed_rim].tobytes())
            with self.assertRaisesRegex(ci.Rejected, "fixed-f64"):
                validate(original, bad, "transition")

    def test_reject_changed_hold_even_with_same_float32(self):
        rows = {k: {p: dict(r) for p, r in v.items()} for k, v in self.results.items()}
        out = rows["exact"]["hold154"][GM]
        v = out.V64.copy()
        v[32, 0] = np.nextafter(v[32, 0], np.inf)
        rows["exact"]["hold154"][GM] = replace(out, V64=v)
        with self.assertRaisesRegex(ci.Rejected, "hold-solve"):
            validate_batch(self.batch, rows)

    def test_reject_clock_or_buffer_swap_after_rehash(self):
        doc, files = unpack(self.raw, DIGEST)
        doc.pop("files_sha256")
        doc["contract"]["clock"][2]["key"] = 120
        raw = pack(files, doc)
        with self.assertRaisesRegex(ci.Rejected, "contract"):
            decode(raw, sha(raw))
        doc["contract"]["clock"][2]["key"] = None
        for field in ("V", "V64", "contact"):
            a, b = (f"exact/{sid}/{GM}/{field}.npy" for sid in ("key120", "mid120_121"))
            files[a], files[b] = files[b], files[a]
        raw = pack(files, doc)
        with self.assertRaisesRegex(ci.Rejected, "result-binding|fixed-f64"):
            decode(raw, sha(raw))

    def test_reject_pilot_wrong_receipt(self):
        raw = bytearray(self.raw)
        raw[-1] ^= 1
        with self.assertRaisesRegex(ci.Rejected, "pilot-sha256"):
            decode(raw, DIGEST)


if __name__ == "__main__":
    unittest.main()
