import unittest, numpy as np, synth_helpers as H, forearm_param as Fo, spine_param as S, ql_param as Q

# WORLD k0 (+X anterior, +Y up, +Z lateral*side): elbow at y=0, forearm hangs along -Y, supinated (radius lateral)
def centre(name):
    sx = -1 if name.endswith('_L') else 1; b = name.split('_')[0]
    return {'humerus': [0.0, 0.15, 0.19 * sx], 'radius': [0.005, -0.12, 0.205 * sx], 'ulna': [-0.005, -0.12, 0.18 * sx]}.get(b, [0, 0, 0])

def motion(pron_deg, flex_deg=20.0):
    """Elbow flexion for radius+ulna about the elbow axis, and pronation of the radius about the forearm axis
    (radial head -> distal ulna), both anterior-positive on both sides."""
    def extra(name, ph):
        b = name.split('_')[0]; sx = -1 if name.endswith('_L') else 1
        if b == 'ulna': return ([0, 0, 1.0], np.radians(flex_deg) * ph, [0.0, 0.0, 0.19 * sx])
        if b == 'radius':
            # pronation first (about the forearm axis at k0), expressed then through the elbow flexion
            a = np.array([0.0, -0.24, -0.02 * sx]); a /= np.linalg.norm(a)          # radial head (0,0,.205) -> distal ulna
            R1 = H.rot(a * (-sx), np.radians(pron_deg) * ph); p1 = np.array([0.0, 0.0, 0.205 * sx])
            R2 = H.rot([0, 0, 1.0], np.radians(flex_deg) * ph); p2 = np.array([0.0, 0.0, 0.19 * sx])
            R = R2 @ R1; t = R2 @ (p1 - R1 @ p1) + (p2 - R2 @ p2)
            # return as an equivalent single rotation about a pivot is not general; encode via axis-angle of R
            ang = np.arccos(np.clip((np.trace(R) - 1) / 2, -1, 1))
            if ang < 1e-12: return None
            ax = np.array([R[2, 1] - R[1, 2], R[0, 2] - R[2, 0], R[1, 0] - R[0, 1]]) / (2 * np.sin(ang))
            piv = np.linalg.lstsq(np.eye(3) - R, t, rcond=None)[0]             # point on the screw axis (rigid: t lies in its range)
            return (ax, ang, piv)
        return None
    return extra

PTS = {
    ('humerus', 'lateral_supracondylar'): ([-0.005, 0.07, 0.225], [0.003, 0, 0]), ('humerus', 'medial_epicondyle'): ([0.0, 0.005, 0.155], [0.003, 0, 0]),
    ('humerus', 'lateral_epicondyle_sup'): ([-0.005, 0.005, 0.226], [0.003, 0, 0]),
    ('radius', 'mid_lateral'): ([0.0, -0.12, 0.222], [0.003, 0, 0]), ('radius', 'styloid'): ([0.0, -0.245, 0.215], [0.003, 0, 0]),
    ('radius', 'lateral_mid'): ([0.01, -0.11, 0.218], [0.003, 0, 0]), ('radius', 'proximal_lateral'): ([0.006, -0.035, 0.224], [0.003, 0, 0]),
    ('radius', 'proximal_shaft'): ([0.0, -0.05, 0.218], [0, -0.012, 0]), ('radius', 'distal_anterior'): ([0.016, -0.225, 0.205], [0, -0.008, 0]),
}
for i, y in zip('abc', (-0.03, -0.045, -0.06)): PTS[('ulna', f'supinator_crest_{i}')] = ([-0.012, y, 0.19], [0, 0, 0.002])
for i, y in zip('abc', (-0.215, -0.225, -0.235)): PTS[('ulna', f'distal_anterior_{i}')] = ([0.012, y, 0.18], [0, 0, 0.002])

def patches(b, side):
    sx = -1 if side == 'L' else 1; P = {}
    for (bone, reg), (c, d) in PTS.items():
        c = np.array(c) * [1, 1, sx]; d = np.array(d) * [1, 1, sx]; W = c + np.linspace(-1, 1, 3)[:, None] * d
        P[S.key(bone, reg, side)] = np.array([b.local(S.slot_of(bone, side), q) for q in W])
    return P

