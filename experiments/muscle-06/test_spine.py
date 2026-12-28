import unittest, numpy as np, adapter_iface as A, slots_group1 as G, spine_param as S, ql_param as Q

def binding(seed=7):
    names = [f's{i:03d}' for i in range(A.N_SLOTS)]
    for k, i in G.SLOTS.items(): names[i] = k
    return A.Binding(A.synthetic_track(seed), names)

def synth_patches(side, K=3):
    """Synthetic local polylines for every key the specs need (tests only)."""
    sx = -1 if side == 'L' else 1; rng = np.random.default_rng(11 if side == 'L' else 12); P = {}
    for k in S.required_keys(side):
        c = rng.uniform(-0.03, 0.03, 3); c[2] = abs(c[2]) * sx + 0.01 * sx
        P[k] = c + np.linspace(-0.5, 0.5, K)[:, None] * np.array([0, 0.006, 0.002])
    return P

class T(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.b = binding(); cls.out = {s: S.build_group(cls.b, synth_patches(s), s) for s in ('L', 'R')}
    def test_all_built(self):
        n = len(S.multifidus_specs()) + len(S.erector_specs()) + len(S.tlf_specs())
        for s, (o, miss) in self.out.items(): self.assertEqual(miss, []); self.assertEqual(len(o), n)
    def test_closed_outward_finite(self):
        for s, (o, _) in self.out.items():
            for name, (v, f) in o.items():
                c = Q.mesh_checks(v, f); self.assertTrue(c['closed'] and c['finite'] and c['outward'], (s, name))
    def test_waypoints_follow_own_bone(self):
        sp = next(x for x in S.erector_specs() if x['name'] == 'longissimus.thoracic.T8')
        P = synth_patches('R'); v, f = self.out['R'][0]['longissimus.thoracic.T8']
        K = 3; Rr = (len(sp['path']) - 1) * (6 - 1) + 1
        for wi, (bone, reg) in enumerate(sp['path']):
            row = wi * 5
            mid = 0.5 * (v[:, row * K + 1] + v[:, Rr * K + row * K + 1])
            exp = self.b.position(S.slot_of(bone, 'R'), P[S.key(bone, reg, 'R')][1])
            self.assertLess(np.abs(mid - exp).max(), 1e-12, (bone, reg))
    def test_spinalis_has_no_lumbar_attachment(self):
        for sp in S.erector_specs():
            if sp['name'].startswith('spinalis'):
                self.assertTrue(all(b in S.THORACIC for b, _ in sp['path']), sp['name'])
    def test_lumbar_and_thoracic_separate(self):
        parts = {sp['name']: sp['part'] for sp in S.erector_specs()}
        self.assertTrue(any(p == 'lumbar' for p in parts.values()) and any(p == 'thoracic' for p in parts.values()))
        for sp in S.erector_specs():
            if sp['part'] == 'lumbar': self.assertEqual(len(sp['path']), 2)   # own iliac connection, no aponeurosis via
    def test_multifidus_spans_vary(self):
        spans = {sp.get('span') for sp in S.multifidus_specs() if 'span' in sp}
        self.assertGreaterEqual(len(spans), 2)
        self.assertTrue(any(sp['layer'] == 'deep' for sp in S.multifidus_specs()))
    def test_tlf_layers_share_raphe(self):
        post, mid = S.tlf_specs()
        self.assertEqual([b for _, b in post['rows']], [b for _, b in mid['rows']])
        self.assertNotIn('anterior', ' '.join(sp['name'] for sp in S.tlf_specs()))
    def test_missing_reported(self):
        P = synth_patches('L'); del P[S.key('L3', 'lamina', 'L')]
        o, miss = S.build_group(self.b, P, 'L'); self.assertIn('multifidus.deep.L3->L1', miss)
    def test_layer_order(self):
        P = synth_patches('R')
        for i, r in enumerate(['psoas', 'tp_lower', 'MLF']): P[S.key('L3', r, 'R')] = np.array([[0.01 * i, 0, 0.04]] * 3)
        self.assertEqual(S.layer_order(self.b, P, 'R', 'L3', ['psoas', 'tp_lower', 'MLF']), [])
        self.assertTrue(S.layer_order(self.b, P, 'R', 'L3', ['MLF', 'tp_lower', 'psoas']))
    def test_keys_side_explicit_for_midline(self):
        for k in S.required_keys('R'):
            if k[0] in S.VERT: self.assertEqual(len(k), 3); self.assertEqual(k[2], 'R')
            else: self.assertTrue(k[0].endswith('_R'))

if __name__ == '__main__':
    unittest.main()
