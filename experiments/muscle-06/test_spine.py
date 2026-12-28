import unittest, numpy as np, adapter_iface as A, slots_group1 as G, spine_param as S, ql_param as Q

import synth_helpers as H

def wild_binding(seed=7):
    # independent random per-bone motion (harsh): used to show the checker rejects twisted segments
    names = [f's{i:03d}' for i in range(A.N_SLOTS)]
    for k, i in G.SLOTS.items(): names[i] = k
    return A.Binding(A.synthetic_track(seed, amp=0.07), names)

def _centre(name):
    sx = -1 if name.endswith('_L') else 1
    if name in LEVEL_Y: return np.array([-0.03, LEVEL_Y[name], 0.0])
    if name.startswith('rib'): n = int(name[3:].split('_')[0]); return np.array([-0.02, LEVEL_Y[f'T{n}'] - 0.01, 0.06 * sx])
    if name.startswith('hip'): return np.array([-0.03, 0.02, 0.07 * sx])
    return np.zeros(3)

def binding(seed=7):
    return H.named_binding(H.articulated_track(_centre, seed=seed))

LEVEL_Y = {'sacrum': 0.0, **{f'L{i}': 0.18 - 0.03 * i for i in range(1, 6)}, **{f'T{i}': 0.18 + 0.03 * (13 - i) for i in range(1, 13)}}
REGION = {'spinous': (-0.045, 0.004), 'lamina': (-0.03, 0.012), 'mamillary': (-0.024, 0.02), 'accessory': (-0.018, 0.03),
          'tp': (-0.006, 0.045), 'MLF': (-0.01, 0.052), 'raphe': (-0.03, 0.095), 'dorsal': (-0.045, 0.015),
          'psis': (-0.05, 0.035), 'crest': (-0.03, 0.075), 'crest_lateral': (-0.01, 0.11), 'angle': (-0.04, 0.06), 'lateral': (-0.015, 0.1)}
HIP_Y = {'psis': 0.0, 'crest': 0.03, 'crest_lateral': 0.04}

def synth_patches(side, K=3, b=None):
    """Synthetic patches laid out coherently in WORLD at frame 0 (column along +Y, every polyline runs along
    +Z*side, across the fibres), then converted to local frames. Tests only."""
    b = b or binding(); sx = -1 if side == 'L' else 1; P = {}
    for k in S.required_keys(side):
        bone, reg = k[0], k[1]
        x, z = REGION[reg]
        if bone in S.VERT: y = LEVEL_Y[bone]
        elif bone.startswith('hip'): y = HIP_Y[reg]
        else: n = int(bone[3:].split('_')[0]); y = LEVEL_Y[f'T{n}'] - 0.01
        c = np.array([x, y, z * sx]); W = c + np.linspace(-1, 1, K)[:, None] * np.array([0, 0, 0.004 * sx])
        P[k] = np.array([b.local(S.slot_of(bone, side), p) for p in W])
    return P

class T(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.b = binding(); cls.out = {s: S.build_group(cls.b, synth_patches(s, b=cls.b), s) for s in ('L', 'R')}
    def test_all_built(self):
        n = len(S.multifidus_specs()) + len(S.erector_specs()) + len(S.tlf_specs())
        for s, (o, miss) in self.out.items(): self.assertEqual(miss, [], s); self.assertEqual(len(o), n)
    def test_wild_motion_twists_are_rejected_not_kept(self):
        b = wild_binding(); o, miss = S.build_group(b, synth_patches('L', b=b), 'L')
        n = len(S.multifidus_specs()) + len(S.erector_specs()) + len(S.tlf_specs())
        self.assertEqual(len(o) + len(miss), n)
        self.assertTrue(miss and all('INVALID' in m for m in miss))
    def test_closed_outward_finite(self):
        for s, (o, _) in self.out.items():
            for name, (v, f) in o.items():
                c = Q.mesh_checks(v, f); self.assertTrue(c['closed'] and c['finite'] and c['outward'], (s, name))
    def test_waypoints_follow_own_bone(self):
        sp = next(x for x in S.erector_specs() if x['name'] == 'longissimus.thoracic.T8')
        P = synth_patches('R', b=self.b); v, f = self.out['R'][0]['longissimus.thoracic.T8']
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
        P = synth_patches('L', b=self.b); del P[S.key('L3', 'lamina', 'L')]
        o, miss = S.build_group(self.b, P, 'L'); self.assertIn('multifidus.deep.L3->L1', miss)
    def test_layer_order(self):
        P = synth_patches('R', b=self.b)
        for i, r in enumerate(['psoas', 'tp_lower', 'MLF']): P[S.key('L3', r, 'R')] = np.array([[0.01 * i, 0, 0.04]] * 3)
        self.assertEqual(S.layer_order(self.b, P, 'R', 'L3', ['psoas', 'tp_lower', 'MLF']), [])
        self.assertTrue(S.layer_order(self.b, P, 'R', 'L3', ['MLF', 'tp_lower', 'psoas']))
    def test_reversed_waypoint_rejected(self):
        P = synth_patches('R', b=self.b); k = S.key('L1', 'spinous', 'R'); P[k] = P[k][::-1].copy()
        o, miss = S.build_group(self.b, P, 'R')
        self.assertTrue(any(m.startswith('multifidus.deep.L3->L1 INVALID') for m in miss))
    def test_keys_side_explicit_for_midline(self):
        for k in S.required_keys('R'):
            if k[0] in S.VERT: self.assertEqual(len(k), 3); self.assertEqual(k[2], 'R')
            else: self.assertTrue(k[0].endswith('_R'))

if __name__ == '__main__':
    unittest.main()
