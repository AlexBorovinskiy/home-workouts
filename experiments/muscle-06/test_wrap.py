import unittest, numpy as np, synth_helpers as H, wrap_param as W, spine_param as S, ql_param as Q
from ql_param import BandInvalid

def centre(name):
    sx = -1 if name.endswith('_L') else 1
    return {'clavicle': [0.03, 0.33, 0.12 * sx], 'scapula': [-0.04, 0.28, 0.14 * sx], 'humerus': [0.0, 0.25, 0.19 * sx]}.get(name.split('_')[0], [0, 0, 0])

class T(unittest.TestCase):
    def test_straight_when_clear(self):
        p = W.wrap_path([0, 0, 0], [1, 0, 0], [0.5, 1, 0], 0.2)
        self.assertTrue(np.allclose(p[:, 1], 0))
    def test_wraps_and_never_penetrates(self):
        c, r = np.array([0.5, 0.0, 0]), 0.2
        p = W.wrap_path([0, 0.05, 0], [1, 0.05, 0], c, r, n=41)
        self.assertGreaterEqual(np.linalg.norm(p - c, axis=1).min(), r * (1 - 1e-9))
        self.assertTrue((p[:, 1] >= 0.05 - 1e-12).all())          # goes over the side the segment passed
        L = np.linalg.norm(np.diff(p, axis=0), axis=1).sum(); self.assertGreater(L, 1.0)
        self.assertTrue(np.allclose(p[0], [0, .05, 0]) and np.allclose(p[-1], [1, .05, 0]))
    def test_inside_rejected(self):
        with self.assertRaises(BandInvalid): W.wrap_path([0.5, 0, 0], [1, 0, 0], [0.5, 0, 0], 0.2)
    def test_wrapped_fan_on_articulated_track(self):
        b = H.named_binding(H.articulated_track(centre, rel_deg=3.0))
        for side in 'LR':
            sx = -1 if side == 'L' else 1; K = 3; P = {}
            def put(bone, reg, c, d):
                Wd = np.array(c, float) + np.linspace(-1, 1, K)[:, None] * np.array(d, float)
                P[S.key(bone, reg, side)] = np.array([b.local(S.slot_of(bone, side), p) for p in Wd])
            # horseshoe origin line around the head (anterior -> lateral -> posterior), insertion below laterally
            c_world = np.array([0.0, 0.29, 0.19 * sx]); r = 0.036   # all six fibres wrap at k0 (checked)
            th = np.linspace(0.15 * np.pi, 0.85 * np.pi, 6)
            for (bone, reg), a in zip(W.DELTOID['origins'], th):
                o = c_world + np.array([0.045 * np.cos(a), 0.03, 0.045 * np.sin(a) * sx - 0.01 * sx])
                tdir = np.array([-np.sin(a), 0, np.cos(a) * sx]) * 0.003
                put(bone, reg, o, tdir)
            put('humerus', 'deltoid_tuberosity', [0.0, 0.15, 0.21 * sx], [-0.006, 0, 0])
            sphere = (b.local(S.slot_of('humerus', side), c_world), r)
            R0 = b.M[0, b._slot(S.slot_of('humerus', side)), :3, :3]
            wdl = R0.T @ np.array([0, 0, sx], float)
            v, f = W.wrapped_fan(b, W.DELTOID['origins'], W.DELTOID['insertion'], side, P, sphere, wrap_dir_local=wdl)
            c = Q.mesh_checks(v, f); self.assertTrue(c['closed'] and c['finite'] and c['outward'], side)
            # wrapping is actually exercised: the mid-surface touches the sphere (distance == r somewhere)
            # mid-surface stays outside the sphere at every frame
            Cw = b.position(S.slot_of('humerus', side), sphere[0]); n = 15; R = 6
            mid = 0.5 * (v[:, :R * n] + v[:, R * n:])
            dist = np.linalg.norm(mid - Cw[:, None], axis=-1)
            self.assertGreaterEqual(dist.min(), r * (1 - 1e-6))
            self.assertLess(dist.min(), r * (1 + 1e-6))
    def test_prescribed_side_respected(self):
        c, r = np.array([0.0, 0, 0]), 0.1
        up = W.wrap_path([-0.3, 0.01, 0], [0.3, 0.01, 0], c, r, 31, np.array([0, 1.0, 0]))
        dn = W.wrap_path([-0.3, 0.01, 0], [0.3, 0.01, 0], c, r, 31, np.array([0, -1.0, 0]))
        self.assertTrue((up[:, 1] >= -1e-12).all()); self.assertTrue((dn[:, 1] <= 0.01 + 1e-12).all())
        self.assertGreater(up[15, 1], 0.09); self.assertLess(dn[15, 1], -0.09)
    def test_origin_inside_sphere_rejected(self):
        b = H.named_binding(H.articulated_track(centre))
        P = {S.key(bn, rg, 'R'): np.zeros((3, 3)) + b.local(S.slot_of(bn, 'R'), [0.0, 0.29, 0.19]) for bn, rg in W.DELTOID['origins']}
        P[S.key('humerus', 'deltoid_tuberosity', 'R')] = np.array([b.local('humerus_R', [0.01, 0.16 + 0.003 * k, 0.215]) for k in range(3)])
        with self.assertRaises(BandInvalid):
            W.wrapped_fan(b, W.DELTOID['origins'], W.DELTOID['insertion'], 'R', P, (b.local('humerus_R', [0.0, 0.29, 0.19]), 0.03))

if __name__ == '__main__':
    unittest.main()
