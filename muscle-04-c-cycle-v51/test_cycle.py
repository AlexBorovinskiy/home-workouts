"""Synthetic controls for measurement, clock, and delivery. No private files or solver calls."""
from types import SimpleNamespace
import unittest

import numpy as np

from cycle_io import CONTRACT, HEADS, ci, same_input, sha, signature
from archive_cycle import compress, encode_sequence
from capture_cycle import script
from containment_cycle import components, envelops
from geometry_cycle import Enclosure, classify, self_screen, volume
from local_cycle import sample
from motion_cycle import steps
from neighbours5 import Mesh
from neighbours_cycle import candidates, crossings
from read_cycle import Cycle, bit_equal, restore
from stars_cycle import star, topology
from timeline import BISECTIONS, HOLD, MATCH, PRESET, at, base, extras, interval_rows, refine, transitions

CLOCK = [(i/77, None) if i < 154 else (2., 2.5) if i == 154 else (2.5+(i-154)/77, None)
         for i in range(309)]


class Clock(unittest.TestCase):
    def setUp(self):
        self.grid = base(CLOCK)
        self.by_id = {s.id: s for s in self.grid}

    def test_count_and_order(self):
        self.assertEqual(len(self.grid), 695)
        self.assertEqual(len({s.time for s in self.grid}), len(self.grid))
        self.assertEqual([s.index for s in self.grid if s.kind == "key"], list(range(309)))
        self.assertTrue((set(PRESET) | set(MATCH)) <= set(self.by_id))

    def test_hold_is_not_interpolated(self):
        self.assertEqual([s.time for s in self.grid if s.kind == "hold"], list(HOLD))
        self.assertEqual(self.by_id["h5"].alpha, 0)
        self.assertEqual(self.by_id["m154"].time, (2.5+CLOCK[155][0])/2)
        self.assertEqual([g[0].id for g in interval_rows(self.grid)[153:155]], ["k153", "h5"])

    def test_extra_brackets_match_both_switches(self):
        def active(s):
            t = self.by_id[s].time
            return (CLOCK[41][0] <= t < CLOCK[182][0], CLOCK[46][0] <= t <= CLOCK[250][0])
        chosen = transitions(self.grid, active)
        self.assertEqual(chosen, [40, 45, 181, 250])
        self.assertEqual(len(extras(CLOCK, self.grid, chosen+[120, 153, 154])), 24)

    def test_preregistered_ties(self):
        grid = self.grid
        for i in range(BISECTIONS):
            new, rec = refine(CLOCK, grid, lambda a, b, k: .1, HEADS, i)
            self.assertEqual(len(new), 2)
            self.assertEqual(rec["up_"+HEADS[1]][0], "h5")
            self.assertEqual(rec["down_"+HEADS[1]][0], "k000")
            grid += new
        self.assertEqual(len({p.time for p in grid}), 695+16)

    def test_reject_invalid_interval(self):
        with self.assertRaises(ValueError):
            at(CLOCK, 20, CLOCK[21][0], "bad")
        with self.assertRaises(ValueError):
            base(CLOCK[:-1])

    def test_capture_guards(self):
        for enabled in (True, False):
            code = script(enabled)
            self.assertIn("data.bodies.map(", code)
            self.assertIn("JSON.parse(process.argv[1])", code)
            self.assertNotIn("WITH_EXTRAS", code)

    def test_read_clock(self):
        x = Cycle.__new__(Cycle)
        x.poses = {s.id: dict(s.__dict__, source="interpolated-pose" if s.alpha else "python-key")
                   for s in self.grid}
        x.keys = [s.id for s in self.grid if s.kind == "key"]
        x.check_clock()
        x.poses["m154"]["alpha"] = .01
        with self.assertRaisesRegex(ValueError, "alpha"):
            x.check_clock()


def step(va, vb, xa, xb, dt=1.):
    a, b = dict(time=1., id="left"), dict(time=1.+dt, id="right")
    return steps(a, b, HEADS[0], *[np.array(s, float)*.001 for s in (va, vb, xa, xb)],
                 np.array([True, False]), np.array([False, True]))


