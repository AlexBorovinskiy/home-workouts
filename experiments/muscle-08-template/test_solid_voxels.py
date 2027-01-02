"""Controls for solid_voxels (QA #8305600678 fixture classes, built independently): closed cube with grid-aligned
vertices, all 4 cap-diagonal combinations x cyclic face re-indexings x reversed face order x 3 dyadic spacings;
rotated (non grid-aligned) cube; closed tetrahedra; near-degenerate sliver. Oracle: analytic inside test, surface
voxels excluded."""
import itertools, unittest, numpy as np, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'muscle-07')); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from solid_remesh import solid_voxels


def cube(diag_top, diag_bot, lo=(0, 0, 0), hi=(1, 1, 1)):
    x0, y0, z0 = lo; x1, y1, z1 = hi
    V = np.array([[x0, y0, z0], [x1, y0, z0], [x1, y1, z0], [x0, y1, z0], [x0, y0, z1], [x1, y0, z1], [x1, y1, z1], [x0, y1, z1]], float)
    bot = [[0, 2, 1], [0, 3, 2]] if diag_bot else [[0, 3, 1], [1, 3, 2]]
    top = [[4, 5, 6], [4, 6, 7]] if diag_top else [[4, 5, 7], [5, 6, 7]]
    F = np.array(bot + top + [[0, 1, 5], [0, 5, 4], [2, 3, 7], [2, 7, 6], [1, 2, 6], [1, 6, 5], [0, 4, 7], [0, 7, 3]]); return V, F


def oracle_check(M, lo, h, inside, surf_tol):
    idx = np.argwhere(np.ones(M.shape, bool)); P = lo + idx * h; ins, surf = inside(P, surf_tol)
    Mv = M[tuple(idx.T)]; return int((ins & ~surf & ~Mv).sum()), int((~ins & ~surf & Mv).sum()), int((ins & ~surf).sum())


class TestSolid(unittest.TestCase):
    def test_cube_fixtures(self):
        miss = false = tot = 0; unk = 0; n = 0
        for dt, db in itertools.product((0, 1), (0, 1)):
            V, F = cube(dt, db)
            for h in (0.25, 0.125, 0.0625):
                for shift in range(3):
                    for rev in (False, True):
                        FF = np.roll(F, shift, axis=1); FF = FF[::-1] if rev else FF
                        M, lo = solid_voxels(V, FF, h); unk += solid_voxels.last_n_unknown
                        box = lambda P, t: (np.all((P >= -t) & (P <= 1 + t), 1), np.any(np.abs(P) <= t, 1) | np.any(np.abs(P - 1) <= t, 1))
                        a, b, c = oracle_check(M, lo, h, box, 1e-9); miss += a; false += b; tot += c; n += 1
        self.assertEqual((miss, false, unk), (0, 0, 0), f'{n} fixtures, {tot} interior voxels')

    def test_rotated_cube(self):
        rng = np.random.default_rng(3); V, F = cube(1, 0); miss = false = 0
        for _ in range(6):
            q, _r = np.linalg.qr(rng.normal(size=(3, 3))); q *= np.sign(np.linalg.det(q)); W = (V - 0.5) @ q.T + 0.5 + rng.random(3) * 0.01
            M, lo = solid_voxels(W, F, 0.05)
            def inside(P, t): L = (P - 0.5 - 0 * q[0]) @ q; L = (P - (W.mean(0))) @ q; return np.all(np.abs(L) <= 0.5 + t, 1), np.any(np.abs(np.abs(L) - 0.5) <= t, 1)
            a, b, c = oracle_check(M, lo, 0.05, inside, 1e-9); miss += a; false += b
            self.assertEqual(solid_voxels.last_n_unknown, 0)
        self.assertEqual((miss, false), (0, 0))

    def test_tetrahedra_and_sliver(self):
        for V in (np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]], float), np.array([[0, 0, 0], [1, 0, 0], [0.5, 1, 0], [0.5, 0.5, 1e-3]], float)):
            F = np.array([[0, 2, 1], [0, 1, 3], [1, 2, 3], [0, 3, 2]])
            for h in (0.1, 0.05):
                M, lo = solid_voxels(V, F, h)
                A = np.c_[V[1:] - V[0]].T; Ai = np.linalg.inv(A)
                def inside(P, t): B = (P - V[0]) @ Ai.T; l = np.c_[1 - B.sum(1), B]; return np.all(l >= -t, 1), np.any(np.abs(l) <= t, 1)
                a, b, c = oracle_check(M, lo, h, inside, 1e-9); self.assertEqual((a, b), (0, 0))


if __name__ == '__main__':
    unittest.main()
