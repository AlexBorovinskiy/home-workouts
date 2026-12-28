import unittest, numpy as np, synth_helpers as H, arm_param as Ar, spine_param as S, ql_param as Q

# WORLD k0 layout of a hanging right arm (+X anterior, +Y up, +Z lateral*side); elbow at y=0.0
def centre(name):
    sx = -1 if name.endswith('_L') else 1; b = name.split('_')[0]
    return {'scapula': [-0.04, 0.30, 0.13 * sx], 'humerus': [0.0, 0.15, 0.19 * sx], 'radius': [0.01, -0.12, 0.2 * sx],
            'ulna': [-0.01, -0.12, 0.19 * sx]}.get(b, [0, 0, 0])

def elbow(flex_deg):
    def extra(name, ph):
        if name.split('_')[0] in ('radius', 'ulna'):
            sx = -1 if name.endswith('_L') else 1
            # flexion moves the forearm anteriorly (+X) on both sides: rotation about +Z for L and R alike
            # (mirroring the layout in Z does not change the sense of an X-Y rotation)
            return ([0, 0, 1.0], np.radians(flex_deg) * ph, [0.0, 0.0, 0.19 * sx])
        return None
    return extra

def elbow_cylinder(b, side, r=0.014):
    sx = -1 if side == 'L' else 1; hs = S.slot_of('humerus', side); R0 = b.M[0, b._slot(hs), :3, :3]
    return dict(centre=b.local(hs, [0.0, 0.0, 0.19 * sx]), axis=R0.T @ np.array([0, 0, 1.0]), radius=r,
                anterior=R0.T @ np.array([1.0, 0, 0]), posterior=R0.T @ np.array([-1.0, 0, 0]))

PTS = {   # region -> (centre, direction of the K points)
    ('scapula', 'supraglenoid'): ([0.0, 0.33, 0.165], [0, 0, 0.002]), ('scapula', 'coracoid_tip'): ([0.04, 0.32, 0.16], [0, 0, 0.002]),
    ('scapula', 'infraglenoid'): ([-0.012, 0.27, 0.17], [0, 0, 0.002]),
    ('humerus', 'groove_top'): ([0.03, 0.29, 0.205], [0, 0, 0.002]), ('humerus', 'groove_bottom'): ([0.03, 0.2, 0.2], [0, 0, 0.002]),
    ('humerus', 'anterior_mid'): ([0.035, 0.15, 0.19], [0, 0, 0.002]), ('humerus', 'medial_mid'): ([0.015, 0.16, 0.175], [0, 0, 0.002]),
    ('humerus', 'lateral_epicondyle'): ([-0.005, 0.005, 0.225], [0, 0, 0.002]),
    ('radius', 'tuberosity'): ([0.015, -0.04, 0.2], [0, 0, 0.002]), ('ulna', 'olecranon'): ([-0.03, -0.01, 0.19], [0, 0, 0.002]),
    ('ulna', 'olecranon_lateral'): ([-0.022, -0.03, 0.205], [0, 0, 0.002]), ('ulna', 'tuberosity_coronoid'): ([0.012, -0.03, 0.19], [0, 0, 0.006]),
}
for i, y, z in zip('abcd', (0.10, 0.085, 0.07, 0.055), (0.184, 0.188, 0.192, 0.196)): PTS[('humerus', f'anterior_distal_{i}')] = ([0.02, y, z], [0, 0, 0.001])
for i, y in zip('abc', (0.25, 0.22, 0.19)): PTS[('humerus', f'posterior_upper_{i}')] = ([-0.02, y, 0.2], [0, 0, 0.002])
for i, y, z in zip('abcd', (0.12, 0.10, 0.08, 0.06), (0.185, 0.188, 0.191, 0.194)): PTS[('humerus', f'posterior_lower_{i}')] = ([-0.02, y, z], [0, 0, 0.001])

def patches(b, side):
    sx = -1 if side == 'L' else 1; P = {}
    for (bone, reg), (c, d) in PTS.items():
        c = np.array(c) * np.array([1, 1, sx]); d = np.array(d) * np.array([1, 1, sx])
        K = 3
        W = c + np.linspace(-1, 1, K)[:, None] * d
        P[S.key(bone, reg, side)] = np.array([b.local(S.slot_of(bone, side), q) for q in W])
    return P