class Increment(unittest.TestCase):
    def test_tibia_frame_is_column_major(self):
        rot = np.array([[0., -1., 0.], [1., 0., 0.], [0., 0., 1.]])
        t = np.eye(4)
        t[:3, :3], t[:3, 3] = rot, [1., 2., 3.]
        k = HEADS[0]
        x, y = np.array([[2., 4., 7.]]), np.array([[2., 5., 7.]])
        pose = {"body_to_world": {"tibia": t.ravel(order="F").tolist()}}
        states = dict(C={k: SimpleNamespace(V=x)}, F64={k: SimpleNamespace(V=y)})
        study = SimpleNamespace(poses={"s": pose}, states={"s": states})
        raw, final, delta = sample(study, "s", k)
        np.testing.assert_array_equal(raw, [[2000., -1000., 4000.]])
        np.testing.assert_array_equal(delta, [[1000., 0., 0.]])
        np.testing.assert_array_equal(raw+delta, final)

    def test_common_vertex(self):
        u = [[0, 0, 0], [0, 0, 0]]
        item = step(u, [[3, 4, 0], [0, 0, 0]], u, [[3, 4, 0], [1, 0, 0]])
        self.assertEqual(item["peak_raw_mm"], item["peak_final_mm"])
        self.assertEqual(item["peak_change_mm"], 1.)
        self.assertEqual(item["peak_change_id"], 1)
        self.assertEqual(item["peak_final_id"], 0)
        self.assertEqual(item["entered"], item["left_mask"])

    def test_identity_for_pure_translation(self):
        a = [[0, 2, -1], [2, 3, 4]]
        b = [[1, 1, 1], [3, 2, 6]]
        self.assertEqual(step(a, b, a, b)["peak_change_mm"], 0.)

    def test_reverse_delta(self):
        a, b = [[0, 0, 0]]*2, [[1, 2, 3]]*2
        self.assertEqual(step(a, b, b, a)["peak_change_mm"], step(b, a, a, b)["peak_change_mm"])
        with self.assertRaisesRegex(ValueError, "positive-time"):
            step(a, b, b, a, dt=0.)


def triangle(coords, cap=(False, False, False)):
    ids = np.array([[0, 1, 0], [1, 1, 1], [2, 1, 2]], dtype="<i4")
    xyz = np.asarray(coords, dtype="<f8")
    return ci.Surface("x", "s", ids, np.array([[0, 1, 2]], dtype="<i4"),
                      np.zeros(3, bool), np.array(cap), np.ones(3, bool), xyz, xyz.copy())


T = [[0, 0, 0], [1, 0, 0], [0, 1, 0]]
CROSS = [[.25, .25, -.5], [.25, .25, .5], [.25, 1, 0]]


class Geometry(unittest.TestCase):
    def test_component_bounds_do_not_join_disjoint_objects(self):
        p = np.vstack([np.zeros(3), np.eye(3)])
        f = np.array([[0, 2, 1], [0, 1, 3], [0, 3, 2], [1, 2, 3]])
        obj = Mesh(np.vstack((p, p+10)), np.vstack((f, f+4)))
        parts = components(obj)
        self.assertEqual([len(x[1]) for x in parts], [4, 4])
        self.assertTrue(envelops(p.min(0), p.max(0), p.min(0), p.max(0)))
        self.assertFalse(envelops(p.min(0), p.max(0), p.min(0), p.max(0)+.01))

    def test_stars_and_double_winding(self):
        t = 2*np.pi*np.arange(5)/5
        p = np.column_stack([np.cos(t), np.sin(t), np.zeros_like(t)])
        vertices = np.vstack(([0, 0, .5], [0, 0, -.5], p))
        for advance in (1, 2):
            f = []
            for j in range(5):
                a, b = j+2, (j+advance) % 5+2
                f.extend([[0, a, b], [1, b, a]])
            mesh = Mesh(vertices, np.asarray(f))
            self.assertEqual(topology(mesh.F, 7), (4, 5))
            self.assertEqual(dict(star(mesh)["not_once"]).get(0, 1), advance)

    def test_link_fails_open_boundary(self):
        with self.assertRaisesRegex(ValueError, "star-link"):
            topology(np.asarray([[0, 1, 2]]), 3)

    def test_inclusive_seam(self):
        a = triangle(T, [True, True, False])
        b = triangle([[0, 0, 0], [1, 0, 0], [0, 0, 1]], [True, True, False])
        self.assertEqual(classify(a, b)["groups"], {"fixed": 1})
        self.assertEqual(classify(a, b)["strict_count"], 0)
        self.assertEqual(classify(triangle(T), b)["groups"], {"mixed": 1})

    def test_seam_is_not_any_terminal_contact(self):
        a, b = triangle(T, [True, True, True]), triangle(CROSS)
        self.assertEqual(classify(a, b)["groups"], {"other_cap": 1})
        self.assertEqual(classify(triangle(T), b)["positive_nonterminal"], 1)

    def test_coplanar_and_point(self):
        x = classify(triangle(T), triangle(T))
        self.assertEqual(x["counts"]["coplanar_area"], 1)
        self.assertEqual(x["area_mm2"], 500000.)
        y = classify(triangle(T), triangle([[0, 0, 0], [-1, 0, 0], [0, -1, 0]]))
        self.assertEqual(y["point_or_degenerate"], {"outside": 1})
        self.assertEqual(y["positive_nonterminal"], 0)

    def test_self_no_shared_indices(self):
        a = triangle(T)
        self.assertEqual(self_screen(a)["count"], 0)
        b = SimpleNamespace(V=np.vstack([a.V, CROSS]), F=np.array([[0, 1, 2], [3, 4, 5]]),
                            ids=np.vstack([a.ids]*2), junction=np.ones(6, bool), cap=np.zeros(6, bool))
        self.assertEqual(self_screen(b)["count"], 1)
        b.F[1, 0] = 0
        self.assertEqual(self_screen(b)["count"], 0)

    def test_projection_never_removes_interior(self):
        rng = np.random.default_rng(20261219)
        f = np.array([[0, 1, 2], [0, 3, 1], [1, 3, 2], [2, 3, 0]])
        for cell in (.15, .5, 1.):
            for _ in range(10):
                v = rng.normal(size=(4, 3))*5
                interior = rng.dirichlet(np.ones(4), 250) @ v
                p = np.vstack([interior, v, v[f].mean(1), [100., 500., -200.]])
                keep = Enclosure(v, f, cell).candidates(p)
                np.testing.assert_array_equal(keep, np.arange(len(p)-1))

    def test_matching_mesh_index_preservation(self):
        a = triangle(T)
        b = Mesh(np.vstack([np.array(CROSS)+8, CROSS]), np.array([[0, 1, 2], [3, 4, 5]]))
        subset = candidates(b, a.V.min(0), a.V.max(0))
        np.testing.assert_array_equal(subset, [1])
        self.assertEqual(crossings(a, b, subset)["pairs"][0][:2], [0, 1])

    def test_volume_orientation_and_translation(self):
        v = np.vstack([np.zeros(3), np.eye(3)])*10
        t = v[np.array([[0, 2, 1], [0, 1, 3], [0, 3, 2], [1, 2, 3]])]
        self.assertAlmostEqual(volume(t+np.array([3., -3000., 4.])), 1/6)
        self.assertAlmostEqual(volume(t[:, ::-1]), -1/6)


