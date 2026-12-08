"""NEGATIVE RESULT (2026-12-08): rotating the calcaneus about the STJ axis cannot restore the control CC gap beyond ~40% of the descent without driving the talus into the calcaneus (-2 mm at dphi = 20 deg); kept for the record.
Close the calcaneocuboid (CC) opening that FOREFOOT-LEVEL-01 causes at squat depth (owner request 2026-12-08).

The levelled forefoot block is planted (constant world correction, results/forefoot_level.json). Per frame, the
calcaneus is rotated about the subtalar (STJ) axis -- fixed in the talus, so the talocalcaneal joint stays congruent --
by dphi(t) such that the CC signed gap equals its value in the control (e91dccb / r5 frames, un-levelled). The tibia,
fibula, talus, the whole leg above and the planted forefoot are unchanged, so the squat motion and the floor contact are
unchanged; only the calcaneus matrix changes (left = mirror).
Checks per sampled frame: CC, talus-calcaneus, calcaneus-fibula, calcaneus-navicular gaps, heel bone above the floor.
Output: results/cc_fix_r5.json (dphi per frame, calcaneus matrices right/left, gaps). Run: python3 analysis/cc_fix.py"""
import os, sys, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); ROOT = os.path.join(HERE, '..')
os.environ.setdefault('ANKLE_DATA', os.path.join(ROOT, 'data_sym'))
import chain as _chain
_chain.STJ_CHOICE['r'] = [-0.862, -0.5, 0.088]
from squat_sym import *
from scipy.spatial import cKDTree
from scipy.optimize import brentq
C, _, _ = setup()
FR = json.load(open(os.path.join(ROOT, 'results', 'squat_frames_v5d_r5.json')))['frames']
FL = json.load(open(os.path.join(ROOT, 'results', 'forefoot_level.json'))); CORR = np.array(FL['matrix_world_correction']).reshape(4, 4).T
S = np.diag([1.0, 1.0, -1.0, 1.0]); mat = lambda v: np.array(v, float).reshape(4, 4).T; cm = lambda A: [float(x) for x in np.asarray(A).T.reshape(-1)]
FOOT = os.path.join(ROOT, 'data_sym', 'foot')
def surf_local(P):
    P = P.reshape(-1, 3); tri = P.reshape(-1, 3, 3); q = np.round(P * 1e6).astype(np.int64); u, inv = np.unique(q, axis=0, return_inverse=True); inv = inv.ravel(); V = u / 1e6
    fn = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]); N = np.zeros_like(V)
    for j in range(3): np.add.at(N, inv[j::3], fn)
    N /= np.linalg.norm(N, axis=1, keepdims=True) + 1e-15; return V, N, cKDTree(V)
SF = {'calcaneus': surf_local(mesh('calcaneus', 'r')), 'talus': surf_local(mesh('talus', 'r')), 'fibula': surf_local(mesh('fibula', 'r')),
      'cuboid': surf_local(np.load(os.path.join(FOOT, 'cuboid_r.npy')).astype(float)), 'navicular': surf_local(np.load(os.path.join(FOOT, 'navicular_r.npy')).astype(float))}
def gap(a, A, b, B):
    Va, Na, Ta = SF[a]; Vb, Nb, Tb = SF[b]
    def one(V, M1, Vt, Nt, Tt, M2):
        X = (V @ M1[:3, :3].T + M1[:3, 3] - M2[:3, 3]) @ M2[:3, :3]; d, i = Tt.query(X); sd = np.einsum('ij,ij->i', X - Vt[i], Nt[i]); return np.where(sd < 0, -d, d).min()
    return float(min(one(Va, A, Vb, Nb, Tb, B), one(Vb, B, Va, Na, Ta, A)) * 1000)
def stj_rot(Ta_w, d):
    T = Ta_w @ np.linalg.inv(C.A0[2]); return T @ rot_about(C.sax, C.sc, d) @ np.linalg.inv(T)
