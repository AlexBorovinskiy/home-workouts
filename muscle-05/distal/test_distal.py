"""Run with python3 -B -m unittest -v from this directory. No private data."""
from __future__ import annotations

import ast
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

from contacts import (Bone, EPS, FIRST, PRE_END, SIDES, TIP, TriangleIndex,
                      clears, possible_contacts)
from controls import cylinder_body, fixture, hull, sphere
from inputs import (FACE_IDS, HERE, IDS, R1, REGISTRY, check_recipe, emit,
                    plan)
from offline import (audit, check_displacement, compare_peers, main)
from seek2 import PATELLA, xform, encode
from fit import body, raw_body
from screen import sections


OLD = "80ead5f8038a49b9462e745e01ceae4e787dab4e"


def public(ref, path):
    return subprocess.check_output(["git", "show", ref+":muscle-05/"+path], cwd=HERE)


def box(center=(0., 0., 0.)):
    return hull(np.array([[a, b, c] for a in (-.01, .01)
                          for b in (-.01, .01) for c in (-.01, .01)])+center)


class Provenance(unittest.TestCase):
    def test_source_delta(self):
        # Local history only. No private candidate or old build is reconstructed.
        for name in ("path.js", "section.js", "seek2.py", "mount.js"):
            self.assertEqual(public(OLD, name), public(R1, name))
            self.assertEqual(public(R1, name), (HERE.parent/name).read_bytes())
        before = ast.parse(public(OLD, "fit.py"))
        after = ast.parse(public(R1, "fit.py"))
        remaining = []
        for node in after.body:
            if isinstance(node, ast.FunctionDef):
                if node.name in ("outline", "separate_lateral", "body"):
                    continue
                if node.name == "raw_body":
                    node.name = "body"
            remaining.append(node)
        after.body = remaining
        self.assertEqual(ast.dump(before), ast.dump(after))
        self.assertEqual(FACE_IDS, {"VM": 12209, "VI": 13647, "VL": 13055})
        pts = cylinder_body()
        for name in IDS:
            a, b = raw_body(pts, .44, name), body(pts, .44, name)
            self.assertEqual(a[0], b[0])
            self.assertEqual(a[-1], b[-1])
            self.assertEqual(a == b, name != "VL")

    def test_provenance_and_recipe_fail_closed(self):
        rec = dict(members=[dict(id=k, cap=[0, 0, 0]) for k in IDS])
        status = dict(shape_source="UNKNOWN", path_donor="UNKNOWN",
                      proximal_attachment_donor="UNKNOWN", distal_attachment_donor="UNKNOWN",
                      force_calculation="not_available", activation_display="forbidden_from_length")
        rows = [dict(coverage="provisional_volume" if k else "deferred", display=k, status=status)
                for k in list(IDS)+[None]*11]
        data = dict(side="right", fit=rec,
                    legend=dict(side="right", registrySha256=REGISTRY, coverage=rows))
        def blob():
            return b"window.M05_PRIVATE = "+encode(data)+b";\n"
        self.assertEqual(rec, check_recipe(blob(), rec))
        with self.assertRaisesRegex(ValueError, "disagree"):
            check_recipe(blob(), {"members": []})
        for k, v in (("side", "left"), ("side", "")):
            data[k] = v
            with self.assertRaisesRegex(ValueError, "side"):
                check_recipe(blob(), rec)
        data["side"] = "right"
        status["distal_attachment_donor"] = "verified"
        with self.assertRaisesRegex(ValueError, "provenance"):
            check_recipe(blob(), rec)

    def test_no_alternative_build_or_private_error(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/"private-absent"
            out = io.StringIO()
            with patch.object(sys, "argv", ["offline.py", str(path), str(path)]), redirect_stdout(out):
                self.assertEqual(main(), 2)
            self.assertEqual(json.loads(out.getvalue()),
                             dict(disposition="BLOCKED", visible=False, reason="exact R1 size required"))
            self.assertEqual(list(Path(folder).iterdir()), [])


class Surface(unittest.TestCase):
    def test_reject_open_inverted_or_disconnected(self):
        a = box()
        for broken in (a[:-1], a[:, [0, 2, 1]], np.vstack([a, box([0, .03, 0])]),
                       np.concatenate([a, a[:1]]), np.zeros_like(a)):
            with self.assertRaisesRegex(ValueError, "unresolved"):
                Bone(broken, strict=True)

    def test_face_crossing_with_every_vertex_outside(self):
        bone = Bone(box(), strict=True)
        triangle = np.array([[[-.032, -.024, 0.], [.032, -.024, 0.], [0., .032, 0.]]])
        self.assertTrue(np.all(bone.signed(triangle[0], parity=True) == 0))
        self.assertGreater(len(bone.index.hits(triangle)), 0)
        self.assertEqual(len(bone.index.hits(triangle+[0, 0, .08])), 0)
        # A tiny solid enclosed by the bone has no triangle crossings.
        inside = box()*.25
        self.assertEqual(len(bone.index.hits(inside)), 0)
        np.testing.assert_allclose(bone.signed(inside.reshape(-1, 3), parity=True), .0075)

    def test_coplanar_near_and_noncoplanar_contacts(self):
        a = np.array([[0., 0, 0], [1., 0, 0], [0, 1., 0]])
        b = np.array([a, a+[.6, .6, 0], a+[0, 0, EPS/2], a+[0, 0, EPS*4],
                      [[.1, .1, 1], [.1, .1, -1], [.2, .1, -1]],
                      [[1., 0, 0], [1.5, 0, 1], [3., .5, 1]]])
        answers = [True, False, True, False, True, True]
        np.testing.assert_array_equal(possible_contacts(np.broadcast_to(a, b.shape), b), answers)
        np.testing.assert_array_equal(possible_contacts(b, np.broadcast_to(a, b.shape)), answers)

    def test_broad_phase_matches_all_pairs(self):
        rng = np.random.default_rng(4173)
        obstacle = sphere(52)
        probe = rng.uniform(-.025, .025, size=(51, 3, 3))
        idx = obstacle.index
        ii, jj = np.indices((len(probe), len(idx.tri))).reshape(2, -1)
        selected = possible_contacts(probe[ii], idx.tri[jj])
        expected = set(map(tuple, np.column_stack([ii[selected], jj[selected]])))
        self.assertEqual(set(map(tuple, idx.hits(probe))), expected)
        self.assertGreater(len(expected), 50)

    def test_detect_disjoint_self_intersection_while_excluding_seam(self):
        v = np.array([[0., 0., 0.], [1., 0., 0.], [0., 1., 0.], [0., 0., 1.],
                      [.08, .08, 1.], [.08, .08, -1.], [.1, .09, -1.]])
        ids = np.array([[0, 1, 2], [0, 1, 3], [4, 5, 6]])
        hits = TriangleIndex(v[ids]).hits(v[ids[:1]], (ids[:1], ids))
        np.testing.assert_array_equal(hits, [[0, 2]])

    def test_no_vertex_filter_waiver(self):
        result = dict(contacts=[0, 0, 0, 0], peak=0, contained=False, unresolved=False, targetPairs=24,
                      minRimArrival=.0002)
        self.assertTrue(clears(result))
        for change in [dict(peak=.00001), dict(unresolved=True), dict(contained=True),
                       dict(minRimArrival=0), dict(targetPairs=23),
                       *[dict(contacts=row) for row in np.eye(4, dtype=int)]]:
            self.assertFalse(clears(dict(result, **change)))


class EmittedLofts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.recipe, cls.frames, cls.plan, cls.three, cls.ball, cls.ids = fixture()
        cls.samples = [cls.plan[i] for i in (0, 1, 412, 569, 570, 571, 572, 573, 730, 1141, 1142)]
        cls.emitted = list(emit(cls.recipe, cls.frames, cls.samples, cls.three, cls.ball, cls.ids))

    def test_hold_aware_clock_and_real_three_interpolation(self):
        self.assertEqual(len(self.plan), 1143)
        self.assertEqual([s["t"] for s in self.plan if s["phase"] == "hold"], [2, 2.25, 2.5])
        self.assertEqual(self.plan[573]["t"], (2.5+self.frames[286]["t"])/2)
        self.assertEqual(sum(s["kind"] == "midpoint" for s in self.plan), 570)
        self.assertEqual(sum(s["kind"] == "key" for s in self.plan), 571)
        for row, p, *_ in self.emitted:
            v = min(row["i"]+row["alpha"], 570-row["i"]-row["alpha"])/285
            self.assertAlmostEqual(p[19, 0, 0], np.cos(v*.55), places=12)
            self.assertAlmostEqual(p[19, 1, 3], -v*.15, places=12)
        for i, j in ((0, -1), (4, 5), (5, 6), (2, -3)):
            x, y = self.emitted[i], self.emitted[j]
            np.testing.assert_array_equal(x[1], y[1])
            for k in (3, 4):
                for p, q in zip(x[k], y[k], strict=True):
                    np.testing.assert_array_equal(p, q)
        for field, value in (("holdUntil", 2.4), ("t", 2.01)):
            bad = self.frames.copy()
            bad[285] = dict(bad[285], **{field: value})
            with self.assertRaisesRegex(ValueError, "hold"):
                plan(bad)

    def test_moving_contact_full_hulls_and_shape(self):
        pre = {k: [] for k in IDS[1:]}
        lifts = {k: [] for k in IDS[1:]}
        for row, poses, zones, baseline, proposed, stats in self.emitted:
            transform = np.linalg.solve(poses[20], poses[19])
            self.assertIsNone(proposed[0])
            for j in (1, 2):
                name = IDS[j]
                before, p = baseline[j], proposed[j]
                self.assertIsNotNone(p)
                check_displacement(before, p, stats[j])
                lifts[name].append(stats[j]["lift"])
                old = self.ball.audit(xform(transform, before), zones, self.ids[name], parity=True)
                pre[name].append(old["preCount"])
                new = self.ball.audit(xform(transform, p), zones, self.ids[name], parity=True)
                self.assertTrue(clears(new))
                self.assertEqual(new["targetPairs"], 24)
                self.assertEqual(new["contacts"], [0, 0, 0, 0])
                self.assertGreater(new["minRimArrival"], EPS)
                self.assertEqual(new["preCount"], 0)
                self.assertEqual(new["terminalCount"], 0)
                self.assertEqual(sections(p, SIDES)["reversed"], 0)
        for k in pre:
            self.assertEqual(pre[k][0], 0)
            self.assertGreater(pre[k][4], 0)
            self.assertGreater(max(lifts[k]), min(lifts[k]))

    def test_target_only_never_excuses_rim_or_bridge(self):
        _, poses, zones, baseline, proposed, stats = self.emitted[4]
        m = np.linalg.solve(poses[20], poses[19])
        candidate = xform(m, proposed[1])
        q = self.ids["VM"]
        for idx in (PRE_END-1, PRE_END, TIP-2):
            changed = candidate.copy()
            changed[idx] = np.zeros(3)
            incident = self.ball.audit(changed, zones, q)
            self.assertFalse(clears(incident))
            self.assertGreater(sum(incident["contacts"]), 0)
            self.assertGreater(incident["peak"], .01)
        with self.assertRaisesRegex(ValueError, "selected face"):
            self.ball.audit(candidate, zones, self.ids["VL"])
        with self.assertRaisesRegex(ValueError, "selected face"):
            self.ball.audit(proposed[1], zones, q)
        with self.assertRaisesRegex(ValueError, "fixed"):
            changed = proposed[1].copy()
            changed[FIRST*SIDES, 0] -= .001
            check_displacement(baseline[1], changed, stats[1])
        with self.assertRaisesRegex(ValueError, "nonrigid"):
            changed = proposed[1].copy()
            changed[PRE_END-1, 2] += .001
            check_displacement(baseline[1], changed, stats[1])

    def test_overlap_guard_and_no_old_geometry_fallback(self):
        row, _, zones, original, draft, _ = self.emitted[0]
        report = {}
        compare_peers(report, row, original, [original[0], None, draft[2]], zones.faces)
        self.assertEqual(report["VL_in_VM"]["counts"]["unobservedCandidate"], 1)
        self.assertEqual(report["VL_in_VI"]["counts"]["compared"], 1)
        with patch("offline.peer_depths", side_effect=[{(0, 2): .002}, {(0, 2): .011}]):
            self.assertEqual(compare_peers({}, row, original, draft, zones.faces), {2})

    def test_secondary_support_catches_new_contact(self):
        _, _, zones, baseline, proposed, _ = self.emitted[4]
        p = proposed[2]
        centre = p[63*SIDES]
        obstacle = Bone(box()*.02+centre, strict=True)
        self.assertTrue(clears(obstacle.audit(baseline[2], zones)))
        self.assertFalse(clears(obstacle.audit(p, zones)))
        # Changing a query must invalidate repeated-pose reuse.
        self.assertTrue(clears(obstacle.audit(baseline[2], zones)))

    def test_a_partial_probe_can_never_enable_display(self):
        result = audit(self.recipe, self.frames, self.plan[569:574], self.three,
                       {PATELLA: self.ball}, self.ids, full=False)
        self.assertFalse(result["visible"])
        self.assertEqual(result["disposition"], "HIDDEN")
        self.assertEqual(result["samples"]["holdStates"], 3)
        self.assertFalse(any(result["blockers"].values()))
        self.assertFalse(result["fullCycle"])
        self.assertFalse(result["completeAudit"])

    def test_focused_scope_is_partial_and_reports_primary_geometry(self):
        sample = self.plan[570:573]
        result = audit(self.recipe, self.frames, sample, self.three,
                       {PATELLA: self.ball}, self.ids, full=False, patella_only=True)
        self.assertFalse(result["visible"] or result["completeAudit"])
        self.assertEqual(result["checkedKeyMatrixElements"], 160*16)
        self.assertEqual(result["disposition"], "HIDDEN")
        self.assertEqual(result["peers"], {})
        self.assertEqual(result["proposed"]["VM"]["patella"]["counts"]["observed"], 3)
        self.assertEqual(result["proposed"]["VI"]["patella"]["counts"]["centrePathContactSamples"], 0)
        self.assertEqual(result["original"]["VI"]["patella"]["counts"]["centrePathContactSamples"], 3)
        with self.assertRaisesRegex(ValueError, "focused"):
            audit(self.recipe, self.frames, sample, self.three,
                  {PATELLA: self.ball}, self.ids, full=True, patella_only=True)


if __name__ == "__main__":
    unittest.main()