class Transport(unittest.TestCase):
    def test_xor_long_and_signed_zero(self):
        for dtype in ("<f8", "<f4", "<i4", "?"):
            a = np.random.default_rng(70).normal(size=(751, 13, 3)).astype(dtype)
            a[0], a[1], a[2] = 0., -0., 0.
            x, spec = encode_sequence(dict(enumerate(a)))
            b = restore(x, spec["shape"], spec["dtype"])
            self.assertTrue(all(bit_equal(u, b[spec["index"][n]]) for n, u in enumerate(a)))
            self.assertEqual(spec["index"][0], spec["index"][2])
            if np.issubdtype(a.dtype, np.floating):
                self.assertNotEqual(spec["index"][0], spec["index"][1])

    def test_external_receipt_before_decode(self):
        with self.assertRaisesRegex(ValueError, "external-receipt"):
            Cycle(b"invalid", "wrong")

    def test_deterministic_zip(self):
        files = {"x": b"test", "z": b"second"}
        a = compress(files, {"contract": CONTRACT})
        self.assertEqual(a, compress(dict(reversed(list(files.items()))), {"contract": CONTRACT}))

    def test_whole_input_identity(self):
        a = triangle(T)
        row = dict.fromkeys(ci.NAMES, a)
        p = dict(profile=[0], body_to_world={"one": [1.]})
        other = dict(p, time=1., id="test")
        self.assertEqual(signature(p, row), signature(other, row))
        changed = dict(p, body_to_world={"one": [2.]})
        self.assertNotEqual(signature(p, row), signature(changed, row))
        with self.assertRaisesRegex(ValueError, "aliased-pose"):
            same_input(p, row, changed, row)
        b = triangle(T)
        b.V[0, 0] = -0.
        with self.assertRaisesRegex(ValueError, "aliased-V"):
            same_input(p, row, p, dict.fromkeys(ci.NAMES, b))

    def test_format_guards(self):
        with self.assertRaisesRegex(ValueError, "lane-shape"):
            restore(np.zeros((1, 2, 2), np.uint8), [2, 3], "<f4")
        with self.assertRaisesRegex(ValueError, "dtype"):
            restore(np.zeros((1, 2, 2), np.uint8), [2, 3], "object")


if __name__ == "__main__":
    unittest.main()
