"""Run python3 -B muscle-01/ta-distal/test_parent_guard.py -v

#8009040837. Pinned public identities only. All poses and local probes synthetic.
No source geometry, squat frames, registry edits, contacts or new TMT motion.
"""
from dataclasses import replace
import json
import sys
import unittest
from unittest.mock import Mock, patch

import numpy as np

from parent_guard import Face, Parent, ROOT, probe

sys.path.insert(0, str(ROOT))
from build import evaluate

MC, MT1 = "R.MC", "R.MT1"


def exchange(table):
    return {MC: table[MT1], MT1: table[MC]}


def world(x=0.0):
    # Quarter turn about Z, then a world X translation in metres.
    return (0, 1, 0, 0, -1, 0, 0, 0, 0, 0, 1, 0, x, 0, 0, 1)


class DistalParents(unittest.TestCase):
    def setUp(self):
        bones = json.loads((ROOT / "bindings/right.json").read_bytes())["bones"]
        self.masks = json.loads((ROOT / "ta-distal/candidates.json").read_bytes())["bones"]
        self.faces, self.parents = {}, {}
        same = world()
        for role, name in ((MC, "medial_cuneiform"), (MT1, "metatarsal_1")):
            patch = role + ".medial"
            # Deterministic membership tokens only, never used for XYZ.
            index = self.masks[name]["faceIds"][patch][0]
            self.faces[role] = Face(name, bones[name]["mesh"], bones[name]["positionsF32LESha256"],
                                    patch, index)
            self.parents[role] = Parent("R", name, same)

    def test_identical_poses_and_distinct_owners(self):
        self.assertIs(self.parents[MC].world, self.parents[MT1].world)
        status, result = probe(self.faces, self.parents, evaluate)
        self.assertEqual(status, dict(candidate="UNKNOWN", binding=False, release=False, force=False))
        fixture = json.loads((ROOT / "registry.synthetic.json").read_bytes())
        x, y, z = fixture["points"]["foot1"]["xyz"]
        for key in (MC, MT1):
            self.assertTrue(np.array_equal(result[key], [-y, x, z]))

        for faces, parents in ((self.faces, exchange(self.parents)),
                               (exchange(self.faces), self.parents),
                               (exchange(self.faces), exchange(self.parents))):
            self.refused(faces, parents, "bone / pose parent")

    def refused(self, faces, parents, message):
        route = Mock(wraps=evaluate)
        with self.assertRaisesRegex(ValueError, message):
            probe(faces, parents, route)
        route.assert_not_called()

    def test_partial_substitutions(self):
        self.refused(self.faces, {MC: self.parents[MC]}, "right TA roles")
        for role, other in ((MC, MT1), (MT1, MC)):
            a, b = self.faces[role], self.faces[other]
            left = replace(self.parents[role], side="L")
            self.refused(self.faces, {**self.parents, role: left}, "bone / pose parent")
            transposed = tuple(np.asarray(world(.005)).reshape(4, 4).T.ravel())
            bad = replace(self.parents[role], world=transposed)
            self.refused(self.faces, {**self.parents, role: bad}, "column-major world pose")
            # In range on this mesh but outside the selected review mask.
            wrong = self.masks[a.bone]["faceIds"][role + ".TMT1"][0]
            for field, value, reason in (
                    ("mesh", b.mesh, "mesh identity"), ("mesh_sha256", b.mesh_sha256, "mesh identity"),
                    ("patch", b.patch, "original review face"), ("face", b.face, "original review face"),
                    ("face", wrong, "original review face"), ("face", True, "original review face")):
                with self.subTest(role=role, field=field):
                    self.refused({**self.faces, role: replace(a, **{field: value})}, self.parents, reason)
            for alias in ("forefoot", "calcn_r", self.parents[other].bone):
                self.refused(self.faces, {**self.parents, role: Parent("R", alias, world())}, "bone / pose parent")

    def test_source_pins(self):
        # Identical JSON semantics, different bytes. No files are rewritten.
        read = type(ROOT).read_bytes
        for name in ("right.json", "candidates.json", "registry.synthetic.json"):
            def changed(path):
                return read(path) + (b" " if path.name == name else b"")

            with self.subTest(source=name), patch.object(type(ROOT), "read_bytes", changed):
                self.refused(self.faces, self.parents, "source blob")

    def test_isolated_parent_response(self):
        _, baseline = probe(self.faces, self.parents, evaluate)
        for moving, fixed in ((MC, MT1), (MT1, MC)):
            with self.subTest(moving=moving):
                inputs = {**self.parents, moving: replace(self.parents[moving], world=world(.005))}
                _, moved = probe(self.faces, inputs, evaluate)
                expected = baseline[moving].copy()
                expected[0] += .005
                self.assertTrue(np.array_equal(moved[moving], expected))
                self.assertEqual(moved[fixed].tobytes(), baseline[fixed].tobytes())

                # A wiring error under correct labels is invisible at equal poses.
                # Exchange only the payloads, retaining each declared owner.
                def miswired(table):
                    wrong = {key: replace(table[key], world=p.world) for key, p in exchange(table).items()}
                    return probe(self.faces, wrong, evaluate)[1]

                same = miswired(self.parents)
                bad = miswired(inputs)
                for key in (moving, fixed):
                    self.assertTrue(np.array_equal(same[key], baseline[key]))
                    self.assertFalse(np.array_equal(bad[key], moved[key]))
                self.assertTrue(np.array_equal(bad[moving], baseline[moving]))
                self.assertTrue(np.array_equal(bad[fixed], expected))


if __name__ == "__main__":
    unittest.main()
