"""Offline tests. No solver call. Set M04_QA and M04_QSHA to include the private fixture."""
from dataclasses import replace
from itertools import permutations
import os
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

from v3_io import (GL, GM, HEADS, SOL, check_qa, ci, read_geometry, replay,
                   sha, validate, validate_hold)
from geometry import MARGIN
from inclusive import classify, grid, mixed, scan, strict
from run_v3 import module, producer, sources
from trace_gl import scales


def closed(a, b, *flags):
    unit, (x, y) = grid(a, b)
    return classify(x, y, unit, *flags)


def proper(m, a, b):
    f = np.array([[0, 1, 2]])
    yes = np.array([True])
    return bool(m.crossings(a, f, yes, b, f, yes))


def fixture(f=1.):
    a = np.array([[-1., -1., 0.], [3., -1., 0.], [-1., 3., 0.]])
    b = np.array([[0., 0., 2.], [2.*f, -2.*f, -2.], [-2.*f, 2.*f, -2.]])
    return a/1024, b/1024


def peak_control(row, record):
    import vtk
    from vtk.util.numpy_support import numpy_to_vtk, numpy_to_vtkIdTypeArray
    from geometry import mm

    gl, gm = row[GL], row[GM]
    points = vtk.vtkPoints()
    points.SetData(numpy_to_vtk(mm(gl), deep=True))
    faces = np.column_stack((np.full(len(gl.F), 3, dtype=np.int64), gl.F))
    cells = vtk.vtkCellArray()
    cells.SetCells(len(faces), numpy_to_vtkIdTypeArray(faces.ravel(), deep=True))
    mesh = vtk.vtkPolyData()
    mesh.SetPoints(points)
    mesh.SetPolys(cells)
    distance = vtk.vtkImplicitPolyDataDistance()
    distance.SetInput(mesh)
    enclosed = vtk.vtkSelectEnclosedPoints()
    enclosed.SetTolerance(1e-9)
    enclosed.Initialize(mesh)
    checks = []
    try:
        for kind in ("edges", "faces"):
            probes = record["probes"]
            name = max(probes, key=lambda k: probes[k][kind]["max_mm"])
            if name != f"{GM}_in_{GL}":
                raise ValueError("peak changed")
            q = probes[name][kind]
            p = mm(gm)[q["peak_slots"]].mean(0)
            checks.append((enclosed.IsInsideSurface(p), distance.EvaluateFunction(p), q["max_mm"]))
    finally:
        enclosed.Complete()
    return checks


class Predicates(unittest.TestCase):
    def test_edge_aligned_without_margin_change(self):
        f = np.array([[0, 1, 2]])
        pairs = np.array([[0, 0]])
        for scale in (.8, 1., 1.2):
            a, b = fixture(scale)
            for x, y in ((a, b), (b, a)):
                self.assertEqual(closed(x, y)[0], "segment")
                self.assertAlmostEqual(closed(x, y)[1], 2**1.5*min(1, scale)*1000/1024)
                got = strict(SimpleNamespace(F=f, V=x), SimpleNamespace(F=f, V=y), pairs)
                self.assertEqual(bool(got), scale != 1.)
                self.assertIsNone(closed(x, y+[0., 0., 6./1024]))
        self.assertEqual(MARGIN, 1e-6)

    def test_permutations_and_translation(self):
        a, b = fixture()
        for i in permutations(range(3)):
            for j in permutations(range(3)):
                self.assertEqual(closed(a[list(i)]+1, b[list(j)]+1), closed(a, b))

    def test_coplanar_and_touch(self):
        a = np.array([[0., 0., 0.], [2., 0., 0.], [0., 2., 0.]])
        b = a*[1., -1., 1.]
        locks = (True, True, False)
        self.assertEqual(closed(a, b, locks, locks), ("coplanar_edge", 2000., True))
        self.assertEqual(closed(a, b, locks, (True, False, True))[2], False)
        self.assertEqual(closed(a, -a)[0], "coplanar_point")
        self.assertEqual(closed(a, a[::-1])[0:2], ("coplanar_area", 2e6))
        self.assertEqual(closed(a, a+[1., 0., 0.])[0:2], ("coplanar_area", 5e5))
        self.assertIsNone(closed(a, a+[2., 2., 0.]))
        self.assertEqual(closed(a, np.zeros_like(a))[0], "degenerate")
        b = np.array([[0., 0., 0.], [2., 0., 0.], [0., 1., 2.]])
        self.assertEqual(closed(a, b, locks, locks), ("segment", 2000., True))
        self.assertEqual(closed(a, -b)[0], "point")
        self.assertIsNone(closed(a, a+[0., 0., 2.**-50]))

    def test_shared_slot_not_coincidence(self):
        a, b = fixture()
        s = SimpleNamespace(V=np.concatenate([a, b]), F=np.arange(6).reshape(2, 3),
                            cap=np.zeros(6, bool))
        self.assertEqual(set(scan(s)), {(0, 1)})
        s.F[1, 0] = 0
        self.assertFalse(scan(s))

    def test_area_and_relative_displacement(self):
        a = np.array([[[0., 0., 0.], [3., 0., 0.], [1., 1., 0.]]])
        for q in (0., .5, 1., 1.25):
            b = a+[4., -8., 16.]
            b[0, 2, 1] -= q
            h, rel, ratio, *_ = scales(a, b)
            np.testing.assert_allclose([h[0], rel[0], ratio[0]], [1., q, 1.-q])

    def test_invalid_inputs_and_emulation(self):
        with self.assertRaisesRegex(ci.Rejected, "non-finite"):
            grid(np.array([[np.nan, 0., 0.]]))
        with self.assertRaisesRegex(ci.Rejected, "receipt"):
            read_geometry(b"no zip", "0"*64)
        with patch.dict(os.environ, MUSCLE04_EMULATE_RIM="1"):
            with self.assertRaisesRegex(ci.Rejected, "emulation"):
                with producer(None):
                    self.fail("producer accepted emulation")


