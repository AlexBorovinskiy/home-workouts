import unittest, numpy as np, adapter_iface as A, slots_group1 as G, ql_param as Q

FRAMES = [0, 113, 120, 135, 150, 157, 270]

def synth_binding():
    tr = A.synthetic_track(5, amp=0.07)
    names = [f's{i:03d}' for i in range(A.N_SLOTS)]
    for k, i in G.SLOTS.items(): names[i] = k
    return A.Binding(tr, names)

_B = None
def synth_patches(side, binding=None):
    """Synthetic patches laid out coherently in WORLD at frame 0 (all polylines run the same way, +Z*side),
    then converted to each bone's local frame. Tests only; real patches come from Lead/Nord masks."""
    global _B
    b = binding or (_B := _B or synth_binding())
    sx = -1 if side == 'L' else 1; K = 4
    line = lambda c, half: np.array(c, float) + np.linspace(-1, 1, K)[:, None] * np.array([0, 0, half * sx])
    W = {(f'hip_{side}', 'crest'): line([0, 0.00, 0.08 * sx], 0.015),
         (f'rib12_{side}', 'rib'): line([0, 0.14, 0.075 * sx], 0.015)}
    for n, L in enumerate(('L4', 'L3', 'L2')):
        y = 0.06 + 0.022 * n
        W[(L, 'lower', side)] = line([0.000, y - 0.004, 0.05 * sx], 0.004)
        W[(L, 'upper', side)] = line([0.000, y + 0.004, 0.05 * sx], 0.004)
        W[(L, 'MLF', side)] = line([-0.008, y, 0.058 * sx], 0.003)
        W[(L, 'psoas', side)] = line([0.010, y, 0.035 * sx], 0.003)
    bone = lambda k: k[0] if k[0] in ('L1', 'L2', 'L3', 'L4', 'L5') else k[0]
    return {k: np.array([b.local(bone(k), p) for p in v]) for k, v in W.items()}

