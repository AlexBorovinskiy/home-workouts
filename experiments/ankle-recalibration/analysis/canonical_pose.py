"""CANONICAL-POSE-01: bake the accepted posture corrections into a new rest pose of the whole skeleton (owner decision
2026-12-08: "fix the skeleton once instead of correcting the donor in every frame").

Rest pose = row 0 (stance) of the accepted visual candidate e91dccb (already contains: symmetric lower limbs, mirrored
arms about the thorax plane, moving shoulder girdle, stance arm adduction, sagittal + first frontal MVP-12 alignment)
+ FRONTAL-CHAIN-01 (per-level lateral straightening sacrum -> skull, results/frontal_chain_e91dccb_c03.json, row 0)
+ FOREFOOT-LEVEL-01 (Chopart pronation 16.3 deg, both feet; floorY raised by the lowest-forefoot shift).
Bones are moved rigidly; no mesh is reshaped (geometry stays the original CT/OpenSim surfaces).

Writes results/canonical_pose_v2.json: per mesh id -> geometry key, mirrorZ, rest matrix (local->world, column-major),
floorY, joint landmarks (hip centres, humeral head centres, vertebral body centroids), metrics vs the donor pose (b57fb9a
row 0) and results/canonical_pose_v2_{front,side,back}.png.
Run: REPLAY=<e91dccb replay> DONOR=<b57fb9a replay> UPPER=<upper assets> python3 analysis/canonical_pose.py"""
import os, sys, json
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); RES = os.path.join(HERE, '..', 'results')
import shoulder_girdle as G
RP = G.RP; IDS = [m['id'] for m in RP['meshes']]
S = np.diag([1.0, 1.0, -1.0, 1.0])
def mat(v): return np.array(v, float).reshape(4, 4).T
REST = {k: G.Mrow(0, k) for k in IDS}
# 1) frontal chain patch, row 0
FC = json.load(open(os.path.join(RES, os.environ.get('FRONTAL', 'frontal_chain_e91dccb_c05.json'))))
for k, m in zip(FC['meshIds'], FC['frames'][0]): REST[k] = mat(m)
# 2) forefoot levelling, both feet (left = S Corr S)
FL = json.load(open(os.path.join(RES, 'forefoot_level.json'))); CORR = mat(FL['matrix_world_correction'])
FORE = ['navicular', 'cuboid', 'medial_cuneiform', 'intermediate_cuneiform', 'lateral_cuneiform'] + ['metatarsal_%d' % i for i in range(1, 6)] + ['phalange_foot_%d' % i for i in range(1, 6)]
for b in FORE:
    REST[b + '-r'] = CORR @ REST[b + '-r']; REST[b + '-l'] = S @ CORR @ S @ REST[b + '-l']
FLOOR = RP['floorY'] + FL['after']['floor_shift_mm'] / 1000
# 3) full bilateral symmetry of the upper limb + shoulder girdle about the pelvic plane z = 0: after FRONTAL-CHAIN-01 the
#    thorax midplane (12 rib pairs) is 1.9 mm / roll 0.43 deg / yaw -0.67 deg from z = 0, so the thorax-plane mirror used in
#    11403d5 can be replaced by the same S M S rule as the legs.
GEO_ID = {m['geometry']: m['id'] for m in RP['meshes'] if not m['mirrorZ']}
for m in RP['meshes']:
    if m['mirrorZ'] and m['group'] in ('shoulder', 'arm', 'hand') and m['geometry'] in GEO_ID:
        REST[m['id']] = S @ REST[GEO_ID[m['geometry']]] @ S

# ---------- geometry helpers ----------
_s = open(os.environ.get('DONOR', '/home/claude/work/b57/x/replay-data.js')).read(); DON = json.loads(_s[_s.index('{'):_s.rindex('}') + 1])
DIDS = [m['id'] for m in DON['meshes']]
def donor_mat(k): return mat(DON['frames'][0]['matrices'][DIDS.index(k)]) if k in DIDS else None
GEOM = {}
def geom(k):
    """local vertex buffer for a replay mesh id (upper assets for CT/AAH meshes, data_sym for the lower limb)."""
    if k in GEOM: return GEOM[k]
    m = RP['meshes'][IDS.index(k)]; g = m['geometry']
    if g.startswith('['): P = G.local(g)
    else:
        base = os.path.join(HERE, '..', 'data_sym')
        if g in ('femur', 'patella'): P = np.load(os.path.join(HERE, '..', 'data', 'vhm', '%s_right_world.npy' % g)).astype(float).reshape(-1, 3)
        elif os.path.exists(os.path.join(base, 'foot', g + '_r.npy')): P = np.load(os.path.join(base, 'foot', g + '_r.npy')).astype(float).reshape(-1, 3)
        else: P = np.load(os.path.join(base, g + '_r.npy')).astype(float).reshape(-1, 3)
    if m.get('mirrorZ'): P = P * [1, 1, -1]
    GEOM[k] = P; return P
