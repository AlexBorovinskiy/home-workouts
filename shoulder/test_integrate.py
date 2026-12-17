"""Run python3 -I -B shoulder/test_integrate.py. Only synthetic, in-memory poses.

No candidate is constructed from a real control in these unit tests. The
private browser check is a separate explicit invocation of check_interactive.py.
"""
from copy import deepcopy
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import integrate as build
import test_compare as fixtures
from integrate import src


def case():
    data = fixtures.fixture()
    for frame in data.frames:
        frame.update(trunkDeg=0., lumbarFlexDeg=0., kneeFlexDeg=0., patellaFlexDeg=0., pelvisPitchDeg=0.)
    fixtures.PinnedTRS.export(data, range(len(data.frames)))
    return data, build.neutral(data.frames)


def alternate(doc):
    """Noncommuting transforms on a toy frame, no anatomical meanings."""
    changed = deepcopy(doc)
    changed.update(kind="sensitivity", sourceCommit="1"*40, inputs={"toy": "2"*64},
                   assumptions=["Synthetic group-routing test."], balance="No physics in test.")
    f = changed["frames"][21]
    f.update(trunkDeg=3., lumbarFlexDeg=4.)
    for number, (path, _) in enumerate(build.GROUPS, 1):
        m = np.eye(4)
        m[:3, 3] = [number*.001, 0., 0.]
        # X-axis quarter turn exposes local vs world order on the toy side translations.
        m[1:3, 1:3] = [[0., -1.], [1., 0.]]
        key = f["delta"] if len(path) == 1 else f["delta"][path[0]]
        key[path[-1]] = m.T.ravel().tolist()
    return changed


