"""Permutation invariance of _pair_hits verdicts (QA #8290034016, near-plane family)."""
import itertools, unittest, numpy as np, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import real_bones as RB


class TestPermutation(unittest.TestCase):
    def test_near_plane_all_permutations(self):
        rng = np.random.default_rng(7); changed = 0; n = 0
        for scale in (1e-3, 1e-2, 1e-1, 1.0):
            for asp in (1, 4, 16, 64):
                T = np.array([[0, 0, 0], [scale, 0, 0], [0, scale / asp, 0]], float)
                for off in np.linspace(-1e-8, 1e-8, 31) * scale:
                    c = T.mean(0); o = c + [0, 0, off]; d = np.array([0, 0, -scale])
                    res = []
                    for p in itertools.permutations(range(3)):
                        h = RB._pair_hits(o[None], d[None], T[list(p)][None])
                        res.append((bool(np.asarray(h)[0]), bool(RB._pair_hits.last_boundary[0]), bool(RB._pair_hits.last_coplanar[0])))
                    n += 1; changed += len(set(res)) > 1
        self.assertEqual(changed, 0, f'{changed}/{n} cases change verdict under vertex permutation')


if __name__ == '__main__':
    unittest.main()