class T(unittest.TestCase):
    FLEX = 90.0
    @classmethod
    def setUpClass(cls):
        cls.b = H.named_binding(H.articulated_track(centre, rel_deg=2.0, extra=elbow(cls.FLEX)))
        cls.out = {s: Ar.build_arm(cls.b, patches(cls.b, s), s, elbow_cylinder(cls.b, s)) for s in 'LR'}
    def test_keys_covered(self):
        for s in 'LR': self.assertEqual(sorted(patches(self.b, s), key=str), Ar.required_keys(s))
    def test_built(self):
        for s, (o, bad) in self.out.items():
            self.assertEqual(bad, [], s); self.assertEqual(len(o), len(Ar.BANDS) + len(Ar.FANS) + len(Ar.ELBOW_WRAPPED))
    def test_closed(self):
        for s, (o, _) in self.out.items():
            for n, (v, f) in o.items():
                c = Q.mesh_checks(v, f); self.assertTrue(c['closed'] and c['finite'] and c['outward'], (s, n))
    def test_elbow_flexion_changes_spans(self):
        # biceps origin->insertion distance shortens with flexion, triceps long head lengthens (geometry only)
        P = patches(self.b, 'R')
        def span(a, bkey):
            pa = self.b.position(S.slot_of(a[0], 'R'), P[S.key(*a, 'R')].mean(0)); pb = self.b.position(S.slot_of(bkey[0], 'R'), P[S.key(*bkey, 'R')].mean(0))
            return np.linalg.norm(pb - pa, axis=1)
        bi = span(('scapula', 'supraglenoid'), ('radius', 'tuberosity')); tr = span(('scapula', 'infraglenoid'), ('ulna', 'olecranon'))
        k = 135; self.assertLess(bi[k], bi[0]); self.assertGreater(tr[k], tr[0])
    def test_without_cylinder_reported(self):
        o, bad = Ar.build_arm(self.b, patches(self.b, 'R'), 'R')
        self.assertTrue(all(any(b.startswith(sp['name']) for b in bad) for sp in Ar.ELBOW_WRAPPED))
    def test_straight_fan_cuts_through_elbow(self):
        # the reason for the cylinder: posterior muscles wrap the elbow in flexion; the triceps medial head as a
        # straight fan passes through the elbow at 90 deg
        import fan_param as Fp
        sp = next(x for x in Ar.ELBOW_WRAPPED if x['name'] == 'triceps.medial_head')
        for s in 'LR':
            v, f = Fp.fan(self.b, sp['origins'], sp['insertion'], s, patches(self.b, s))
            hs = S.slot_of('humerus', s); cyl = elbow_cylinder(self.b, s)
            C = self.b.position(hs, cyl['centre']); A_ = np.einsum('tij,j->ti', self.b.M[:, self.b._slot(hs), :3, :3], cyl['axis'])
            h = v.shape[1] // 2; mid = 0.5 * (v[:, :h] + v[:, h:])
            self.assertLess(np.linalg.norm(np.cross(mid - C[:, None], A_[:, None]), axis=-1).min(), cyl['radius'], s)
    def test_forearm_flexes_anteriorly_both_sides(self):
        for s in 'LR':
            sx = -1 if s == 'L' else 1
            p = self.b.position(S.slot_of('radius', s), self.b.local(S.slot_of('radius', s), [0.0, -0.2, 0.2 * sx]))
            self.assertGreater(p[135, 0] - p[0, 0], 0.05, s)
    def test_wrapped_paths_contact_cylinder(self):
        # at 90 deg the anterior (brachialis) or posterior (triceps) side touches the elbow cylinder on both sides
        for s, (o, _) in self.out.items():
            hs = S.slot_of('humerus', s); cyl = elbow_cylinder(self.b, s)
            C = self.b.position(hs, cyl['centre']); A_ = np.einsum('tij,j->ti', self.b.M[:, self.b._slot(hs), :3, :3], cyl['axis'])
            touch = []
            for n in [sp['name'] for sp in Ar.ELBOW_WRAPPED]:
                v, f = o[n]; h = v.shape[1] // 2; mid = 0.5 * (v[:, :h] + v[:, h:])
                rad = np.linalg.norm(np.cross(mid - C[:, None], A_[:, None]), axis=-1)
                self.assertGreaterEqual(rad.min(), cyl['radius'] * (1 - 1e-6), (s, n))
                touch.append(rad.min() < cyl['radius'] * (1 + 1e-6))
            self.assertTrue(any(touch), s)
    def test_slots(self):
        self.assertEqual([S.slot_of(x, 'L') for x in ('radius', 'ulna')], ['radius_L', 'ulna_L'])
        import slots_group1 as G
        self.assertEqual((G.SLOTS['radius_L'], G.SLOTS['ulna_L'], G.SLOTS['radius_R'], G.SLOTS['ulna_R']), (43, 44, 73, 74))

if __name__ == '__main__':
    unittest.main()
