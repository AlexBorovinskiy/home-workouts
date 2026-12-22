"""Regression controls on the exact public inputs. Never print coordinates or matrices."""
from dataclasses import replace
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    import hip_source as h
finally:
    sys.path.pop(0)

PUBLIC = "--public" in sys.argv
if PUBLIC:
    sys.argv.remove("--public")


@unittest.skipUnless(PUBLIC, "requires local public source objects")
class RightHipSource(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pins, cls.e = h.binding.pins()
        cls.ref, cls.side, cls.sacrum, cls.fit, cls.native = h._registration(cls.pins)
        cls.align, cls.body, right_ref = h._standing(cls.ref, cls.e)
        cls.clock, cls.move, cls.shift, cls.right, cls.femur = h._driver(cls.e, right_ref)
        cls.placement = cls.move @ cls.align @ cls.body
        cls.parent = cls.placement @ cls.ref.pelvis_to_donor
        cls.rotations = cls.femur[:, :3, :3]

    def test_before_motion(self):
        with patch.object(h.w, "source", side_effect=AssertionError("unexpected-motion-read")):
            ref = h.read_right_hip()
        for basis, point in ((ref.pelvis_to_donor, ref.pelvis_local),
                             (ref.femur_r_to_donor, ref.femur_r_local)):
            self.assertFalse(point.flags.writeable or basis.flags.writeable)
            self.assertLess(h.max_mm(basis @ point - ref.baked_femur_local), 1e-10)
        self.assertGreater(h.max_mm(ref.baked_femur_local - ref.femur_r_local), 1.)
        self.assertFalse(ref.baked_femur_local.flags.writeable)

    def test_public_cycle(self):
        r = h.audit()
        self.assertEqual((r["status"], r["producerKeys"], r["isolated"]["samples"]), ("CT_SOURCE_ONLY", 571, 126))
        self.assertEqual((r["root"], r["N128"], r["parent19"]), ("UNKNOWN",)*3)
        self.assertEqual((r["registeredFK"], r["BKeys"], r["verdict"]), (0, 0, None))
        self.assertEqual(r["rotationSource"], "external-lower-3x3")
        self.assertAlmostEqual(r["sidesMaxMm"], 8.66309727e-5, places=10)
        self.assertAlmostEqual(r["weldVsBodyMaxMm"], .0001899608484, places=10)
        self.assertAlmostEqual(r["weldVsChildMaxMm"], .0002085253298, places=10)
        for k in ("sidesUnexplainedMaxMm", "weldUnexplainedMaxMm", "withExternalRotationProbeMaxMm"):
            self.assertLess(r[k], 1e-9)
        self.assertEqual(self.clock[285]["holdUntil"], 2.5)
        self.assertEqual(self.clock[-1]["t"], 4.5)

    def test_original_generators(self):
        # Independent implementation check. Only the test converts the producer orientation
        # to a quaternion for hipMotion. No target translation enters the relative rotation.
        root = Path(__file__).resolve().parents[2]
        for path, expected in [
            ("qa/ct-pelvis-motion.mjs", "cff141531da90ea2ea230612149911040bfcfacf6b0a6718fd4c708fd9c07b15"),
            ("qa/ct-v5d-r4-spine.mjs", "201e4ab6b19cbda0880b1245b2f233dbb768b834bbbb11cb688f5c93001c7880"),
            ("opensim-lab/vendor/three-anatomy.mjs", "100a695a1f790c119eb782ba37f86ff3fa5aefedda4dfec4b601973b14ba5f66"),
        ]:
            self.assertEqual(h.sha((root / path).read_bytes()), expected)
        track = json.loads(h.d.blob(h.d.AXIAL))
        track = dict(meshKeys=track["meshKeys"], frames=track["frames"][:1])
        data = dict(track=track, side=self.side, anchor=(self.body @ self.ref.baked_femur_local)[:3].tolist(),
                    motion=self.placement.transpose(0, 2, 1).reshape(-1, 16).tolist(),
                    orientation=self.rotations.tolist(), shift=self.shift.tolist(),
                    target=self.femur.transpose(0, 2, 1).reshape(-1, 16).tolist())
        script = """
import {readFileSync} from 'node:fs';
import * as T from './opensim-lab/vendor/three-anatomy.mjs';
import {hipMotion} from './qa/ct-pelvis-motion.mjs';
import {ctV5dR4ArchivedHip} from './qa/ct-v5d-r4-spine.mjs';
const input = JSON.parse(readFileSync(0,'utf8'));
const v = a => new T.Vector3().fromArray(a);
const archived = ctV5dR4ArchivedHip(input.track, {sides:{r:input.side}}, 'r');
const center = v(input.side.referenceCenterM);
let maxAbs = 0, shiftErrorMm = 0;
for (const [i,values] of input.motion.entries()) {
  const body = new T.Matrix4().fromArray(values), r = input.orientation[i];
  const external = new T.Matrix4().set(...r[0],0, ...r[1],0, ...r[2],0, 0,0,0,1);
  const q = new T.Quaternion().setFromRotationMatrix(body.clone().invert().multiply(external)).normalize();
  const fixed = hipMotion(T,body,center,q);
  const delta = v(input.shift[i]), expected = new T.Matrix4().fromArray(input.target[i]);
  const diff = center.clone().applyMatrix4(expected).sub(center.clone().applyMatrix4(fixed));
  shiftErrorMm = Math.max(shiftErrorMm,1000*diff.distanceTo(delta));
  const placed = new T.Matrix4().makeTranslation(...delta.toArray()).multiply(fixed);
  maxAbs = Math.max(maxAbs,...placed.elements.map((x,k) => Math.abs(x-expected.elements[k])));
}
console.log(JSON.stringify({keys:input.motion.length,shiftErrorMm,maxAbs,
  archivedErrorMm:1000*v(archived).distanceTo(v(input.anchor))}));
"""
        proc = subprocess.run(["node", "--input-type=module", "-e", script], cwd=root,
                              input=h.w.canonical(data), capture_output=True, check=True)
        stats = json.loads(proc.stdout)
        self.assertEqual(stats["keys"], 571)
        self.assertLess(stats["archivedErrorMm"], 1e-9)
        self.assertLess(stats["shiftErrorMm"], 1e-9)
        self.assertLess(stats["maxAbs"], 1e-9)
        print(json.dumps(dict(control="original-hipMotion", **stats)))

    def test_native_replacement_and_double_bake(self):
        r = self.ref
        # Change just one end of the actual CT sweep, with no stance compensation.
        native = replace(r, pelvis_local=np.linalg.solve(r.pelvis_to_donor, self.native))
        doubled = replace(r, femur_r_local=r.baked_femur_local)
        for wrong in (native, doubled):
            self.assertRaisesRegex(h.w.Reject, "ct-sweep-pivot", h._isolated, wrong, self.side)
        self.assertAlmostEqual(h.max_mm(self.native-r.baked_femur_local), 40.588873065, places=7)

    def test_source_corruption(self):
        original = h.d.record

        def change(name):
            def edited(oid, member, digest):
                raw = original(oid, member, digest)
                if member == "ct-hip.json":
                    sides = raw["sides"]
                    mesh = sides["r"]["meshes"]["pelvis"]
                    if name == "swap":
                        sides["r"], sides["l"] = sides["l"], sides["r"]
                    elif name == "wrong-buffer":
                        mesh["positionsSha256"] = sides["l"]["meshes"]["pelvis"]["positionsSha256"]
                    elif name == "units":
                        sides["r"]["centerM"] = [1000*x for x in sides["r"]["centerM"]]
                    elif name == "transpose":
                        mesh["restToWorld"] = h.mat(mesh["restToWorld"]).ravel().tolist()
                return raw
            return edited

        for name, code in (("swap", "ct-side-profile"), ("wrong-buffer", "ct-identity"),
                           ("units", "ct-rest-center"), ("transpose", "ct-body")):
            with self.subTest(name=name), patch.object(h.d, "record", side_effect=change(name)):
                self.assertRaisesRegex(h.w.Reject, code, h.read_right_hip)

    def test_missing_profile_and_order(self):
        with patch.object(h, "PROFILE", "0"*40):
            self.assertRaisesRegex(h.w.Reject, "missing-", h.read_right_hip)
        wrong = self.body @ self.align @ self.move @ self.ref.pelvis_to_donor
        self.assertRaisesRegex(h.w.Reject, "parent-order", h.arithmetic, wrong, self.parent, "parent-order")
        wrong_mount = h._mount(self.fit) @ self.move @ self.align @ self.sacrum
        welded = self.move @ self.align @ self.sacrum @ h._mount(self.fit)
        self.assertRaisesRegex(h.w.Reject, "weld-order", h.arithmetic, wrong_mount, welded, "weld-order")

    def test_pitch_blind_center(self):
        (h0, theta0), movement, *_ = h.w.tracks(self.e, None)
        flipped = np.stack([h.translation(mid) @ h.turn_z(theta-theta0) @ h.translation(-h0)
                            for mid, theta in movement])
        wrong = flipped @ self.align @ self.body @ self.ref.pelvis_to_donor
        diff = self.parent - wrong
        # The selected point alone cannot validate the pitch. Use the independently sourced body origin.
        pivot = h.max_mm(diff @ self.ref.pelvis_local)
        origin = h.max_mm(diff[:, :, 3])
        self.assertLess(pivot, 1e-9)
        self.assertGreater(origin, 1.)
        self.assertRaisesRegex(h.w.Reject, "pelvis-body", h.arithmetic, wrong, self.parent, "pelvis-body")
        print(json.dumps(dict(control="reversed-pitch", pivotMaxMm=pivot, pelvisOriginMaxMm=origin)))

    def test_full_rotation_off_axis(self):
        # Reflect the relative rotation in donor coordinates on both sides. Still proper and centred.
        basis = self.placement[:, :3, :3]
        rel = np.linalg.solve(basis, self.rotations)
        mirror = np.diag([1., 1., -1.])
        wrong = h._predict(self.ref, self.parent, self.shift, basis @ mirror @ rel @ mirror)
        diff = self.femur - wrong
        pivot = h.max_mm(diff @ self.ref.baked_femur_local)
        probe = h.max_mm(diff @ self.ref.femur_r_to_donor[:, 3])
        self.assertLess(pivot, 1e-9)
        self.assertGreater(probe, 1.)
        self.assertRaisesRegex(h.w.Reject, "external-rotation", h.place_baked, self.ref,
                               self.parent[285], self.shift[285], self.rotations[285] @ mirror)
        print(json.dumps(dict(control="mirrored-relative-rotation", pivotMaxMm=pivot, femurOriginMaxMm=probe)))

    def test_translation_is_held_out(self):
        self.assertRaisesRegex(h.w.Reject, "parent-frame", h.place_baked, self.ref,
                               self.parent[285].T, self.shift[285], self.rotations[285])
        self.assertRaisesRegex(h.w.Reject, "parent-frame", h.place_baked, self.ref,
                               self.parent[285], np.full(3, np.nan), self.rotations[285])
        self.assertRaisesRegex(h.w.Reject, "external-rotation", h.place_baked, self.ref,
                               self.parent[285], self.shift[285], self.femur[285])
        target = self.femur.copy()
        target[:, 0, 3] += .01
        child = h._predict(self.ref, self.parent, self.shift, target[:, :3, :3])
        self.assertLess(h.max_mm((child-self.femur)[:, :, 3]), 1e-9)
        self.assertAlmostEqual(h.max_mm((child-target)[:, :, 3]), 10., places=9)
        self.assertRaisesRegex(h.w.Reject, "translation", h.arithmetic, child, target, "translation")
        fixed = h._predict(self.ref, self.parent, np.zeros_like(self.shift), self.rotations)
        self.assertRaisesRegex(h.w.Reject, "lost-side-change", h.arithmetic,
                               fixed, self.femur, "lost-side-change")


if __name__ == "__main__":
    if not PUBLIC:
        sys.exit("Specify --public to run the real-source checks")
    unittest.main()
