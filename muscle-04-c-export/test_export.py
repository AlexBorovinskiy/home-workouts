"""Synthetic checks by default. Set M04_EXAMPLES or M04_C_ZIP for private tests."""
from base64 import b64decode, b64encode
from dataclasses import replace
from io import BytesIO
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import numpy as np

from c_input import (ACH, BELLIES, NAMES, POSES, SAMPLE_SHA256, Rejected, Surface,
                     check_junction, identical, load_bytes, sha)
import export_c as export


def synthetic():
    # Tiny artificial records for input guards only. Never routed into C.
    n = 8
    v = np.arange(n*3, dtype="<f4").reshape(n, 3)
    ids = np.array([[0, 0, -1]] + [[j+1, 1, j] for j in range(6)] + [[7, 2, -1]], "<i4")
    faces = np.array([[0, 2, 1], [1, 2, 7]], "<i4")
    rim = np.isin(ids[:, 0], [1, 2])
    mask = ids[:, 0] <= 3
    return Surface("standing", "soleus", ids, faces, rim, mask, mask.copy(), v,
                   v[[0, 3, 7]].astype("<f8"))


class SyntheticChecks(unittest.TestCase):
    def test_refuse_source_before_open_or_run(self):
        with patch.object(export.pins, "pinned_c") as unpack, patch.object(export, "capture") as run:
            with self.assertRaisesRegex(Rejected, "c-zip"):
                export.build(b"synthetic, wrong C")
            unpack.assert_not_called()
            run.assert_not_called()

    def test_refusal_does_not_publish_file(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "new.zip"
            source = Path(tmp) / "bad-source"
            source.write_bytes(b"synthetic, wrong C")
            with self.assertRaisesRegex(Rejected, "c-zip"):
                export.export(source, path)
            self.assertFalse(path.exists())

    def test_no_digest_from_incoming_archive(self):
        raw = export.pack({"x": b"synthetic"}, {"schema": "fake"})
        with patch("c_input.ZipFile") as unpack:
            with self.assertRaisesRegex(Rejected, "example-sha256"):
                load_bytes(raw)
            unpack.assert_not_called()

    def test_repeatable_pack(self):
        files = {"b": export.npy(synthetic().V), "a": b"synthetic"}
        left = export.pack(files, {"sample": 1})
        right = export.pack(dict(reversed(files.items())), {"sample": 1})
        self.assertEqual(left, right)

    def test_refuse_order_changes_even_with_same_faces(self):
        s = synthetic()
        for fields in (("ids",), ("V",), ("ids", "V")):
            with self.subTest(fields=fields):
                copies = {k: getattr(s, k).copy() for k in fields}
                for a in copies.values():
                    a[[4, 5]] = a[[5, 4]]
                with self.assertRaisesRegex(Rejected, "changed-"):
                    s.check_input(replace(s, **copies))

    def test_preserve_float_bits(self):
        s = synthetic()
        signed = s.V.copy()
        signed[0, 0] = -0.0
        self.assertTrue(np.array_equal(s.V, signed))
        for changed in (signed, s.V.astype("<f8")):
            with self.assertRaisesRegex(Rejected, "changed-V"):
                s.check_input(replace(s, V=changed))

    def test_rim_single_step_and_coherent_displacement(self):
        s = synthetic()
        row = {name: replace(s, mesh=name) for name in NAMES}
        layout = {name: dict(join_slot=0, cap_center_slot=0 if name == ACH else 7,
                             rim_to_achilles=[[1, 1], [2, 2]]) for name in NAMES}
        pose = dict(profile=dict(join=s.V[0]))
        check_junction(layout, pose, row)
        moved = s.V.copy()
        moved[1, 0] = np.nextafter(moved[1, 0], np.float32(np.inf))
        with self.assertRaisesRegex(Rejected, "rim-displaced"):
            check_junction(layout, pose, {**row, "soleus": replace(s, V=moved)})
        # If both sides drift together, coincidence alone cannot detect it.
        both = {k: replace(v, V=moved) for k, v in row.items()}
        check_junction(layout, pose, both)
        with self.assertRaisesRegex(Rejected, "changed-V"):
            s.check_input(both["soleus"])

    def test_reversed_winding_and_changed_masks(self):
        s = synthetic()
        for field in ("F", "junction", "cap", "fixed_rim", "C"):
            with self.subTest(field=field):
                a = getattr(s, field).copy()
                if field == "F":
                    a[0] = a[0, ::-1]
                else:
                    a[1] = 0
                with self.assertRaisesRegex(Rejected, "changed-" + field):
                    s.check_input(replace(s, **{field: a}))

    def test_private_destination(self):
        with self.assertRaisesRegex(Rejected, "outside-git"):
            export.private_path(export.HERE / "example.zip")
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "existing.zip"
            path.write_bytes(b"synthetic")
            with self.assertRaisesRegex(Rejected, "output-exists"):
                export.private_path(path)
            self.assertEqual(path.read_bytes(), b"synthetic")
            link = path.with_name("link")
            link.symlink_to(export.HERE, target_is_directory=True)
            with self.assertRaisesRegex(Rejected, "outside-git"):
                export.private_path(link / "example.zip")


EXAMPLES = os.getenv("M04_EXAMPLES")
SOURCE = os.getenv("M04_C_ZIP")


@unittest.skipUnless(EXAMPLES or SOURCE, "requires verified private sample or C")
class RealChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = Path(EXAMPLES).read_bytes() if EXAMPLES else export.build(Path(SOURCE).read_bytes())
        cls.data = load_bytes(cls.raw)
        cls.doc = cls.data.manifest

    def test_schedule_and_hold(self):
        samples = self.data.surfaces
        self.assertEqual(tuple(samples), POSES)
        poses = self.doc["poses"]
        self.assertEqual([p["key"] for p in poses], [0, 120, None, 154, 154])
        mid = poses[2]
        self.assertEqual((mid["index"], mid["alpha"], mid["source"]), (120, .5, "interpolated-pose"))
        self.assertEqual([p["time"] for p in poses[-2:]], [2, 2.25])
        self.assertEqual(poses[-1]["hold_until"], 2.5)
        # In this interval the femur moves, while the other three body
        # matrices hold. The SOL and ACH Float32 surfaces genuinely repeat.
        changed = {k for k in NAMES if not identical(samples["key120"][k].V, samples["mid120_121"][k].V)}
        self.assertEqual(changed, {"gastroc_med", "gastroc_lat"})
        for name in NAMES:
            self.assertTrue(identical(samples["key154"][name].V, samples["hold154"][name].V))
            self.assertTrue(identical(samples["key154"][name].C, samples["hold154"][name].C))
            self.assertNotEqual(poses[3]["binding_sha256"][name], poses[4]["binding_sha256"][name])
        with self.assertRaisesRegex(Rejected, "sample-or-mesh"):
            self.data.check_input("hold154", samples["key154"])

    def test_identity_and_masks(self):
        for sid, row in self.data.surfaces.items():
            self.data.check_input(sid, row)
            self.assertEqual(tuple(row), NAMES)
            with self.assertRaises(TypeError):
                row[ACH] = row[ACH]
            for name, total in zip(NAMES, [17, 9, 9, 32], strict=True):
                s = row[name]
                self.assertEqual(s.fixed_rim.sum(), total)
                self.assertEqual(s.cap.sum(), 33)
                self.assertEqual(s.junction.sum(), 193 if name == ACH else 257)
                self.assertTrue(np.all(~s.fixed_rim | s.cap) and np.all(~s.cap | s.junction))
                self.assertTrue(identical(s.ids, self.data.surfaces["standing"][name].ids))
                self.assertEqual(s.V.dtype, np.dtype("<f4"))
                self.assertEqual(s.F.dtype, np.dtype("<i4"))
                with self.assertRaises(ValueError):
                    s.V.setflags(write=True)

    def test_link_coverage_and_one_ulp_displacement(self):
        topo = self.doc["topology"]
        targets = [dst for k in BELLIES for _, dst in topo[k]["rim_to_achilles"]]
        self.assertEqual(len(targets), 35)
        self.assertEqual(set(targets), set(range(1, 33)))
        for pose in self.doc["poses"]:
            row = self.data.surfaces[pose["id"]]
            for name in NAMES:
                s = row[name]
                shifted = s.V.copy()
                i = np.flatnonzero(s.fixed_rim)[0]
                shifted[i, 0] = np.nextafter(shifted[i, 0], np.float32(np.inf))
                candidate = {**row, name: replace(s, V=shifted)}
                with self.assertRaisesRegex(Rejected, "rim-displaced"):
                    check_junction(topo, pose, candidate)
                with self.assertRaisesRegex(Rejected, "changed-V"):
                    self.data.check_input(pose["id"], candidate)

    def test_reordered_mesh_or_vertices(self):
        row = self.data.surfaces["key120"]
        with self.assertRaisesRegex(Rejected, "sample-or-mesh-order"):
            self.data.check_input("key120", dict(reversed(row.items())))
        gm = row["gastroc_med"]
        v = gm.V.copy()
        v[[100, 101]] = v[[101, 100]]
        with self.assertRaisesRegex(Rejected, "changed-V"):
            self.data.check_input("key120", {**row, gm.mesh: replace(gm, V=v)})

    def test_rehashed_permutation_refused(self):
        with ZipFile(BytesIO(self.raw)) as z:
            doc = json.loads(z.read("manifest.json"))
            files = {path: z.read(path) for path in doc.pop("files_sha256")}
        gm = self.data.surfaces["key120"]["gastroc_med"]
        v = gm.V.copy()
        v[[100, 101]] = v[[101, 100]]
        files["key120/gastroc_med/V.npy"] = export.npy(v)
        pose = doc["poses"][1]
        pose["source_float32_sha256"][gm.mesh] = sha(v.tobytes())
        pose["binding_sha256"][gm.mesh] = replace(gm, V=v).binding(pose)
        with self.assertRaisesRegex(Rejected, "example-sha256"):
            load_bytes(export.pack(files, doc))

    @unittest.skipUnless(SOURCE, "requires original C")
    def test_reproduce_and_refuse_changed_source(self):
        raw = Path(SOURCE).read_bytes()
        self.assertEqual(sha(self.raw), SAMPLE_SHA256)
        self.assertTrue(self.raw == export.build(raw), "sample is not byte reproducible")
        with self.assertRaisesRegex(Rejected, "c-zip"):
            export.build(raw[:-1] + bytes([raw[-1] ^ 1]))

    @unittest.skipUnless(SOURCE, "requires original C")
    def test_swap_in_capture_rejected_before_publication(self):
        # A transport error between the player and NPY serialization must
        # not become a new trusted reference even with valid IDs and faces.
        original_capture = export.capture

        def swapped(html):
            result = original_capture(html)
            part = result["poses"][1]["surfaces"]["gastroc_med"]
            points = np.frombuffer(b64decode(part["V"]), "<f4").copy().reshape(-1, 3)
            points[[100, 101]] = points[[101, 100]]
            part["V"] = b64encode(points.tobytes()).decode()
            return result

        with TemporaryDirectory() as tmp, patch.object(export, "capture", swapped):
            target = Path(tmp) / "swapped.zip"
            with self.assertRaisesRegex(Rejected, "example-sha256"):
                export.export(Path(SOURCE), target)
            self.assertFalse(target.exists())


if __name__ == "__main__":
    unittest.main()