class Interchange(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ref, cls.doc = case()
        cls.changed = alternate(cls.doc)

    def test_identity_is_an_independent_copy_and_all_keys_close(self):
        rows, counts = build.apply(self.ref, self.doc)
        self.assertEqual(rows, self.ref.frames)
        self.assertEqual(len(rows), 481)
        self.assertEqual(rows[240]["holdUntil"], 2.5)
        self.assertEqual(rows[0]["matrices"], rows[-1]["matrices"])
        self.assertFalse(any(n for group in counts.values() for n in group.values()))
        rows[0]["matrices"][42][0] = 4
        self.assertEqual(self.ref.frames[0]["matrices"][42][0], 1.)

    def test_noncommuting_world_order_each_side_each_group_no_double_trunk(self):
        rows, counts = build.apply(self.ref, self.changed)
        m = src.matrices([rows[21]["matrices"]])[0]
        np.testing.assert_array_equal(m[list(build.FROZEN)], self.ref.poses[21, build.FROZEN])
        self.assertEqual(len(build.FROZEN), 45)
        self.assertEqual(len(build.GROUPS), 18)
        self.assertEqual(build.SIDES["L"]["C"], (129,))
        self.assertEqual(build.SIDES["R"]["S"], (132,))
        for slot, (path, ids) in enumerate(build.GROUPS, 1):
            for j in ids:
                x, y, z = self.ref.poses[21, j, :3, 3]
                np.testing.assert_array_equal(m[j, :3, 3], [x+slot*.001, -z, y])
                np.testing.assert_array_equal(m[j, 1:3, 1:3], [[0, -1], [1, 0]])
        self.assertTrue(all(n == 1 for group in counts.values() for n in group.values()))
        self.assertEqual(rows[20], self.ref.frames[20])
        self.assertEqual(rows[21]["trunkDeg"], 3.)
        self.assertEqual(rows[21]["lumbarFlexDeg"], 4.)
        self.assertEqual(rows[240], self.ref.frames[240])

    def test_wrong_pins_or_missing_provenance_refused(self):
        for patch_ in ({"baseReplaySha256": "0"*64}, {"sourceCommit": "bad"},
                       {"kind": "approved"}, {"schema": "v2"}, {"inputs": {}},
                       {"inputs": {"toy": "x"}}, {"balance": ""}, {"assumptions": []}):
            with self.assertRaises(src.Unknown):
                build.shape(dict(self.doc, **patch_), self.ref.frames)
        with self.assertRaisesRegex(src.Unknown, "duplicate-json-key"):
            src.parse('{"frames": [], "frames": []}')

    def test_wrong_count_key_direction_depth_and_hold_refused(self):
        with self.assertRaisesRegex(src.Unknown, "481-keys"):
            build.shape(dict(self.doc, frames=self.doc["frames"][:-1]), self.ref.frames)
        for i, patch_ in [(20, {"t": .125}), (0, {"t": False}), (240, {"holdUntil": 2.4}),
                          (241, {"holdUntil": 2.5}), (21, {"phase": "ascent"}),
                          (21, {"pelvisDropMm": -1}), (20, {"trunkDeg": float("nan")})]:
            with self.subTest(key=i), self.assertRaisesRegex(src.Unknown, "key-phase-depth-or-hold"):
                frames = self.doc["frames"].copy()
                frames[i] = dict(frames[i], **patch_)
                build.shape(dict(self.doc, frames=frames), self.ref.frames)

    def test_missing_side_unknown_or_protected_slots_refused(self):
        for wrong in ("K", "R", "S", "legs", "sacrum", "pelvis", "L5"):
            doc = deepcopy(self.doc)
            d = doc["frames"][12]["delta"]
            if wrong in d:
                del d[wrong]
            elif wrong in d["L"]:
                del d["L"][wrong]
            else:
                d[wrong] = build.IDENTITY
            with self.assertRaisesRegex(src.Unknown, "missing-or-extra-group"):
                build.shape(doc, self.ref.frames)

    def test_bad_matrix_layout_reflection_scale_and_nonfinite_refused(self):
        for i, x in ((3, .1), (0, -1.), (5, 1.2), (13, True), (12, float("inf"))):
            doc = deepcopy(self.doc)
            doc["frames"][1]["delta"]["R"]["H"][i] = x
            with self.assertRaises(src.Unknown):
                build.transforms(doc, self.ref.frames)

    def test_open_cycle_false_neutral_and_pivot_only_refused(self):
        doc = deepcopy(self.doc)
        doc["frames"][-1]["delta"]["R"]["S"][12] = .01
        with self.assertRaisesRegex(src.Unknown, "open-cycle"):
            build.apply(self.ref, doc)
        with self.assertRaisesRegex(src.Unknown, "nonidentity-neutral"):
            build.apply(self.ref, dict(self.changed, kind="neutral"))
        doc = deepcopy(self.doc)
        doc["kind"] = "coupled"
        for side in ("L", "R"):
            doc["frames"][21]["delta"][side]["H"][12] = .01
        with self.assertRaisesRegex(src.Unknown, "missing-relative"):
            build.apply(self.ref, doc)

    def test_cli_bad_zip_and_wrong_payload_hash_do_not_write(self):
        with tempfile.TemporaryDirectory() as root:
            new = Path(root)/"new"
            result = subprocess.run([sys.executable, "-I", "-B", str(build.HERE/"integrate.py"),
                                     "neutral", __file__, str(new)], capture_output=True, timeout=20)
            self.assertEqual(result.returncode, 2)
            self.assertIn(b"zip-sha256", result.stderr)
            self.assertFalse(new.exists())
            with patch.object(build, "control", return_value=(b"", self.ref, {})):
                args = build.argparse.Namespace(out=new, command="build", control=None,
                                                payload=Path(__file__), sha256="0"*64, mode="B")
                with self.assertRaisesRegex(src.Unknown, "payload-sha256"):
                    build.build(args)
            self.assertFalse(new.exists())

    def test_private_existing_output_and_wrong_template(self):
        with self.assertRaises(src.Unknown):
            build.private(build.HERE/"do-not-write.zip")
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/"original"
            path.write_bytes(b"keep")
            with self.assertRaises(src.Unknown):
                build.private(path)
            self.assertEqual(path.read_bytes(), b"keep")
        with self.assertRaisesRegex(src.Unknown, "viewer-pin"):
            build.patch_viewer(b"other")

    def test_switch_uses_distinct_track_and_adjacent_equality_table(self):
        # Event adapter on invented arrays, separate from the real private browser run.
        js = r"""
const vm = require('node:vm'), fs = require('node:fs'), assert = require('node:assert/strict');
const code = fs.readFileSync(process.argv[1], 'utf8');
const base = {schema:'toy',floorY:0,meshes:[],frames:Array.from({length:481},(_,i)=>({
  t:i/120+(i>240 ? .5 : 0), holdUntil:i===240?2.5:undefined,
  phase:i>240?'ascent':'descent',trunkDeg:0, lumbarFlexDeg:0,
  matrices:Array.from({length:160},()=>[1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1])
}))};
function install(alt,kind) {
  const nodes = {};
  const document = {getElementById:id=>nodes[id]??={dataset:{kind},setAttribute(){}}};
  const window = {CT_REPLAY:alt};
  vm.runInNewContext(code,{document,window});
  let current,flags;
  window.installShoulder(base,(a,b)=>{current=a;flags=b;},()=>{});
  nodes['shoulder-other'].onclick();
  assert.strictEqual(current,alt.frames);
  assert.equal(flags[20][42],false);
  assert.equal(flags[21][42],false);
  assert.equal(flags[22][42],true);
  assert.equal(flags[20][72],true);
  nodes['shoulder-base'].onclick();
  assert.strictEqual(current,base.frames);
  assert.strictEqual(flags,null);
}
const example=structuredClone(base);
example.frames[21].matrices[42][12] = 1;
install(example,'sensitivity');
assert.throws(()=>install(example,'neutral'),/сравнения/);
example.frames[21].matrices[0][12] = 1;
assert.throws(()=>install(example,'sensitivity'),/сравнения/);
example.frames[21].matrices[0][12] = 0;
delete example.frames[240].holdUntil;
assert.throws(()=>install(example,'sensitivity'),/сравнения/);
"""
        subprocess.run(["node", "-e", js, str(build.HERE/"shoulder-switch.js")],
                       check=True, timeout=20)


if __name__ == "__main__":
    unittest.main()
