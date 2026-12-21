"""Synthetic unit checks and an optional public c05 cross-check. No delivery files."""
import importlib.util
import io
import math
from pathlib import Path
import struct
import sys
import unittest
from zipfile import ZipFile

import numpy as np

spec = importlib.util.spec_from_file_location("witness", Path(__file__).with_name("witness.py"))
w = importlib.util.module_from_spec(spec)
spec.loader.exec_module(w)
PUBLIC = "--public" in sys.argv
if PUBLIC:
    sys.argv.remove("--public")


class Synthetic(unittest.TestCase):
    def setUp(self):
        self.standing = np.stack([np.eye(4)] * 3)
        self.standing[:, :3, 3] = [[1, 0, 2], [0, 1, 0], [2, -1, 0]]
        self.standing[1, :3, :3] = [[0, 0, 1], [0, 1, 0], [-1, 0, 0]]
        self.ref = np.array([1., 2., 0.]), 10
        first = np.array([0., 3., 0.]), -80
        self.samples = [first, (np.array([2., 1., 0.]), 10), first]
        self.poses = w.forward(self.standing, self.ref, self.samples)

    def test_forward_order_and_columns(self):
        turn = np.array([[0, -1, 0, 2], [1, 0, 0, 2], [0, 0, 1, 0], [0, 0, 0, 1]])
        self.assertLess(np.max(abs(self.poses[0] - turn @ self.standing)), 1e-14)
        self.assertTrue(np.array_equal(self.poses[0], self.poses[-1]))
        self.assertFalse(self.poses.flags.writeable)
        self.assertNotEqual(w.fingerprint(self.standing), w.fingerprint(self.standing.swapaxes(-1, -2)))
        self.assertRaises(w.Reject, w.select, {"matrices": [[0]*16]*159})

    def test_negative_controls(self):
        errors = w.controls(self.standing, self.ref, self.samples, self.poses)["maxOriginShift"]
        self.assertAlmostEqual(errors["parCenterMm"], math.sqrt(2)*1000)
        self.assertNotEqual(errors["parCenterMm"], errors["parCenterPitchMm"])
        self.assertGreater(errors["doubleMotionMm"], 0)

    def test_compensation_can_hide_wrong_origin(self):
        # Construct a translated reference system and compatible mounts without any replay.
        offset = np.array([0.012, -0.003, 0.004])
        alternate = self.standing.copy()
        alternate[:, :3, 3] += offset
        wrong = w.forward(alternate, (self.ref[0] + offset, self.ref[1]), self.samples)
        self.assertLess(np.max(abs(wrong - self.poses)), 1e-14)
        self.assertNotEqual(w.fingerprint(alternate), w.fingerprint(self.standing))

    def test_absolute_difference(self):
        target = self.poses.copy()
        target[1, 2, 0, 3] += 0.001
        result = w.compare(self.poses, target)
        self.assertEqual(result["equalMatrices"], 8)
        self.assertAlmostEqual(result["maxOriginMm"], 1)
        target[1, 2, 0, 3] = np.nan
        self.assertRaises(w.Reject, w.compare, self.poses, target)

    def test_archive_and_member_identity(self):
        out = io.BytesIO()
        script = b'window.CT_REPLAY = {"synthetic":true};\n'
        with ZipFile(out, "w") as z:
            z.writestr("test.js", script)
        raw = out.getvalue()
        args = [raw, w.sha(raw), 1, "test.js", w.sha(script)]
        self.assertEqual(w.member(*args), {"synthetic": True})
        for i, bad in enumerate([raw + b"0", w.C05_ZIP, 2, "other.js", w.C05_JS]):
            changed = args.copy()
            changed[i] = bad
            self.assertRaises(w.Reject, w.member, *changed)

    def test_table_binding_clock_and_hold(self):
        meshes = [{"id": str(i)} for i in range(160)]
        for i, body, side in [(107, "sacrum", None), (127, "pelvis", "L"), (128, "pelvis", "R")]:
            key = w.canonical(["test", "test", body, side]).decode()
            meshes[i] = dict(id=key, geometry=key, mirrorZ=False, group="spine" if i == 107 else "pelvis")
        e = dict(lowerCommit="synthetic", builderCommit="test", lowerBlob="lower", lp2Blob="lp",
                 meshCount=160, meshTableSha256=w.sha(w.canonical(meshes, True)))
        manifest = dict(lower=dict(blob="lower"), lp=dict(blob="lp"), ramp="ramp")
        clock = [dict(t=i, phase="test", pelvisDropMm=0) for i in range(571)]
        clock[285]["holdUntil"] = 285.5
        e["clockSha256"] = w.sha(w.canonical(clock))
        matrices = [np.eye(4).flatten().tolist()] * 160
        for i, mat in zip(w.SLOTS, self.standing, strict=True):
            matrices[i] = mat.T.flatten().tolist()
        data = dict(schema="claude-v5d-ct-replay-v1", meshes=meshes, sourceCommit="synthetic",
                    inputProvenance=dict(manifest, shoulder=dict(generator="synthetic", builder="test")),
                    frames=[dict(row, matrices=matrices) for row in clock])
        args = data, e
        selected, stamps, _ = w.target_rows(*args)
        self.assertEqual(stamps, clock)
        self.assertEqual(selected.shape, (571, 3, 4, 4))
        self.assertTrue(np.array_equal(selected[-1], self.standing))
        self.assertRaisesRegex(w.Reject, "binding", w.target_rows, data, dict(e, builderCommit="other"))
        meshes[127], meshes[128] = meshes[128], meshes[127]
        self.assertRaisesRegex(w.Reject, "mesh-table", w.target_rows, *args)
        meshes[127], meshes[128] = meshes[128], meshes[127]
        del data["frames"][285]["holdUntil"]
        self.assertRaisesRegex(w.Reject, "clock", w.target_rows, *args)


@unittest.skipUnless(PUBLIC, "requires the seven public Git objects")
class Public(unittest.TestCase):
    def test_scalar_forward(self):
        e = w.evidence()
        original = w.standing(e, None)
        ref, movement, *_ = w.tracks(e, None)
        predicted = w.forward(original, ref, movement)
        # Independently project each column as a vector or point with scalar sin/cos.
        peak = 0.
        for (h, pitch), poses in zip(movement, predicted, strict=True):
            angle = math.radians(ref[1] - pitch)
            c, s = math.cos(angle), math.sin(angle)
            for source, pose in zip(original, poses, strict=True):
                for col in range(4):
                    x, y, z, a = source[:, col]
                    x, y, z = x-a*ref[0][0], y-a*ref[0][1], z-a*ref[0][2]
                    want = [c*x-s*y+a*h[0], s*x+c*y+a*h[1], z+a*h[2], a]
                    peak = max(peak, max(abs(pose[:, col]-want)))
        self.assertLess(peak, 1e-14)
        raw = b"".join(struct.pack("<16d", *m.T.flatten()) for m in original)
        self.assertEqual(w.sha(raw), w.STANDING)
        self.assertTrue(np.array_equal(original[1], original[2]))
        self.assertFalse(np.array_equal(original[0], original[2]))
        print("PUBLIC_SOURCE_ONLY matrices=1713 maxScalarDifference=%.17g" % peak)


if __name__ == "__main__":
    unittest.main()