def W(k, M): P = geom(k); return P @ M[:3, :3].T + M[:3, 3]
def cen(k, M): return W(k, M).mean(0)
def kid(n): return [i for i in IDS if '"%s"' % n in i][0]
CHAIN = ['sacrum'] + ['lumbar%d' % i for i in range(5, 0, -1)] + ['thoracic%d' % i for i in range(12, 0, -1)] + ['cerv%d' % i for i in range(7, 0, -1)] + ['skull']

def metrics(get):
    """posture metrics for a pose given get(id)->matrix (None = mesh absent)."""
    out = {}
    z = [float(cen(kid(n), get(kid(n)))[2] * 1000) for n in CHAIN]; out['axial_centroid_z_mm'] = dict(zip(CHAIN, z)); out['axial_max_abs_z_mm'] = max(abs(v) for v in z)
    # humeral head centres: sphere fit to the proximal humerus near the AAH reference GH, per side
    from scipy.optimize import least_squares
    gh = {}
    for s, b in (('R', 'RA1H'), ('L', 'LA1H')):
        k = kid(b); P = W(k, get(k)); top = P[P[:, 1] > P[:, 1].max() - 0.06]
        x = least_squares(lambda x: np.linalg.norm(top - x[:3], axis=1) - x[3], np.r_[top.mean(0), 0.023]).x; gh[s] = x[:3]
    hipR = np.array(RP['frames'][0].get('hipR', [0.012445, -0.007618, 0.08988]))
    sk = cen(kid('skull'), get(kid('skull'))); ghm = (gh['R'] + gh['L']) / 2
    out['shoulders_ahead_of_hips_mm'] = float((ghm[0] - hipR[0]) * 1000); out['skull_ahead_of_shoulders_mm'] = float((sk[0] - ghm[0]) * 1000)
    out['gh_R'] = gh['R'].tolist(); out['gh_L'] = gh['L'].tolist(); out['gh_mirror_residual_mm'] = float(np.linalg.norm(gh['R'] * [1, 1, -1] - gh['L']) * 1000)
    out['shoulder_height_difference_mm'] = float((gh['R'][1] - gh['L'][1]) * 1000)
    return out