FLOOR_BONE = FL['after']['floor_y'] if 'floor_y' in FL['after'] else None
def solve(fi):
    B = {k: mat(v) for k, v in FR[fi]['bones_right'].items()}; FFc = CORR @ B['forefoot']
    target = gap('calcaneus', B['calcaneus'], 'cuboid', B['forefoot'])             # control CC gap at this frame (un-levelled)
    f = lambda d: gap('calcaneus', stj_rot(B['talus'], d) @ B['calcaneus'], 'cuboid', FFc) - target
    lo, hi = -20.0, 20.0
    try: d = brentq(f, lo, hi, xtol=0.02)
    except ValueError: d = min(np.linspace(lo, hi, 41), key=lambda x: abs(f(x)))
    Cn = stj_rot(B['talus'], d) @ B['calcaneus']
    heel = (mesh('calcaneus', 'r').reshape(-1, 3)[::20] @ Cn[:3, :3].T + Cn[:3, 3])[:, 1].min()
    return dict(row=fi, t=FR[fi]['t'], dphi_deg=float(d), cc_target_mm=target, cc_levelled_before_mm=gap('calcaneus', B['calcaneus'], 'cuboid', FFc), cc_after_mm=gap('calcaneus', Cn, 'cuboid', FFc),
                talus_calcaneus_mm=gap('talus', B['talus'], 'calcaneus', Cn), talus_calcaneus_control_mm=gap('talus', B['talus'], 'calcaneus', B['calcaneus']),
                calcaneus_fibula_mm=gap('calcaneus', Cn, 'fibula', B['fibula']), calcaneus_navicular_mm=gap('calcaneus', Cn, 'navicular', FFc),
                talus_navicular_mm=gap('talus', B['talus'], 'navicular', FFc), heel_bone_y=float(heel))
if __name__ == '__main__':
    NF = len(FR); key = sorted(set(list(range(0, 169, 8)) + [168]))
    res = {fi: solve(fi) for fi in key}
    for fi in key[::3] + [168]:
        r = res[fi]; print('row %3d dphi %6.2f | CC target %.2f levelled %.2f -> %.2f | TC %.2f (ctrl %.2f) CF %.2f CN %.2f TN %.2f' % (fi, r['dphi_deg'], r['cc_target_mm'], r['cc_levelled_before_mm'], r['cc_after_mm'], r['talus_calcaneus_mm'], r['talus_calcaneus_control_mm'], r['calcaneus_fibula_mm'], r['calcaneus_navicular_mm'], r['talus_navicular_mm']))
    # interpolate dphi over pelvis drop (descent and ascent share the same drop -> same pose)
    drops = np.array([FR[fi]['pelvis_drop_mm'] for fi in key]); dph = np.array([res[fi]['dphi_deg'] for fi in key]); o = np.argsort(drops)
    frames = []
    for fi, f in enumerate(FR):
        d = float(np.interp(f['pelvis_drop_mm'], drops[o], dph[o])); B = {k: mat(v) for k, v in f['bones_right'].items()}
        Cn = stj_rot(B['talus'], d) @ B['calcaneus']; frames.append(dict(t=f['t'], dphi_deg=d, calcaneus_right=cm(Cn), calcaneus_left=cm(S @ Cn @ S), forefoot_right=cm(CORR @ B['forefoot']), forefoot_left=cm(S @ CORR @ B['forefoot'] @ S)))
    # verify on interpolated frames (every 12th incl. ascent)
    ver = []
    for fi in range(0, NF, 12):
        B = {k: mat(v) for k, v in FR[fi]['bones_right'].items()}; Cn = mat(frames[fi]['calcaneus_right']); FFc = CORR @ B['forefoot']
        ver.append(dict(row=fi, cc=gap('calcaneus', Cn, 'cuboid', FFc), cc_control=gap('calcaneus', B['calcaneus'], 'cuboid', B['forefoot']), tc=gap('talus', B['talus'], 'calcaneus', Cn), cf=gap('calcaneus', Cn, 'fibula', B['fibula'])))
    summ = dict(dphi_range_deg=[float(dph.min()), float(dph.max())], cc_after_max_mm=max(v['cc'] for v in ver), cc_after_min_mm=min(v['cc'] for v in ver), cc_control_max_mm=max(v['cc_control'] for v in ver),
                tc_min_mm=min(v['tc'] for v in ver), cf_min_mm=min(v['cf'] for v in ver), max_abs_cc_deviation_from_control_mm=max(abs(v['cc'] - v['cc_control']) for v in ver))
    json.dump(dict(schema='claude-cc-fix/1', source='results/squat_frames_v5d_r5.json + results/forefoot_level.json', method='calcaneus rotated about the STJ axis (fixed in the talus) per frame to keep the CC gap at the control value; leg, talus, forefoot unchanged',
                   contract='replace calcaneus-r/l matrices with calcaneus_right/left and the forefoot block (navicular..phalanges) with forefoot_right/left per row; floorY + %.1f mm as in forefoot_level' % FL['after']['floor_shift_mm'],
                   summary=summ, solved=list(res.values()), verify=ver, frames=frames), open(os.path.join(ROOT, 'results', 'cc_fix_r5.json'), 'w'))
    print(summ)
