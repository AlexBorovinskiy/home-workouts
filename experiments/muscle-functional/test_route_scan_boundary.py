"""Strict interior regression for issue #3, QA #7878898963.

Run python3 -IB test_route_scan_boundary.py -v for the corrected scanner.
Use --audit on either version to print both independent open-box comparisons.
Only the optional --tibia probe needs the pinned data_sym inputs. All routes
are synthetic, including the ones constructed on the scanner's tibia surface.
"""
from collections import Counter
from itertools import permutations, product
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
from scipy.spatial.transform import Rotation


V = np.array(list(product((0., 1.), repeat=3)))
F = np.array([[0, 2, 3], [0, 3, 1], [4, 5, 7], [4, 7, 6], [0, 1, 5], [0, 5, 4],
              [2, 6, 7], [2, 7, 3], [0, 4, 6], [0, 6, 2], [1, 3, 7], [1, 7, 5]])
S = 1 / 16
sys.path.insert(0, str(Path(__file__).resolve().parent))


def load_scanner():
    """Provide import-time mesh hashes and frame metadata to the actual scanner."""
    meshes = ['tibia', 'fibula', 'talus', 'calcaneus', 'cuboid', 'navicular']
    meshes += [part + '_cuneiform' for part in ('medial', 'intermediate', 'lateral')]
    meshes += [part + str(i) for part in ('metatarsal_', 'phalange_foot_') for i in range(1, 6)]
    joint = dict(sides=dict(r=dict(centerM=[0, 0, 0], axis=[1, 0, 0])))
    track = dict(meshKeys=[], symmetricFrame=dict(transform=np.eye(4).ravel().tolist()))
    with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, ANKLE_DATA=tmp):
        for mesh in meshes:
            np.save(Path(tmp, mesh + '_r.npy'), (S * V[F]).reshape(-1, 3).astype('<f4'))
        for name, data in [('ct-knee', joint), ('ct-hip', joint), ('axial-track', track),
                           ('atlas-data', {}), ('plantar', {})]:
            Path(tmp, name + '.json').write_text(json.dumps(data))
        import route_scan
        return route_scan


if __name__ == '__main__' and sys.argv[1:] == ['--tibia']:
    import route_scan as rs
else:
    rs = load_scanner()


def open_box(a, b, side):
    """Clip the parameter interval against three strict slabs, independently of the triangles."""
    left, right = 0., 1.
    for x, dx in zip(a, b - a):
        if dx == 0:
            if not 0 < x < side:
                return 0.
        else:
            lo, hi = sorted((-x / dx, (side - x) / dx))
            left, right = max(lo, left), min(hi, right)
    return max(0., right - left) * np.linalg.norm(b - a)


def qa_grid(z, check_reports=False):
    rotations = [r for p in permutations(np.eye(3)) for signs in product((-1, 1), repeat=3)
                 if np.linalg.det(r := np.array(p) * signs) > 0]
    shift = np.array([.25, -.125, .0625])
    counts = Counter()
    footprints = ((.125, .625), (-.25, 1.25))
    for side, axis, end, bounds in product((1/32, 1/16, 1/8), range(3), (0, 1), footprints):
        classes = set()
        for r in rotations:
            vertices = side * V @ r.T + shift
            triangles = vertices[F]
            for offset in (0., -1/4096, 1/4096):
                points = np.empty((2, 3))
                points[:, axis] = end * side + (2 * end - 1) * offset
                points[:, (axis + 1) % 3] = side * np.array(bounds)
                points[:, (axis + 2) % 3] = side * z
                expected = open_box(*points, side)
                a, b = points @ r.T + shift
                x, _ = rs.hits_on_segment(a, b, triangles)
                value = rs.interior_length(a, b, x, triangles)
                if check_reports:
                    item = scan((a, b), vertices)
                    assert item['occupancy_status'] == ('complete' if offset else 'unknown')
                    assert abs(item['interior_known_mm'] - 1000 * expected) < 1e-10
                    assert (item['interior_total_mm'] is None) == (offset == 0)
                if offset:
                    ok = value is not None and abs(value - expected) < 1e-14
                    counts[('inside' if offset < 0 else 'outside') if ok else 'bad_control'] += 1
                else:
                    assert expected == 0
                    state = 'unknown' if value is None else 'zero' if value == 0 else 'positive'
                    counts[state] += 1
                    if state == 'positive' and not len(x):
                        counts['positive_without_hits'] += 1
                    classes.add(state)
        if len(classes) > 1:
            counts['rotation_dependent'] += 1
    return counts


