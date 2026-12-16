"""Small engineering controls. Only the identity tests use pinned metadata."""
import io
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

import numpy as np
from scipy.spatial.transform import Rotation

from . import audit, player, surfaces


class Controls(unittest.TestCase):
    def test_hash_before_zip(self):
        with TemporaryDirectory() as tmp:
            z = Path(tmp, 'broken.zip')
            z.write_bytes(b'wrong')
            with self.assertRaisesRegex(ValueError, 'SHA-256'):
                audit.audit('c07s', z, None, None, False)

    def test_mesh_substitutions(self):
        raw = audit.blob('3b8ebf3f0bc864300eb6eed2d1e644ac2e5d598c',
                         'frontal-chain-c05/squat-r5-frontal-c05.zip')
        with ZipFile(io.BytesIO(raw)) as z:
            meshes = audit.replay(z)[0]['meshes']
        for i, key, value in [(42, 'mirrorZ', False), (132, 'group', 'arm'),
                              (131, 'geometry', meshes[132]['geometry']),
                              (130, 'id', meshes[132]['id'])]:
            with self.subTest(i=i, key=key), self.assertRaises(ValueError):
                copy = meshes.copy()
                copy[i] = dict(copy[i], **{key: value})
                audit.check_ids(copy)

    def test_cancel_common_world_motion(self):
        a = np.tile(np.eye(4), (2, 1, 1))
        a[1, :3, :3] = Rotation.from_euler('y', 30, degrees=True).as_matrix()
        a[1, :3, 3] = [1., 2., 3.]
        b = a.copy()
        b[1, :3, :3] @= Rotation.from_euler('z', 90, degrees=True).as_matrix()
        np.testing.assert_allclose(audit.angle(a, a), 0., atol=1e-10)
        np.testing.assert_allclose(audit.angle(a, b), [0., 90.], atol=1e-10)

    def test_projection_is_not_3d_displacement(self):
        eye = np.array(player.VIEWS['front'])
        points = np.array([[0., 0., 0.], eye/3])
        self.assertLess(player.projected_separation('front', eye, 400, points), 1e-9)
        self.assertGreater(player.projected_separation('side', player.VIEWS['side'], 400, points), 10.)

    def test_interior_intersection_and_gap(self):
        def triangle(points):
            return surfaces.model((np.array(points, float), np.array([[0, 1, 2]], np.int32)), np.eye(4))
        a = triangle([[0, 0, 0], [1, 0, 0], [0, 1, 0]])
        b = triangle([[.2, .2, -.1], [.2, .2, .1], [.4, .2, .1]])
        c = triangle([[.2, .2, .003], [.2, .4, .003], [.4, .2, .003]])
        self.assertTrue(surfaces.intersect(a, b))
        self.assertEqual(surfaces.gap(a, b), 0.)
        self.assertFalse(surfaces.intersect(a, c))
        self.assertAlmostEqual(surfaces.gap(a, c), 3., places=8)


if __name__ == '__main__':
    unittest.main()
