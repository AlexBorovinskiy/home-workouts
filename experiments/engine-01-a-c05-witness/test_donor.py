"""Real-source regressions. Run explicitly with the public blobs in the README."""
import copy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import numpy as np
from scipy.spatial.transform import Rotation

sys.path.insert(0, str(Path(__file__).resolve().parent))
import donor as d
sys.path.pop(0)

PUBLIC = "--public" in sys.argv
if PUBLIC:
    sys.argv.remove("--public")


@unittest.skipUnless(PUBLIC, "requires pinned public Git objects")
class DonorSource(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ref, cls.diag = d.read_donor()
        cls.records = [json.loads(d.blob(k)) for k in (d.TOPOLOGY, d.SEQUENCES, d.WELD)]

    def test_donor_only(self):
        r, diag = self.ref, self.diag
        self.assertEqual((r.sequence, diag["c05Matrices"], diag["publicKeys"]), ("pronation", 1011, 571))
        self.assertFalse(r.pelvis_mesh.flags.writeable)
        self.assertFalse(r.hip_in_pelvis.flags.writeable)
        self.assertAlmostEqual(diag["oldJointVsChosenMm"], 40.588873065, places=7)
        self.assertAlmostEqual(diag["hipSeparationMaxMm"], 8.66309727e-5, places=10)
        self.assertEqual(diag["reversedPitchKey"], 205)
        self.assertAlmostEqual(diag["reversedPitchMaxMm"], 91.2631167, places=6)
        self.assertAlmostEqual(diag["reversedPitchHoldMm"], 90.0753993, places=6)

    def test_wrong_body_parent(self):
        top, seq, weld = self.records
        wrong = copy.deepcopy(top)
        next(j for j in wrong["joints"] if j["child"] == "femur_r")["parent"] = "sacrum"
        self.assertRaisesRegex(d.w.Reject, "donor-tree", d.native_frames, wrong, seq, weld, "pronation")

    def test_wrong_weld(self):
        top, seq, weld = self.records
        wrong = copy.deepcopy(weld)
        wrong["surfaceFit"]["rotation"] = np.transpose(weld["surfaceFit"]["rotation"])
        self.assertRaisesRegex(d.w.Reject, "sacrum-weld", d.native_frames, top, seq, wrong, "pronation")

    def test_earlier_femur_pose(self):
        # Same named sequence, same parent and pelvis, before the neutral leg correction.
        with patch.object(d, "SEQUENCES", "624b626bf2d85c0c1f0b192cc25bb02b58beff80"):
            self.assertRaisesRegex(d.w.Reject, "body-reference", d.read_donor)

    def test_missing_source_and_wrong_member(self):
        self.assertRaisesRegex(d.w.Reject, "missing-", d.blob, "0" * 40)
        self.assertRaisesRegex(d.w.Reject, "member-sha", d.record, d.HIP, "ct-hip.json", d.w.C05_JS)

    def test_mirrored_rotation(self):
        # The archived quaternion was extracted from these same rows. Round trip only.
        pins = json.loads(d.blob(d.AXIAL))["inputsSha256"]
        art = d.record(d.BILATERAL, "bilateral-articulation.json", pins["articulation"])
        hip = d.record(d.HIP, "ct-hip.json", art["inputsSha256"]["hip"])
        center = np.array(hip["sides"]["r"]["referenceCenterM"])
        probe = self.ref.femur_ct_mesh[:3, 3]  # Off-axis origin, no anatomical interpretation.
        mirror = np.diag([1., 1., -1.])
        shifts, errors = [], []
        for s in art["samples"]:
            pelvis = d.mat(s["pelvisMatrix"])
            rot = Rotation.from_quat(s["sides"]["r"]["hipRotation"]).as_matrix()

            def transport(rotation, x):
                return pelvis @ np.r_[center + rotation @ (x - center), 1.]

            wrong = mirror @ rot @ mirror
            self.assertTrue(np.array_equal(transport(wrong, center), transport(rot, center)))
            moved = transport(rot, probe)
            errors.append(d.max_mm(moved - d.mat(s["femurMatrices"]["r"]) @ np.r_[probe, 1.]))
            shifts.append(d.max_mm(moved - transport(wrong, probe)))
        self.assertEqual(len(shifts), 9)
        self.assertAlmostEqual(max(errors), 4.97091e-8, places=10)
        self.assertAlmostEqual(max(shifts), 3.230151829, places=7)


if __name__ == "__main__":
    unittest.main()