def tibia_probe():
    """Synthetic chords on 15 triangles, with independent displaced solid-angle controls."""
    assert rs.HASH['tibia'] == 'cd6de060469c62fd8e71b2f5a04a543f43a6f2bb9a2c3af929a96e0d2bee2d4d'
    vertices, _, faces = rs.surf('tibia', 'r')
    assert len(faces) == 153136 and rs.closed_mesh(faces)
    triangles = vertices[faces]
    r = Rotation.from_quat([2., 3., 5., 7.]).as_matrix()
    poses = [(np.eye(3), np.zeros(3)), (r, np.array([.25, -.125, .0625]))]
    counts = Counter()
    # Nine evenly spaced indices plus three large and three thin triangles.
    for index in (*range(0, 9 * 17015, 17015), 2435, 108798, 119067, 119105, 120718, 124009):
        face = triangles[index]
        points = np.array([[.25, .25, .5], [.5, .25, .25]]) @ face
        normal = np.cross(face[1] - face[0], face[2] - face[0])
        normal /= np.linalg.norm(normal)
        for offset in (0., -.00002, .00002):
            chord = points + offset * normal
            if offset:
                # Check both endpoints and midpoint. No intervening intersections are allowed.
                inside = int(offset < 0)
                for p in (*chord, chord.mean(axis=0)):
                    assert abs(abs(rs.winding(p, triangles)) - inside) < 1e-8
            for matrix, shift in poses:
                t = (vertices @ matrix.T + shift)[faces]
                a, b = chord @ matrix.T + shift
                hits, _ = rs.hits_on_segment(a, b, t)
                value = rs.interior_length(a, b, hits, t)
                if offset:
                    assert not len(hits) and value is not None
                    assert abs(value - inside * np.linalg.norm(b - a)) < 1e-12
                    counts['inside' if inside else 'outside'] += 1
                else:
                    counts['unknown' if value is None else 'zero' if value == 0 else 'positive'] += 1
    print('tibia', dict(counts))


def scan(points, vertices=S * V, faces=F, transform=np.eye(4), declared=None):
    path = {str(i): dict(body='tibia', xyz=p) for i, p in enumerate(points)}
    if declared is not None:
        path['0']['declared_contact'] = declared
    reg = rs.mtu.load_registry(dict(points=path, muscles={'m': dict(path=list(path))}))
    frame = dict(t=0., bones_right={'tibia': transform.T.ravel()})
    meshes = {'tibia': (vertices, None, faces)}
    return rs.scan(reg, [frame], ['m'], meshes, 'keys')[0]['muscles']['m']