def radius_cyl(b, side, r=0.007):
    sx = -1 if side == 'L' else 1; rs = S.slot_of('radius', side); R0 = b.M[0, b._slot(rs), :3, :3]
    a = np.array([0.0, -0.24, 0.0]); a /= np.linalg.norm(a)
    return dict(centre=b.local(rs, [0.005, -0.12, 0.205 * sx]), axis=R0.T @ a, radius=r,
                anterior=R0.T @ np.array([1.0, 0, 0]), posterior_lateral=R0.T @ (np.array([-1.0, 0, 0.6 * sx]) / np.hypot(1, 0.6)))

class T(unittest.TestCase):
    PRON = 70.0
    @classmethod
    def setUpClass(cls):
        cls.b = H.named_binding(H.articulated_track(centre, rel_deg=1.0, extra=motion(cls.PRON)))
        cls.out = {s: Fo.build_forearm(cls.b, patches(cls.b, s), s, radius_cyl(cls.b, s)) for s in 'LR'}
    def test_keys(self):
        for s in 'LR': self.assertEqual(sorted(patches(self.b, s), key=str), Fo.required_keys(s))
    def test_built(self):
        for s, (o, bad) in self.out.items(): self.assertEqual(bad, [], s); self.assertEqual(len(o), 5)
    def test_closed(self):
        for s, (o, _) in self.out.items():
            for n, (v, f) in o.items():
                c = Q.mesh_checks(v, f); self.assertTrue(c['closed'] and c['finite'] and c['outward'], (s, n))
    def test_pronation_moves_radius_about_ulna(self):
        # synthetic control: radius rotates relative to ulna (unlike C, where it is fixed)
        for s in 'LR':
            rs, us = self.b._slot(S.slot_of('radius', s)), self.b._slot(S.slot_of('ulna', s))
            Rrel = [np.linalg.inv(self.b.M[t, us]) @ self.b.M[t, rs] for t in (0, 135)]
            ang = np.degrees(np.arccos(np.clip((np.trace((np.linalg.inv(Rrel[0]) @ Rrel[1])[:3, :3]) - 1) / 2, -1, 1)))
            self.assertGreater(ang, 50, s)
    def test_pronator_quadratus_wraps_in_pronation(self):
        for s, (o, _) in self.out.items():
            rs = S.slot_of('radius', s); cyl = radius_cyl(self.b, s)
            C = self.b.position(rs, cyl['centre']); A_ = np.einsum('tij,j->ti', self.b.M[:, self.b._slot(rs), :3, :3], cyl['axis'])
            v, f = o['pronator_quadratus']; h = v.shape[1] // 2; mid = 0.5 * (v[:, :h] + v[:, h:])
            rad = np.linalg.norm(np.cross(mid - C[:, None], A_[:, None]), axis=-1)
            self.assertGreaterEqual(rad.min(), cyl['radius'] * (1 - 1e-6), s)
    def test_without_cylinder_reported(self):
        o, bad = Fo.build_forearm(self.b, patches(self.b, 'R'), 'R')
        self.assertEqual(sorted(x.split(' ')[0] for x in bad), ['pronator_quadratus', 'supinator.humeral', 'supinator.ulnar'])


class T_C_like(T):
    """C-like motion: radius fixed relative to ulna (Lead #8154652940)."""
    PRON = 0.0
    def test_pronation_moves_radius_about_ulna(self):
        for s in 'LR':
            rs, us = self.b._slot(S.slot_of('radius', s)), self.b._slot(S.slot_of('ulna', s))
            rel = [np.linalg.inv(self.b.M[t, us]) @ self.b.M[t, rs] for t in range(0, 271, 27)]
            self.assertLess(max(np.abs(r[:3, :3] - rel[0][:3, :3]).max() for r in rel), 0.05, s)   # only the 1 deg jitter

if __name__ == '__main__':
    unittest.main()
