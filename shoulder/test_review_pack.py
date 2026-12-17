"""Synthetic tests only. Run python3 -I -B shoulder/test_review_pack.py."""
import base64
import copy
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

import numpy as np
from PIL import Image

CLI = Path(__file__).with_name("review_pack.py").resolve()
spec = spec_from_file_location("review_pack", CLI)
r = module_from_spec(spec)
spec.loader.exec_module(r)


def unit(v):
    return np.array(v, float) / np.linalg.norm(v)


def toy():
    # An asymmetric indexed tetrahedron in fabricated units of metres.
    return (np.array([[0, 0, 0], [.02, 0, 0], [0, .02, 0], [0, 0, .02]]),
            np.array([[2, 0, 1], [3, 1, 2], [0, 3, 2], [1, 3, 0]]))


class TestReview(unittest.TestCase):
    def test_orthogonal_axes_and_pixel_signs(self):
        for bone, vectors in [
            ("S132", [[1, 0, -1], [0, 1, 0], [1, 0, 1]]),
            ("H72", [[-1, 0, 1], [1, 1, 1], [-1, 2, -1]]),
        ]:
            x, y, n = map(unit, vectors)
            expected = {"face": [x, y, n], "profile": [n, y, -x], "cross": [x, -n, y]}
            for name, axes in expected.items():
                frame = r.axes(bone, name)
                np.testing.assert_allclose(frame, axes, atol=1.e-14)
                np.testing.assert_allclose(frame @ frame.T, np.eye(3), atol=1.e-14)
                self.assertAlmostEqual(np.linalg.det(frame), 1.)
                xyz = np.vstack([[0, 0, 0], .01*np.array(axes)])
                np.testing.assert_allclose(r.project(xyz, np.zeros(3), frame),
                    [[460, 500, 0], [560, 500, 0], [460, 400, 0], [460, 500, .01]], atol=1.e-13)

    def test_face_id_original_corner_order_and_frontmost_depth(self):
        tri = np.array([[160.5, 200.5, 0], [164.5, 200.5, 0], [160.5, 204.5, 0]])
        front = tri + [0, 0, .1]
        scene = np.stack([tri, front])
        index, weights = r.pick(scene, (161, 202))
        self.assertEqual((index, weights), (1, [.25, .25, .5]))
        self.assertEqual(r.visible(scene)[202-100, 161-60], 1)
        self.assertEqual(r.pick(scene[::-1, ::-1], (161, 202)), (0, [.5, .25, .25]))
        np.testing.assert_allclose(r.resolve(toy(), 0, weights), [.01, .005, 0])
        for pixel in [(0, 0), (160, 199), (860, 200), (61, 900)]:
            with self.assertRaises(ValueError):
                r.pick(scene, pixel)
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            r.pick(np.stack([front, front]), (161, 202))

    def test_reject_bad_face_or_barycentrics(self):
        for face in [-1, 4, True, 0.0, "1"]:
            with self.assertRaises(ValueError):
                r.resolve(toy(), face, [1, 0, 0])
        for w in [[1, 0], [1, -.1, .1], [.3, .3, .3], [False, 1, 0],
                  [float("nan"), 1, 0], [float("inf"), 0, 0], [0, 0, "1"]]:
            with self.assertRaises(ValueError):
                r.resolve(toy(), 0, w)

    def test_slot_identity_side_and_reflection(self):
        rows = [dict(id=str(i)) for i in range(160)]
        for bone in r.BONES.values():
            rows[bone["slot"]] = dict(id=bone["id"], geometry=bone["id"],
                                      group=bone["group"], mirrorZ=False)
        r.verify_slots(rows)
        for index in (72, 132):
            for change in [dict(mirrorZ=True), dict(geometry="different"),
                           dict(id=rows[index]["id"].replace("right", "left"))]:
                bad = copy.deepcopy(rows)
                bad[index].update(change)
                with self.assertRaises(ValueError):
                    r.verify_slots(bad)
        rows[72], rows[132] = rows[132], rows[72]
        with self.assertRaises(ValueError):
            r.verify_slots(rows)

    def test_soup_and_little_endian_index_buffer(self):
        v, f = toy()
        for indexed in (False, True):
            a = v if indexed else v[f].reshape(-1, 3)
            raw = a.astype("<f4").tobytes()
            src = dict(id="synthetic", positionCount=len(a), positionsSha256=r.digest(raw),
                       positionsF32LE=base64.b64encode(raw))
            pin = dict(id="synthetic", vertices=len(a), faces=4, positionsSha256=r.digest(raw),
                       indexBits=16 if indexed else None)
            if indexed:
                idx = f.astype("<u2").tobytes()
                src.update(indexBits=16, indexCount=12, indicesLE=base64.b64encode(idx))
                pin["indicesSha256"] = r.digest(idx)
            verts, faces = r.decode(src, pin)
            np.testing.assert_array_equal(verts[faces], v[f].astype("<f4"))
            with self.assertRaises(ValueError):
                r.decode({**src, "positionsF32LE": base64.b64encode(raw[::-1])}, pin)
            with self.assertRaises(ValueError):
                r.decode({**src, "indicesLE": base64.b64encode(bytes(24))}, pin)

    def test_independent_drafts_and_manual_categories(self):
        meshes = {bone: toy() for bone in r.BONES}
        a, b = r.template("1"), r.template("2")
        for draft in (a, b):
            self.assertEqual(r.check_draft(meshes, draft)["counts"],
                             dict(rim=0, bed=0, head=0, exclusion=0, UNKNOWN=0))
        example = dict(bone="S132", face=0, barycentric=[.25, .25, .50])
        a["labels"]["rim"].append(example)
        self.assertEqual(b["labels"]["rim"], [])
        self.assertEqual(r.check_draft(meshes, a, True)["positionsInDraftOrder"]["rim"],
                         [dict(bone="S132", localMetres=[.01, .005, 0.])])
        with self.assertRaisesRegex(ValueError, "duplicate"):
            a["labels"]["UNKNOWN"].append(example)
            r.check_draft(meshes, a)
        b["labels"]["head"].append(example)
        with self.assertRaisesRegex(ValueError, "wrong bone"):
            r.check_draft(meshes, b)
        for field in ("side", "zipSha256", "replaySha256", "units", "indexBase"):
            altered = copy.deepcopy(r.template("1"))
            altered["source"][field] = "wrong"
            with self.assertRaises(ValueError):
                r.check_draft(meshes, altered)
        with self.assertRaisesRegex(ValueError, "duplicate"):
            r.unique([("face", 1), ("face", 2)])

    def test_synthetic_pack_and_tamper_refusals(self):
        meshes = {bone: toy() for bone in r.BONES}
        with TemporaryDirectory() as temp:
            dest = Path(temp) / "new"
            r.export_pack(meshes, dest)
            self.assertEqual(len(list(dest.iterdir())), 9)
            for name in r.PANELS:
                with Image.open(dest / name) as im:
                    self.assertEqual(im.size, (920, 960))
                    im.load()
            with self.assertRaises(ValueError):
                r.export_pack(meshes, dest)
            path = dest / "S132-face.png"
            original = (dest / "manifest.json").read_bytes()
            manifest = json.loads(original)
            manifest["source"]["side"] = "left"
            (dest / "manifest.json").write_text(json.dumps(manifest))
            with self.assertRaisesRegex(ValueError, "source"):
                r.select_pixel(meshes, path, (460, 500))
            (dest / "manifest.json").write_bytes(original)
            path.write_bytes((dest / "H72-face.png").read_bytes())
            with self.assertRaisesRegex(ValueError, "modified"):
                r.select_pixel(meshes, path, (460, 500))

    def test_wrong_size_and_same_size_wrong_digest_through_cli(self):
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            fake, dest = folder / "synthetic.zip", folder / "new"
            for length in (16, 49890803):
                with fake.open("wb") as f:
                    f.truncate(length)
                proc = subprocess.run([sys.executable, "-I", "-B", str(CLI), str(fake),
                                       "export", str(dest)], capture_output=True, timeout=30)
                self.assertEqual((proc.returncode, proc.stdout), (2, b""))
                self.assertIn(b"wrong A/B ZIP", proc.stderr)
                self.assertFalse(dest.exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