class Boundary(unittest.TestCase):
    def test_exact_qa_grids(self):
        self.assertTrue(rs.closed_mesh(F))
        for z in (.3125, .375):
            with self.subTest(z=z):
                self.assertEqual(qa_grid(z, check_reports=True), Counter(inside=864, outside=864, unknown=864))

    def test_surface_origins_and_small_offsets(self):
        self.assertIsNone(rs.inside_robust(np.zeros(3, dtype=int), V[F].astype(int)))
        for p in ([0, .25, .75], [0, .5, .5], [0, 1, .5], [0, 0, 0]):
            self.assertIsNone(rs.inside_robust(S * np.array(p), S * V[F]))
        for d in (1e-12, 1e-10, 1e-8):
            for sign in (-1, 1):
                self.assertIs(rs.inside_robust(np.array([sign * d, .25 * S, .75 * S]), S * V[F]),
                              sign > 0)

    def test_thin_rotated_triangles(self):
        # A determinant divided by a tiny area can lose an exact surface point.
        rng = np.random.default_rng(42)
        for h in (1., .1, .01, .001, 1e-4, 1e-6, 1e-8):
            v = V @ np.array([[1., 0, 0], [.625, h, 0], [0, 0, 1.]]) / 8
            for _ in range(500):
                rot = Rotation.random(random_state=rng).as_matrix()
                vertices = v @ rot.T + rng.uniform(-.1, .1, 3)
                faces = rng.permuted(rng.permutation(F), axis=1)
                triangles = vertices[faces]
                bottom = np.flatnonzero(np.isin(faces, [0, 2, 4, 6]).all(axis=1))
                face = triangles[rng.choice(bottom)]
                a, b = np.array([[.25, .25, .5], [.5, .25, .25]]) @ face
                hits, _ = rs.hits_on_segment(a, b, triangles)
                self.assertIsNone(rs.inside_robust((a + b) / 2, triangles))
                self.assertIsNone(rs.interior_length(a, b, hits, triangles))

    def test_terminal_declarations_do_not_clear_a_surface_run(self):
        pts = S * np.array([[0, .125, .3125], [0, .625, .3125]])
        spec = dict(meshes={'tibia': dict(faces=[0, 1], mesh_sha256=rs.HASH['tibia'])})
        for declaration in (None, dict(meshes={}), spec):
            result = scan(pts, declared=declaration)
            self.assertEqual(result['undeclared_crossings'], [])
            self.assertEqual(result['excluded_declared_contact'], [])
            self.assertEqual(result['occupancy_status'], 'unknown')
            self.assertEqual(result['classified_pairs'], 0)
            self.assertEqual(result['interior_known_mm'], 0.)
            self.assertEqual(result['interior_unknown_entries'], 1)
            self.assertIsNone(result['interior_total_mm'])
        spec['meshes']['tibia']['faces'] = [0.75]
        with self.assertRaises(rs.mtu.RegistryError):
            scan(pts, declared=spec)

    def test_terminal_exclusion_keeps_unknown_surface(self):
        # A transverse event on face 4 is 0.625 mm from the origin. The
        # coplanar interval following the event is independent of its exclusion.
        pts = S * np.array([[0, -.01, .3125], [0, .625, .3125]])
        for face, radius, excluded in ((4, 1., True), (5, 1., False), (4, .5, False)):
            spec = dict(meshes={'tibia': dict(faces=[face], mesh_sha256=rs.HASH['tibia'])},
                        radius_mm=radius)
            item = scan(pts, declared=spec)
            self.assertEqual(bool(item['excluded_declared_contact']), excluded)
            self.assertEqual(bool(item['undeclared_crossings']), not excluded)
            self.assertEqual(item['occupancy_status'], 'unknown')
            self.assertIsNone(item['interior_total_mm'])

    def test_mixed_polyline_keeps_known_segments_in_both_orders(self):
        pts = S * np.array([[0, .125, .3125], [0, .625, .3125],
                           [.5, .625, .3125], [.75, .625, .3125]])
        for path in (pts, pts[::-1]):
            result = scan(path)
            self.assertEqual(result['occupancy_status'], 'partial')
            self.assertEqual(result['classified_pairs'], 2)
            self.assertEqual(result['interior_unknown_entries'], 1)
            self.assertAlmostEqual(result['interior_known_mm'], 1000 * S * .75)
            self.assertIsNone(result['interior_total_mm'])

    def test_external_terminal_touch_and_known_zero_plus_unknown(self):
        pts = S * np.array([[-.25, .125, .3125], [0, .125, .3125], [0, .625, .3125]])
        touch = scan(pts[:2])
        self.assertEqual(touch['occupancy_status'], 'complete')
        self.assertEqual(touch['interior_total_mm'], 0.)
        mixed = scan(pts)
        self.assertEqual(mixed['classified_pairs'], 1)
        self.assertEqual(mixed['occupancy_status'], 'partial')
        self.assertEqual(mixed['interior_known_mm'], 0.)
        self.assertIsNone(mixed['interior_total_mm'])

    def test_concave_shared_rim(self):
        # Extrude an L. At y=1 the segment lies on the rim for x<1 and
        # strictly inside for 1<x<2, with no gap between the two intervals.
        base = [[0, 0], [2, 0], [2, 2], [1, 2], [1, 1], [0, 1]]
        vertices = S * np.array([[x, y, z] for z in (0, 1) for x, y in base])
        caps = np.array([[0, 1, 4], [0, 4, 5], [1, 2, 4], [2, 3, 4]])
        sides = [[i, (i+1) % 6, i+6] for i in range(6)]
        sides += [[(i+1) % 6, (i+1) % 6 + 6, i+6] for i in range(6)]
        faces = np.vstack([caps[:, ::-1], caps + 6, sides])
        self.assertTrue(rs.closed_mesh(faces))
        rng = np.random.default_rng(42)
        for i in range(600):
            transform = np.eye(4)
            transform[:3, :3] = Rotation.random(random_state=rng).as_matrix()
            transform[:3, 3] = rng.uniform(-1., 1., 3)
            for start in (-.125, .125, .999):
                pts = S * np.array([[start, 1., .3125], [2.25, 1., .3125]])
                ordered = rng.permuted(rng.permutation(faces), axis=1)
                item = scan(pts[::-1] if i % 2 else pts, vertices, ordered, transform)
                self.assertEqual(item['occupancy_status'], 'partial')
                self.assertAlmostEqual(item['interior_known_mm'], 1000 * S, delta=1e-9)
                self.assertIsNone(item['interior_total_mm'])

    def test_rotated_permuted_boxes(self):
        # A clipped tip is too short for the midpoint of the whole segment to land on it.
        surface = [([0, .125, z], [0, .875, z]) for z in (.3125, 0)]
        surface += [([0, -.25, z], [0, 1.25, z]) for z in (.3125, 0)]
        surface += [([0, -1, z], [0, .01, z]) for z in (.3125, 0)]
        surface += [([0, a, a], [0, b, b]) for a, b in ((.125, .875), (-.25, 1.25), (-1, .01))]
        surface += [([0, -.25, -.2], [0, 1.25, .7])]
        controls = [([-1, .5, .5], [2, .5, .5]), ([-1, -1, -1], [2, 2, 2]),
                    ([-.25, .25, .5], [1.25, .25, .5])]
        controls += [([d, -.25, .3125], [d, 1.25, .3125]) for d in (-1e-8, 1e-8)]
        # One segment, two components of a single closed mesh. It runs along the
        # first cube and crosses one side length of the second, even in reverse.
        mixed = [([0, start, .3125], [0, 3.25, .3125]) for start in (-.25, .999)]
        both = S * np.vstack((V, V + [-.5, 2, 0]))
        both_faces = np.vstack((F, F + len(V)))
        self.assertTrue(rs.closed_mesh(both_faces))
        rng = np.random.default_rng(20261220)
        for i in range(300):
            transform = np.eye(4)
            transform[:3, :3] = Rotation.random(random_state=rng).as_matrix()
            transform[:3, 3] = rng.uniform(-.45, .45, 3)
            for segment in surface + mixed + controls:
                points = S * np.array(segment)
                if i % 2:
                    points = points[::-1]
                vertices, faces = (both, both_faces) if segment in mixed else (S * V, F)
                # Shuffle face order and each triangle's vertices independently.
                faces = rng.permuted(rng.permutation(faces), axis=1)
                item = scan(points, vertices, faces, transform)
                expected = S if segment in mixed else open_box(*points, S)
                status = 'unknown' if segment in surface else 'partial' if segment in mixed else 'complete'
                with self.subTest(iteration=i, segment=segment):
                    self.assertEqual(item['occupancy_status'], status)
                    self.assertAlmostEqual(item['interior_known_mm'], expected * 1000, delta=1e-9)
                    if status == 'complete':
                        self.assertAlmostEqual(item['interior_total_mm'], expected * 1000, delta=1e-9)
                    else:
                        self.assertEqual(item['interior_unknown_entries'], 1)
                        self.assertIsNone(item['interior_total_mm'])


if __name__ == '__main__':
    if sys.argv[1:] == ['--tibia']:
        tibia_probe()
    elif sys.argv[1:] == ['--audit']:
        for z in (.3125, .375):
            print(z, dict(qa_grid(z)))
    else:
        unittest.main()
