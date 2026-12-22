"""Independent quaternion fixture and optional public driver checks. Never opens a real factor or B file."""
from copy import deepcopy
from dataclasses import replace
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
try:
    import hip_factors as f
    from synthetic_hip import example
finally:
    sys.path.pop(0)

PUBLIC = "--public" in sys.argv
if PUBLIC:
    sys.argv.remove("--public")


class Synthetic(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc, cls.clock, cls.driver, cls.target = example(f.HipDriver)
        cls.digest = cls.driver.clock_sha256
        cls.factors = f.decode(f.binding.parse(f.w.canonical(cls.doc)))
        cls.world = f.restore(cls.factors, cls.clock, cls.digest)
        cls.poses = f.predict(cls.world, cls.driver)

    def cli(self, *args, code=1):
        result = subprocess.run([sys.executable, "-I", "-B", str(HERE/"hip_factors.py"), *args],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, code)
        self.assertFalse(result.stderr)
        return json.loads(result.stdout)

    def test_normal_entry(self):
        report = self.cli("--synthetic", code=0)
        self.assertEqual(report["scope"], "synthetic-only")
        self.assertEqual((report["factorKeys"], report["synthetic"]["keys"]), (286, 571))
        self.assertEqual([report[k] for k in ("parent19", "N128", "root")], ["UNKNOWN"]*3)
        self.assertEqual([report[k] for k in ("registeredFK", "BKeys", "interpolatedSamples", "verdict")],
                         [0, 0, 0, None])
        self.assertLess(report["synthetic"]["rotationMaxAbs"], 1e-12)
        self.assertLess(report["synthetic"]["ctOriginMaxMm"], 1e-9)
        for array in (self.factors.stance, self.factors.planted_w, self.factors.knee_rf,
                      self.world.rotation, self.poses):
            self.assertFalse(array.flags.writeable)

    def test_no_synthetic_substitution_or_path_disclosure(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"do-not-report.json"
            path.write_bytes(f.w.canonical(self.doc))
            link = Path(tmp)/"link"
            link.symlink_to(path)
            for args, reason in [
                    (["--factors", path, "--seek2", path], "factor-identity"),
                    (["--factors", link], "factors-file"),
                    (["--factors", Path(tmp)/"missing"], "factors-file"),
                    (["--synthetic", "--seek2", path], "arguments"),
                    (["--factors", path, "--synthetic"], "arguments"),
                    (["--factors", path, "--parent", "128"], "arguments")]:
                with self.subTest(reason=reason):
                    self.assertEqual(self.cli(*args), dict(status="REJECTED", reason=reason, verdict=None))

    def test_version_layout_and_map(self):
        for field, value, code in [
            ("schema", "claude-producer-factors/2", "factor-contract"),
            ("femur_world", "STANCE @ Rf[k] @ W[k] (4x4, row-major here)", "factor-contract"),
            ("femur_world", f.PRODUCT.replace("row-", "column-"), "factor-contract"),
            ("side", "l", "factor-contract"), ("parent", 128, "factor-contract"),
            ("keys", self.doc["keys"][:-1], "factor-keys"),
            ("frame_to_key", [False]+self.doc["frame_to_key"][1:], "factor-map"),
            ("frame_to_key", self.doc["frame_to_key"][:-1], "factor-map")]:
            with self.subTest(field=field, reason=code):
                self.assertRaisesRegex(f.w.Reject, code, f.decode, {**self.doc, field: value})
        # Same length and reflection, two interior indices wrong on each half.
        indices = self.doc["frame_to_key"].copy()
        indices[21:23] = [22, 21]
        indices[-23:-21] = [21, 22]
        self.assertEqual(indices, indices[::-1])
        self.assertRaisesRegex(f.w.Reject, "factor-map", f.decode, {**self.doc, "frame_to_key": indices})

    def test_shape_affine_and_proper_rotation(self):
        for value, reason in [
            (np.eye(4).ravel().tolist(), "factor-shape"),
            ([[True, 0, 0, 0]]*4, "factor-shape"),
            (np.asarray(self.doc["STANCE"]).T.tolist(), "factor-homogeneous"),
            (np.diag([1, 1, 1, np.nan]).tolist(), "factor-homogeneous"),
            (np.diag([1, 1, -1, 1]).tolist(), "factor-rotation"),
            (np.diag([1.01, 1, 1, 1]).tolist(), "factor-rotation")]:
            doc = deepcopy(self.doc)
            doc["keys"][-1]["Rf"] = value
            self.assertRaisesRegex(f.w.Reject, reason, f.decode, doc)

    def test_full_time_axis(self):
        wrong = deepcopy(self.clock)
        wrong[21]["t"] += 1e-5
        wrong[-22]["t"] = 4.5 - wrong[21]["t"]
        f.binding.check_clock(wrong)
        self.assertRaisesRegex(f.w.Reject, "time-identity", f.restore, self.factors, wrong, self.digest)
        self.assertRaisesRegex(f.w.Reject, "time-identity", f.compare, self.world, self.poses, self.target, wrong)
        wrong[285]["holdUntil"] = 2.4
        self.assertRaisesRegex(f.binding.Reject, "clock-hold", f.restore, self.factors, wrong, self.digest)
        self.assertRaisesRegex(f.w.Reject, "ct-driver-clock", f.predict, self.world,
                               replace(self.driver, clock_sha256="0"*64))

    def test_parent_side_and_scale(self):
        for change in (dict(body="128"), dict(body="sacrum"), dict(side="l"), dict(units="mm")):
            self.assertRaisesRegex(f.w.Reject, "ct-driver-frame", f.predict, self.world,
                                   replace(self.driver, **change))
        other = np.roll(self.driver.pelvis_world, 1, axis=0)
        self.assertRaisesRegex(f.w.Reject, "ct-parent-pivot", f.predict, self.world,
                               replace(self.driver, pelvis_world=other))
        repeated = self.driver.pelvis_world @ self.poses
        with patch.object(f.hip, "_predict", return_value=repeated):
            self.assertRaisesRegex(f.w.Reject, "ct-double-rotation", f.predict, self.world, self.driver)

    def test_factors_provide_no_translation(self):
        doc = deepcopy(self.doc)
        for matrix in [doc["STANCE"], *(m for key in doc["keys"] for m in key.values())]:
            for row in matrix[:3]:
                row[3] += 17
        world = f.restore(f.decode(doc), self.clock, self.digest)
        self.assertTrue(np.array_equal(f.predict(world, self.driver), self.poses))
        wrong = np.asarray(self.target).copy()
        wrong[285, 12:15] *= 1000.
        self.assertRaisesRegex(f.w.Reject, "ct-translation", f.compare, world, self.poses, wrong, self.clock)
        rows = np.asarray(self.target).reshape(-1, 4, 4).transpose(0, 2, 1).reshape(-1, 16)
        self.assertRaisesRegex(f.w.Reject, "target-columns", f.compare, world, self.poses, rows, self.clock)

    def test_noncommuting_factors_and_fixed_stance_bridge(self):
        a = self.factors
        parent = self.driver.pelvis_world[:, :3, :3]
        knee = a.knee_rf[list(a.frame_to_key)]
        # A deliberately invalid pelvis bridge agrees at stance and return and still centres the CT point.
        bridge = parent[0].T @ self.world.rotation[0] @ knee[0].T
        fitted = parent @ bridge @ knee
        self.assertLess(np.max(np.abs((fitted-self.world.rotation)[[0, -1]])), 1e-12)
        self.assertGreater(np.max(np.abs((fitted-self.world.rotation)[285])), .01)
        mirror = np.diag([1., 1., -1.])
        for rotation in [fitted, parent @ self.world.rotation, mirror @ self.world.rotation @ mirror,
                         (a.stance @ a.knee_rf @ a.planted_w)[list(a.frame_to_key)],
                         (a.planted_w @ a.stance @ a.knee_rf)[list(a.frame_to_key)]]:
            world = replace(self.world, rotation=rotation)
            poses = f.predict(world, self.driver)
            self.assertRaisesRegex(f.w.Reject, "world-orientation", f.compare, world, poses, self.target, self.clock)

    def test_slot19_and_side_before_comparison(self):
        # Exercise the production selector on an in-memory synthetic table, without a ZIP.
        right = dict(id="femur-r", geometry="femur", group="femur", mirrorZ=False)
        pins = dict(femur19Trace=dict(mesh=right))
        meshes = [dict(id=str(i)) for i in range(160)]
        for slot, body, side in [(107, "sacrum", None), (127, "pelvis", "L"), (128, "pelvis", "R")]:
            key = f.w.canonical(["synthetic", "test", body, side]).decode()
            meshes[slot] = dict(id=key, geometry=key, mirrorZ=False, group="spine" if slot == 107 else "pelvis")
        meshes[19], meshes[40] = right, dict(right, id="femur-l", mirrorZ=True)
        e = dict(lowerCommit="test", builderCommit="test", lowerBlob="lower", lp2Blob="lp", meshCount=160,
                 clockSha256=self.digest, meshTableSha256=f.sha(f.w.canonical(meshes, True)))
        provenance = dict(shoulder=dict(generator="test", builder="test"), lower=dict(blob="lower"), lp=dict(blob="lp"))
        frames = []
        for stamp, pose in zip(self.clock, self.target, strict=True):
            rows = [np.eye(4).ravel().tolist()] * 160
            rows[19], rows[40] = pose, pose
            frames.append(dict(stamp, matrices=rows))
        data = dict(schema="claude-v5d-ct-replay-v1", meshes=meshes, sourceCommit="test",
                    frames=frames, inputProvenance=provenance)
        report = f.compare(self.world, self.poses, *f._slot19(data, pins, e))
        self.assertEqual(report["coefficients"], 571*9)
        meshes[19], meshes[40] = meshes[40], meshes[19]
        self.assertRaisesRegex(f.w.Reject, "mesh-table", f._slot19, data, pins, e)
        e["meshTableSha256"] = f.sha(f.w.canonical(meshes, True))
        self.assertRaisesRegex(f.w.Reject, "seek2-femur", f._slot19, data, pins, e)

    def test_order_of_access(self):
        # The disk identity guard is exercised separately. Spies supply no real files.
        events = []

        def watch(name, fn):
            def wrapped(*args):
                result = fn(*args)
                events.append(name)
                return result
            return wrapped

        class TargetReached(Exception):
            pass

        def stop_at_b(*_):
            events.append("B")
            raise TargetReached

        with (patch.object(f, "_read_factors", return_value=self.factors),
              patch.object(f.binding, "pins", return_value=({}, {"clockSha256": self.digest})),
              patch.object(f, "_lp2", return_value=([], self.clock)),
              patch.object(f, "restore", side_effect=watch("rotation", f.restore)),
              patch.object(f, "_ct_driver", side_effect=watch("hip", lambda *_: self.driver)),
              patch.object(f, "predict", side_effect=watch("placement", f.predict)),
              patch.object(f, "_lower_target", side_effect=watch("lower", lambda *_: (self.target, self.clock))),
              patch.object(f, "_seek2_target", side_effect=stop_at_b)):
            with self.assertRaises(TargetReached):
                f.audit(Path("unused"), Path("unused"))
        self.assertEqual(events, ["rotation", "hip", "placement", "lower", "B"])


@unittest.skipUnless(PUBLIC, "requires pinned public Git objects")
class PublicDriver(unittest.TestCase):
    def test_metadata_and_ct_only(self):
        pins, e = f.binding.pins()
        source, parse = f.w.source, f.binding.parse

        def no_lower(record, folder, key):
            self.assertNotEqual(key, "lowerBlob")
            return source(record, folder, key)

        def no_femur(data):
            if isinstance(data, bytes):
                self.assertNotEqual(f.sha(data), f.LOWER_SHA)
            return parse(data)

        with patch.object(f.w, "source", side_effect=no_lower):
            rows, clock = f._lp2(pins, e)
        with (patch.object(f.binding, "parse", side_effect=no_femur),
              patch.object(f.hip, "_driver", side_effect=AssertionError("external orientation path"))):
            driver = f._ct_driver(e, rows)
        err = f.arithmetic((driver.pelvis_world @ driver.ref.pelvis_local)[:, :3] + driver.offset_m,
                           driver.right_m, "public-driver")
        target, other_clock = f._lower_target(e)
        self.assertEqual((clock, len(target)), (other_clock, 571))
        print(json.dumps(dict(scope="public-inputs-only", clockKeys=len(clock), ctPivotMaxAbsM=err,
                              factorKeys=0, comparedKeys=0, BKeys=0, verdict=None)))

    def test_wrong_parent_turn_about_correct_pivot(self):
        pins, e = f.binding.pins()
        rows, _ = f._lp2(pins, e)
        transport = f.hip.pelvis_transport

        def tilt(reference, movement, right_ref, right):
            change, delta = transport(reference, movement, right_ref, right)
            pivot = np.r_[right[285] - delta[285], 1.]
            extra = f.hip.translation(pivot) @ f.hip.turn_z(10.) @ f.hip.translation(-pivot)
            self.assertLess(np.max(np.abs(extra @ pivot - pivot)), 1e-12)
            change[285] = extra @ change[285]
            return change, delta

        with patch.object(f.hip, "pelvis_transport", side_effect=tilt):
            self.assertRaisesRegex(f.w.Reject, "ct-parent-basis", f._ct_driver, e, rows)

    def test_source_binding(self):
        pins, e = f.binding.pins()
        for key, value in (("units", "mm,deg,s"), ("matrixLayout", "row-major"), ("lowerSha256", "0"*64),
                           ("lowerCommit", "0"*40), ("lp2Origin", "0"*40)):
            self.assertRaises(f.w.Reject, f._lp2, pins, {**e, key: value})
        pins["femur19Trace"]["mesh"]["mirrorZ"] = True
        self.assertRaisesRegex(f.w.Reject, "source-frame", f._lp2, pins, e)


if __name__ == "__main__":
    unittest.main()