class T(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reg = Q.load_lead(); cls.b = synth_binding()
        global _B; _B = cls.b
        cls.res = {s: Q.build_ql(cls.b, synth_patches(s), s, cls.reg) for s in ('L', 'R')}
        cls.res = {s: (r[0], r[1] + list(r[2])) for s, r in cls.res.items()}
    def test_lead_registry_matches_slots(self):
        for k, v in self.reg['slots'].items(): self.assertEqual(G.SLOTS[k], v, k)
        self.assertEqual(self.reg['frames'], FRAMES)
    def test_three_families_seven_bands_per_side(self):
        for s, (bands, missing) in self.res.items():
            self.assertEqual(missing, []); self.assertEqual(len(bands), 7)
            fam = {n.split('_')[0] for n in bands}
            self.assertEqual(fam, {'iliocostal', 'iliolumbar', 'lumbocostal'})
    def test_families_have_different_bony_ends(self):
        for s in ('L', 'R'):
            ends = {k: {(ba, ra), (bb, rb)} for k, ba, ra, bb, rb in Q.ql_bands(self.reg, s)}
            ic = ends['iliocostal']
            for k, e in ends.items():
                if k != 'iliocostal': self.assertNotEqual(e, ic, k)
            self.assertNotEqual(ends['iliolumbar_L3'], ends['lumbocostal_L3'])
    def test_closed_finite_outward(self):
        for s, (bands, _) in self.res.items():
            for name, (v, f) in bands.items():
                c = Q.mesh_checks(v, f)
                self.assertTrue(c['closed'] and c['finite'] and c['outward'], (s, name))
                self.assertEqual(v.shape[0], A.T_SAMPLES)
    def test_ends_follow_own_bone(self):
        bands, _ = self.res['R']; v, f = bands['lumbocostal_L3']; ns, K = 12, 4
        P = synth_patches('R')
        mid0 = 0.5 * (v[:, 1] + v[:, ns * K + 1])
        self.assertLess(np.abs(mid0 - self.b.position('L3', P[('L3', 'upper', 'R')][1])).max(), 1e-12)
        mid1 = 0.5 * (v[:, (ns - 1) * K + 1] + v[:, ns * K + (ns - 1) * K + 1])
        self.assertLess(np.abs(mid1 - self.b.position('rib12_R', P[('rib12_R', 'rib')][1])).max(), 1e-12)
    def test_deformation_between_ends(self):
        for s in ('L', 'R'):
            sp = Q.span_profile(self.b, synth_patches(s), s, FRAMES, self.reg)['measured']
            self.assertEqual(len(sp), 7)
            for name, r in sp.items():
                self.assertEqual(r['rel'][0], 0.0)
                self.assertGreater(r['rel_range_all'], 1e-3, name)   # ends on different bones: span is not rigid
    def test_rigid_control_has_zero_deformation(self):
        tr = A.synthetic_track(5, amp=0.07); tr[:] = tr[:, :1]          # every bone follows bone 0: no relative motion
        tr[:, :, :3, 3] += np.linspace(0, 0.01, A.T_SAMPLES)[:, None, None]  # avoid 'frozen' rejection
        names = [f's{i:03d}' for i in range(A.N_SLOTS)]
        for k, i in G.SLOTS.items(): names[i] = k
        sp = Q.span_profile(A.Binding(tr, names), synth_patches('R'), 'R', FRAMES, self.reg)['measured']
        for r in sp.values(): self.assertLess(r['rel_range_all'], 1e-12)
    def test_neighbor_zones(self):
        for s in ('L', 'R'): self.assertEqual(Q.neighbor_check(synth_patches(s), s, self.reg)['problems'], [])
        bad = synth_patches('R'); bad[('L3', 'MLF', 'R')] = bad[('L3', 'upper', 'R')].copy()
        self.assertTrue(any('L3' in p for p in Q.neighbor_check(bad, 'R', self.reg)['problems']))
        faces = {k: {i} for i, k in enumerate(synth_patches('L'))}; faces[('L2', 'psoas', 'L')] = {faces[('L2', 'upper', 'L')].copy().pop()}
        self.assertTrue(any('share' in p for p in Q.neighbor_check(synth_patches('L'), 'L', self.reg, faces)['problems']))
        miss = synth_patches('L'); del miss[('L4', 'psoas', 'L')]
        r = Q.neighbor_check(miss, 'L', self.reg); self.assertTrue(r['missing']); self.assertFalse(r['complete'])
    def test_missing_patch_reported(self):
        p = synth_patches('L'); del p[('L3', 'upper', 'L')]
        bands, missing, invalid = Q.build_ql(self.b, p, 'L', self.reg)
        self.assertEqual(missing, ['lumbocostal_L3'])
    def test_bad_polylines(self):
        with self.assertRaises(ValueError): Q.band_mesh(self.b, 'hip_R', np.zeros((3, 3)), 'rib12_R', np.zeros((4, 3)))

def flat_binding():
    """All bones: identity rotation, common small translation drift (world == local up to the drift)."""
    tr = np.zeros((A.T_SAMPLES, A.N_SLOTS, 4, 4)); tr[..., :3, :3] = np.eye(3); tr[..., 3, 3] = 1
    tr[..., 1, 3] = np.linspace(0, 0.01, A.T_SAMPLES)[:, None]
    names = [f's{i:03d}' for i in range(A.N_SLOTS)]
    for k, i in G.SLOTS.items(): names[i] = k
    return A.Binding(tr, names)

class Counterexamples(unittest.TestCase):
    """Anatomy #8153031026 fixtures."""
    z = np.array([-.015, -.005, .005, .015])
    def AB(self):
        A_ = np.stack([np.zeros(4), np.zeros(4), self.z], 1); B_ = np.stack([np.zeros(4), np.full(4, .12), self.z], 1)
        return A_, B_
    def test_ordered_control_passes(self):
        A_, B_ = self.AB(); v, f = Q.band_mesh(flat_binding(), 'hip_R', A_, 'rib12_R', B_)
        self.assertTrue(Q.mesh_checks(v, f)['closed'])
        import geom_checks as GC
        self.assertAlmostEqual(GC.ruled_min_width(A_, B_)[0] * 3, 0.03, places=12)
    def test_reversed_rejected_at_any_ns(self):
        A_, B_ = self.AB()
        for ns in (11, 12, 13, 24):
            with self.assertRaises(Q.BandInvalid): Q.band_mesh(flat_binding(), 'hip_R', A_, 'rib12_R', B_[::-1], ns=ns)
    def test_analytic_collapse_found_between_rows(self):
        import geom_checks as GC
        A_, B_ = self.AB(); w, s, j = GC.ruled_min_width(A_, B_[::-1])
        self.assertLess(w, 1e-15); self.assertAlmostEqual(s, 0.5)
    def test_crossing_segments_not_hidden_by_vertex_distance(self):
        import geom_checks as GC
        P = np.array([(-.01, 0, 0), (.01, 0, 0)]); R_ = np.array([(0, -.01, 0), (0, .01, 0)])
        self.assertAlmostEqual(np.linalg.norm(P[:, None] - R_[None], axis=-1).min(), 0.0141421356, places=9)
        d, kind = GC.polyline_separation(P, R_)
        self.assertLess(d, 1e-12); self.assertEqual(kind, 'interior_cross')
    def test_boundary_touch_separate_from_cross(self):
        import geom_checks as GC
        P = np.array([(0, 0, 0), (.01, 0, 0)]); R_ = np.array([(.01, 0, 0), (.02, .01, 0)])
        self.assertEqual(GC.polyline_separation(P, R_)[1], 'boundary_touch')
    def test_empty_face_set_is_unknown(self):
        reg = Q.load_lead(); P = synth_patches('R')
        faces = {k: {i} for i, k in enumerate(P)}; faces[('L3', 'MLF', 'R')] = set()
        out = Q.neighbor_check(P, 'R', reg, faces)
        self.assertTrue(any('L3' in u and 'MLF' in u for u in out['unknown']))
        self.assertFalse(any('L3' in p and 'MLF' in p for p in out['problems']))
        del faces[('L4', 'psoas', 'R')]
        self.assertTrue(any('L4' in u for u in Q.neighbor_check(P, 'R', reg, faces)['unknown']))
    def test_mesh_quality_detects_crossing_bands(self):
        b = flat_binding(); A_, B_ = self.AB()
        v1, f1 = Q.band_mesh(b, 'hip_R', A_, 'rib12_R', B_)
        A2 = np.stack([self.z * 0 + .0, self.z * 0 + .06, np.zeros(4)], 1) + np.array([[-0.03, 0, 0]]) + np.stack([self.z * 4, np.zeros(4), np.zeros(4)], 1)
        B2 = A2 + np.array([[0, 0, 0.0]]) + np.array([[0.0, 0.0, 0.0]]); B2 = A2.copy(); B2[:, 0] += 0.0; B2[:, 2] += 0.0
        A2 = np.array([[-.04, .06, -.002], [-.013, .06, -.002], [.013, .06, -.002], [.04, .06, -.002]])
        B2 = A2 + np.array([0, 0, .004])
        v2, f2 = Q.band_mesh(b, 'hip_R', A2, 'rib12_R', B2, h_mid=0.002)
        rep, pairs = Q.mesh_quality({'a': (v1, f1), 'b': (v2, f2)}, [0, 135])
        self.assertTrue(pairs); self.assertTrue(all(r['area_ok'] and r['self_hits'] == 0 for r in rep.values()))

class SubpatchConsistency(unittest.TestCase):
    """Lead #8166908240: build_ql and span_profile must use the same ends when per-band sub-patches exist."""
    @classmethod
    def setUpClass(cls):
        cls.b = synth_binding(); global _B; _B = cls.b; cls.reg = Q.load_lead()
    def sub(self, side, which=('crest', 'rib')):
        P = synth_patches(side); out = dict(P)
        for name, ba, ra, bb, rb in Q.ql_bands(self.reg, side):
            for bone, reg in ((ba, ra), (bb, rb)):
                k = Q.patch_key(bone, reg, side)
                if reg in which: out[(*k, name)] = P[k] + np.array([0.0, 0.004, 0.0])   # a distinct sub-patch per band
        return out
    def ends_from_mesh(self, v, ns=12, K=4):
        a = 0.5 * (v[:, 0:K] + v[:, ns * K:ns * K + K]).mean(1); b = 0.5 * (v[:, (ns - 1) * K:ns * K] + v[:, ns * K + (ns - 1) * K:2 * ns * K]).mean(1)
        return np.linalg.norm(b - a, axis=1)
    def test_same_ends_for_mesh_and_span(self):
        P = self.sub('R'); bands, miss, inv = Q.build_ql(self.b, P, 'R', self.reg)
        sp = Q.span_profile(self.b, P, 'R', FRAMES, self.reg, only=set(bands))
        self.assertEqual(sorted(sp['measured']), sorted(bands))
        for n, (v, f) in bands.items():
            L = self.ends_from_mesh(v); r = L.max() / L.min() - 1
            self.assertAlmostEqual(r, sp['measured'][n]['rel_range_all'], places=9, msg=n)
            self.assertEqual(sp['measured'][n]['ends'], 'subpatch' if n == 'iliocostal' else 'mixed')
    def test_subpatch_changes_span_vs_shared(self):
        P0 = synth_patches('R'); P1 = self.sub('R')
        a = Q.span_profile(self.b, P0, 'R', FRAMES, self.reg)['measured']; b = Q.span_profile(self.b, P1, 'R', FRAMES, self.reg)['measured']
        self.assertTrue(all(abs(a[n]['rel_range_all'] - b[n]['rel_range_all']) > 1e-9 for n in a))
    def test_only_subpatches_on_crest_rib(self):
        P = self.sub('R'); P = {k: v for k, v in P.items() if not (len(k) == 2 and k[1] in ('crest', 'rib'))}
        bands, miss, inv = Q.build_ql(self.b, P, 'R', self.reg)
        sp = Q.span_profile(self.b, P, 'R', FRAMES, self.reg)
        self.assertEqual(len(bands) + len(inv), 7); self.assertEqual(len(sp['measured']), 7); self.assertEqual(sp['missing'], [])
    def test_only_filter_reports_skipped(self):
        sp = Q.span_profile(self.b, synth_patches('R'), 'R', FRAMES, self.reg, only={'iliocostal'})
        self.assertEqual(list(sp['measured']), ['iliocostal']); self.assertEqual(len(sp['skipped']), 6)

class EffectiveNeighbors(unittest.TestCase):
    """Lead #8176720244 / Nord #8177011087: neighbour checks must use the ends the bands actually use."""
    @classmethod
    def setUpClass(cls):
        cls.b = synth_binding(); global _B; _B = cls.b; cls.reg = Q.load_lead()
    def test_conflict_between_subpatches_found(self):
        P = synth_patches('R'); P[('L3', 'lower', 'R', 'iliolumbar_L3')] = P[('L3', 'upper', 'R')].copy()
        legacy = Q.neighbor_check(P, 'R', self.reg, tol_m=0.002, effective=False)
        eff = Q.neighbor_check(P, 'R', self.reg, tol_m=0.002)
        self.assertEqual(legacy['problems'], [])
        self.assertTrue(any('L3' in p and 'upper/lower' in p for p in eff['problems']), eff)
        self.assertTrue(eff['complete'])
    def test_overlapping_unused_shared_regions_not_a_conflict(self):
        P = synth_patches('R'); P[('L3', 'lower', 'R')] = P[('L3', 'upper', 'R')].copy()   # shared regions collide
        P[('L3', 'lower', 'R', 'iliolumbar_L3')] = synth_patches('R')[('L3', 'lower', 'R')].copy()   # but the band uses a separate end
        legacy = Q.neighbor_check(P, 'R', self.reg, tol_m=0.002, effective=False)
        eff = Q.neighbor_check(P, 'R', self.reg, tol_m=0.002)
        self.assertTrue(any('L3' in p for p in legacy['problems']))
        self.assertFalse(any('L3' in p and 'upper/lower' in p for p in eff['problems']), eff)
    def test_no_subpatches_same_as_legacy(self):
        P = synth_patches('L')
        a = Q.neighbor_check(P, 'L', self.reg, tol_m=0.002); b = Q.neighbor_check(P, 'L', self.reg, tol_m=0.002, effective=False)
        a.pop('mode'); b.pop('mode'); self.assertEqual(a, b)
    def test_partial_faces_unknown_but_conflict_kept(self):
        P = synth_patches('R'); P[('L3', 'lower', 'R', 'iliolumbar_L3')] = P[('L3', 'upper', 'R')].copy()
        faces = {k: {i} for i, k in enumerate(P)}
        faces[('L3', 'lower', 'R', 'iliolumbar_L3')] = set(faces[('L3', 'upper', 'R')])   # confirmed shared face
        del faces[('L4', 'psoas', 'R')]                                                    # unknown elsewhere
        out = Q.neighbor_check(P, 'R', self.reg, faces=faces)
        self.assertFalse(out['complete'])
        self.assertTrue(any('L4' in u for u in out['unknown']))
        self.assertTrue(any('L3' in p and 'share' in p for p in out['problems']))
    def test_effective_keys_report(self):
        P = synth_patches('R'); P[('L3', 'lower', 'R', 'iliolumbar_L3')] = P[('L3', 'lower', 'R')] + 0.001
        eff = Q.effective_tp_keys(P, 'R', self.reg)
        self.assertEqual(eff[('L3', 'lower')], {('L3', 'lower', 'R', 'iliolumbar_L3')})
        self.assertEqual(eff[('L3', 'upper')], {('L3', 'upper', 'R')})

class BuiltObjectNeighbors(unittest.TestCase):
    """Lead #8177435834: the built object differs from declared regions."""
    @classmethod
    def setUpClass(cls):
        cls.b = synth_binding(); global _B; _B = cls.b; cls.reg = Q.load_lead()
    def test_missing_opposite_end_is_unknown_for_built(self):
        P = synth_patches('R'); P[('L3', 'lower', 'R', 'iliolumbar_L3')] = P[('L3', 'lower', 'R')] + 0.0005
        del P[('L3', 'lower', 'R')]; del P[('hip_R', 'crest')]          # iliolumbar_L* and iliocostal lose their crest end
        bands, miss, inv = Q.build_ql(self.b, P, 'R', self.reg)
        self.assertEqual(len(bands), 3)
        r = Q.neighbor_check(P, 'R', self.reg, tol_m=0.002, built=set(bands))
        self.assertEqual(r['mode'], 'built'); self.assertFalse(r['complete'])
        self.assertTrue(any('L3: lower has no built band end' in u for u in r['unknown']))
    def test_rejected_band_subpatch_not_counted_for_built(self):
        P = synth_patches('R'); P[('L3', 'lower', 'R', 'iliolumbar_L3')] = P[('L3', 'upper', 'R')].copy()   # conflicting end
        cand = Q.neighbor_check(P, 'R', self.reg, tol_m=0.002)
        built_without = Q.neighbor_check(P, 'R', self.reg, tol_m=0.002, built={n for n, *_ in Q.ql_bands(self.reg, 'R')} - {'iliolumbar_L3'})
        self.assertTrue(any('L3' in p and 'upper/lower' in p for p in cand['problems']))
        self.assertFalse(any('L3' in p and 'upper/lower' in p for p in built_without['problems']))
        self.assertFalse(built_without['complete'])
    def test_missing_mlf_counts_separately(self):
        P = synth_patches('R'); del P[('L3', 'MLF', 'R')]; P[('L3', 'lower', 'R', 'iliolumbar_L3')] = P[('L3', 'upper', 'R')].copy()
        r = Q.neighbor_check(P, 'R', self.reg, tol_m=0.002)
        self.assertEqual(len([p for p in r['problems'] if 'L3' in p]), 1)
        self.assertEqual(r['missing'], ['R L3: MLF']); self.assertFalse(r['complete'])
    def test_candidate_mode_notes_shared_fallback(self):
        P = synth_patches('R'); del P[('hip_R', 'crest')]
        r = Q.neighbor_check(P, 'R', self.reg, tol_m=0.002)
        self.assertEqual(r['mode'], 'candidate'); self.assertTrue(any('shared region' in n for n in r['notes']))

if __name__ == '__main__':
    unittest.main()