if __name__ == '__main__':
    can = metrics(lambda k: REST[k])
    don = metrics(lambda k: donor_mat(k) if donor_mat(k) is not None else G.Mrow(0, k))
    # forefoot tripod (right; left is the mirror)
    mh = [float((W('metatarsal_%d-r' % i, REST['metatarsal_%d-r' % i])[:, 1].min() - (FLOOR + 0.010)) * 1000) for i in range(1, 6)]
    heel = float((W('calcaneus-r', REST['calcaneus-r'])[:, 1].min() - (FLOOR + 0.010)) * 1000)
    # crossings in the rest pose: reuse the frontal_chain pair list and the foot midtarsal pairs
    def sc_end(P, lat):
        c = P.mean(0); ax = np.linalg.svd(P - c, full_matrices=False)[2][0]; ax = ax if ax[2] * lat > 0 else -ax; p = (P - c) @ ax; return P[p < p.min() + 0.006].mean(0)
    kL = kid('LA_clavicle'); scL_new = sc_end(W(kL, REST[kL]), -1); scL_e91 = sc_end(W(kL, G.Mrow(0, kL)), -1)
    print('left SC moved by re-mirroring: %.1f mm' % (np.linalg.norm(scL_new - scL_e91) * 1000))
    import frontal_chain as FCm
    before = FCm.contact_report(0, {}); after = FCm.contact_report(0, REST)
    new = sorted(n for n in before if before[n][1] == 0 and after[n][1] > 0); worse = sorted(n for n in before if before[n][1] > 0 and after[n][1] > before[n][1] * 1.2 + 20)
    shallow = sorted(n for n in before if before[n][0] >= 0 and after[n][0] < 0)
    out = dict(schema='claude-canonical-pose/1', base='e91dccb row 0 (motion eff3b6d6)', layers=['FRONTAL-CHAIN-01 ' + os.environ.get('FRONTAL', 'frontal_chain_e91dccb_c05.json') + ' (row 0)', 'FOREFOOT-LEVEL-01 (Chopart 16.3 deg, both feet)', 'left upper limb + girdle = S M_right S (pelvic plane)'],
               frame='symmetric world: metres, +X anterior, +Y up, +Z right; pelvic midline z = 0', floorY=FLOOR, floorY_note='e91dccb floorY + %.1f mm (lowest forefoot point after levelling)' % FL['after']['floor_shift_mm'],
               meshes=[dict(id=k, geometry=RP['meshes'][IDS.index(k)]['geometry'], mirrorZ=RP['meshes'][IDS.index(k)]['mirrorZ'], group=RP['meshes'][IDS.index(k)]['group'],
                            rest=[round(float(x), 9) for x in REST[k].T.reshape(-1)]) for k in IDS],
               landmarks=dict(hip_centre_right=[0.012445, -0.007618, 0.08988], hip_centre_left=[0.012445, -0.007618, -0.08988], humeral_head_right=can['gh_R'], humeral_head_left=can['gh_L'],
                              vertebral_body_centroids={n: cen(kid(n), REST[kid(n)]).tolist() for n in CHAIN}),
               metrics=dict(canonical=can, donor_b57=don, forefoot_mt_heads_above_floor_mm=mh, heel_bone_above_floor_mm=heel,
                            crossings_vs_e91dccb_row0=dict(new=new, worse=worse, new_shallow_contacts=shallow)),
               mesh_sources='see NOTICE.md (experiments/ankle-recalibration/NOTICE.md)')
    json.dump(out, open(os.path.join(RES, 'canonical_pose_v2.json'), 'w'))
    for k in ('axial_max_abs_z_mm', 'shoulders_ahead_of_hips_mm', 'skull_ahead_of_shoulders_mm', 'gh_mirror_residual_mm', 'shoulder_height_difference_mm'):
        print('%-32s donor %8.1f   canonical %8.1f' % (k, don[k], can[k]))
    print('MT heads above floor', np.round(mh, 1).tolist(), 'heel bone', round(heel, 1)); print('new crossings', new, 'worse', worse, 'new shallow', shallow)
    # renders: donor vs canonical, front / side / back
    import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
    skip = ('hand',)
    def draw(ax, get, view):
        for k in IDS:
            m = RP['meshes'][IDS.index(k)]
            if m['group'] in skip: continue
            M = get(k)
            if M is None: continue
            P = W(k, M); P = P[::max(1, min(40, len(P) // 3000))]
            x = P[:, 2] if view in ('front', 'back') else P[:, 0]
            col = {'spine': '#7c6fd6', 'thorax': '#c9c1f2', 'skull': '#d9d2f7', 'shoulder': '#8fb8e8', 'arm': '#8fb8e8', 'pelvis': '#b8a6f0'}.get(m['group'], '#a99be8')
            ax.scatter(x, P[:, 1], s=0.05, c=col)
        ax.set_aspect('equal'); ax.axis('off')
        if view == 'front': ax.invert_xaxis()
    for view in ('front', 'side', 'back'):
        fig, ax = plt.subplots(1, 2, figsize=(9, 9))
        draw(ax[0], lambda k: donor_mat(k), view); ax[0].set_title('donor pose (b57fb9a, stance)')
        draw(ax[1], lambda k: REST[k], view); ax[1].set_title('canonical pose v1')
        for a in ax:
            if view != 'side': a.axvline(0, color='#d1242f', lw=0.6)
            a.axhline(FLOOR + 0.010, color='#888', lw=0.6)
        plt.suptitle('CANONICAL-POSE-01 · %s' % view); plt.tight_layout(); plt.savefig(os.path.join(RES, 'canonical_pose_v2_%s.png' % view), dpi=90); plt.close(fig)