@unittest.skipUnless(os.environ.get("M04_QA"), "private package not configured")
class Receipt(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        raw = Path(os.environ["M04_QA"]).read_bytes()
        cls.batch, cls.rows, report, cls.files = check_qa(raw, os.environ["M04_QSHA"])
        cls.records = report["poses"]

    def test_published_qa_controls(self):
        strict_test = module(sources(), "crossings")
        self.assertEqual(strict_test.EPS, MARGIN)
        for sid in ci.POSES:
            s = self.batch.surfaces[sid][GL]
            # Twelve spread-out shapes per pose. Synthetic fixtures only.
            for i in np.linspace(1, len(s.F)-33, 12).astype(int):
                a = s.V[s.F[i]].astype(float)
                p, q = a[0]+.4*(a[1:]-a[0])
                d = (q-p)/2
                normal = np.cross(a[1]-a[0], a[2]-a[0])
                h = max(np.linalg.norm(p-q), .001)
                n = h*normal/np.linalg.norm(normal)
                a -= (p+q)/2
                for scale in (.8, 1., 1.2, None):
                    b = np.array([n, -2*(scale or 1.)*d-n, 2*(scale or 1.)*d-n])
                    if scale is None:
                        b += 3*n
                    self.assertEqual(proper(strict_test, a, b), scale in (.8, 1.2))
                    hit = closed(a, b)
                    if scale is None:
                        self.assertIsNone(hit)
                    else:
                        self.assertEqual(hit[0], "segment")
                        self.assertAlmostEqual(hit[1], min(scale, 1.)*np.linalg.norm(p-q)*1000)

    def test_fixed_partition_before_narrowing_and_ids(self):
        src = self.batch.surfaces["key154"][GL]
        out = self.rows["key154"][1][GL]
        for mask in (src.cap & ~src.fixed_rim, src.fixed_rim):
            i = np.flatnonzero(mask)[0]
            v = out.V64.copy()
            v[i, 0] = np.nextafter(v[i, 0], np.inf)
            self.assertTrue(ci.identical(v.astype("<f4"), out.surface.V))
            with self.assertRaisesRegex(ci.Rejected, "fixed-f64"):
                validate(src, replace(out, V64=v), "transition")
        ids = out.surface.ids.copy()
        ids[[2, 3]] = ids[[3, 2]]
        with self.assertRaisesRegex(ci.Rejected, "changed-ids"):
            validate(src, replace(out, surface=replace(out.surface, ids=ids)), "transition")

    def test_trace_guards(self):
        src = self.batch.surfaces["key154"]
        cur, heads, events, stats = self.rows["key154"]
        for k in HEADS:
            s = src[k]
            forbidden = np.flatnonzero(s.junction & ~s.cap)[:1]
            radial = dict(mesh=k, master=None, phase="radial", iteration=1)
            with self.assertRaisesRegex(ci.Rejected, "trace-fixed"):
                next(replay(src, [(radial, forbidden, s.V[forbidden])], heads))
            first = next(x for x in events if x[0]["mesh"] == k)
            touched = first[1][:1]
            with self.assertRaisesRegex(ci.Rejected, "trace-fixed"):
                list(replay(src, [first, (radial, touched, s.V[touched])], heads))
        with self.assertRaisesRegex(ci.Rejected, "trace-end"):
            list(replay(src, events[:-1], heads))

    def test_changed_hold_fails(self):
        rows = dict(self.rows)
        cur, heads, events, stats = rows["hold154"]
        changed = cur[ci.ACH].V.copy()
        changed[0, 0] = np.nextafter(changed[0, 0], np.float32(np.inf))
        rows["hold154"] = ({**cur, ci.ACH: replace(cur[ci.ACH], V=changed)}, heads, events, stats)
        with self.assertRaisesRegex(ci.Rejected, "hold"):
            validate_hold(rows)

    def test_prior_and_geometry_receipts(self):
        from v3_io import GEOMETRY_SHA, PRIOR_REPORT
        self.assertEqual(sha(self.files["prior-report.json"]), PRIOR_REPORT)
        self.assertEqual(sha(self.files["geometry.zip"]), GEOMETRY_SHA)
        with self.assertRaisesRegex(ci.Rejected, "receipt"):
            check_qa(self.files["geometry.zip"], PRIOR_REPORT)

    def test_masks_and_coverage(self):
        for sid, (row, heads, events, stats) in self.rows.items():
            for k in ci.BELLIES:
                s = row[k]
                rings = s.ids[s.F, 1]
                selector = (rings.min(1) >= 1) & (rings.max(1) <= s.count-2)
                self.assertEqual(int(mixed(s).sum()), 64)
                self.assertFalse(selector[mixed(s)].any())
            q = self.records[sid]
            self.assertEqual(q["invariants"]["shared_cap_uv"], [5, 5, 7])
            self.assertEqual(q["invariants"]["declared_rim_pairs"], 35)
            self.assertEqual(q["invariants"]["ids"], 8392)
            self.assertEqual(q["invariants"]["full_cap_slots"], 99)
            for field in ("directed", "probes", "mixed"):
                self.assertEqual(set(q[field]), {a+"_in_"+b for a, b in permutations(ci.BELLIES, 2)})
            self.assertEqual(sum(m["vertices"] for m in q["directed"].values()), 14796)
            self.assertEqual(sum(p["tested"] for m in q["probes"].values() for p in m.values()), 73920)
            self.assertEqual(sum(m["tested"] for m in q["mixed"].values()), 1536)

    def test_peak_edge_and_centroid_vtk(self):
        for sid in ci.POSES[1:]:
            for inside, signed, value in peak_control(self.rows[sid][0], self.records[sid]):
                self.assertEqual(inside, 1)
                self.assertAlmostEqual(-signed, value, places=9)

    def test_observed_counts_are_regressions_only(self):
        observed = []
        for sid in ci.POSES:
            q = self.records[sid]
            gl = q["self"][GL]
            self.assertEqual(gl["positive"], q["gl_vtk"]["common"])
            self.assertEqual(q["gl_vtk"]["vtk_only"], [])
            self.assertFalse(q["original_strict"]["segment_only"])
            self.assertFalse(q["original_strict"]["strict_only"])
            self.assertEqual(q["history"]["initial_positive"], 0)
            self.assertEqual(q["history"]["f32_new"]+q["history"]["f32_gone"], 0)
            self.assertEqual(q["self"][GM]["positive"]+q["self"][SOL]["positive"], 0)
            self.assertFalse(any(q["sections"]["v3_60"]["pairs_mm2"].values()))
            if sid != "standing":
                self.assertIsNone(q["sections"]["v3_40"]["excess_mm2"])
                self.assertEqual(q["sections"]["v3_40"]["invalid"], [GL])
                self.assertEqual(q["history"]["first_also_in_final"]["event"]["step"]["phase"],
                                 "facet")
            observed.append((gl["positive"], gl["both_outside"], q["compare"]["v3"]["transition"],
                             sum(m["mixed_strict"] for m in q["inter"].values())))
        self.assertEqual(observed, [(0, 0, 0, 0), (64, 13, 358, 64), (64, 13, 359, 65),
                                    (85, 24, 379, 64), (85, 24, 379, 64)])


if __name__ == "__main__":
    unittest.main()
