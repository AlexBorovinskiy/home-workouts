"""ANATOMY-FOOT-01 (owner-approved ENGINE-01 decision, #3 7517141982): distributed midfoot pronation instead of the
single rigid Chopart rotation of FOREFOOT-LEVEL-01 (which opens CC to 6.9 mm at squat depth).

Kinematic tree (all rotations about joint centres = centroids of the control contact patches; right foot, world frame):
  talus  --TN-->  navicular --NC--> cuneiforms 1-3 --> MT2, MT3 (+toes)      ; MT1 via the 1st TMT (plantarflexion only)
  calcaneus --CC--> cuboid --> MT4, MT5 (+toes)
Stance parameters x = [rTN(3), rCC(3), rNC(3), pf1] (rotation vectors, deg) with ANATOMY ranges
  |rTN| <= 12, |rCC| <= 6, |rNC| <= 6, pf1 in [0, 3].
Acceptance (ANATOMY): heel / MT1 / MT5 heads 0-3 mm above the floor, MT2-4 0-5 mm, no floor penetration > 0.5 mm,
CC <= control + 1 mm, TN / TMT within +-1 mm of control, no new penetration > 0.5 mm.
Floor = lowest bony point of the foot (as in forefoot_level / calf_raise).
Stage 1 (this file, MODE=stance): solve the stance neutral. Stage 2 (MODE=cycle): planted MTs, per-frame re-solve of
navicular / cuboid / cuneiform block against the moving talus / calcaneus.
Env: MODE (stance|cycle), W_GAP, OUT."""
import os, sys, json, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); ROOT = os.path.join(HERE, '..')
os.environ.setdefault('ANKLE_DATA', os.path.join(ROOT, 'data_sym'))
import numpy as np
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation as Rot
from scipy.optimize import least_squares
from squat_sym import mesh

FOOT = os.path.join(ROOT, 'data_sym', 'foot')
FR = json.load(open(os.path.join(ROOT, 'results', 'squat_frames_v5d_r5.json')))['frames']
mat = lambda v: np.array(v, float).reshape(4, 4).T
cm = lambda A: [float(x) for x in np.asarray(A).T.reshape(-1)]
S = np.diag([1.0, 1.0, -1.0, 1.0])
MID = ['navicular', 'cuboid', 'medial_cuneiform', 'intermediate_cuneiform', 'lateral_cuneiform']
MTS = ['metatarsal_%d' % i for i in range(1, 6)]; PHS = ['phalange_foot_%d' % i for i in range(1, 6)]
FBLOCK = MID + MTS + PHS
SHORT = dict(talus='T', calcaneus='C', navicular='N', cuboid='U', medial_cuneiform='K1', intermediate_cuneiform='K2', lateral_cuneiform='K3')
SHORT.update({'metatarsal_%d' % i: 'MT%d' % i for i in range(1, 6)}); SHORT.update({'phalange_foot_%d' % i: 'P%d' % i for i in range(1, 6)})

def surf(P):
    P = P.reshape(-1, 3); tri = P.reshape(-1, 3, 3); q = np.round(P * 1e6).astype(np.int64)
    u, inv = np.unique(q, axis=0, return_inverse=True); inv = inv.ravel(); V = u / 1e6
    fn = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]); N = np.zeros_like(V)
    for j in range(3): np.add.at(N, inv[j::3], fn)
    N /= np.linalg.norm(N, axis=1, keepdims=True) + 1e-15
    return V, N, cKDTree(V)
SF = {n: surf(np.load(os.path.join(FOOT, n + '_r.npy')).astype(float)) for n in FBLOCK}
SF['talus'] = surf(mesh('talus', 'r')); SF['calcaneus'] = surf(mesh('calcaneus', 'r'))

def bones_at(fi):
    B = {k: mat(v) for k, v in FR[fi]['bones_right'].items()}
    out = {n: B['forefoot'] for n in FBLOCK}; out['talus'] = B['talus']; out['calcaneus'] = B['calcaneus']
    out['_leg'] = B; return out
W0 = bones_at(0)
world = lambda n, M: SF[n][0] @ M[:3, :3].T + M[:3, 3]

PAIRS = [('talus', 'navicular'), ('calcaneus', 'cuboid'), ('navicular', 'cuboid'), ('calcaneus', 'navicular'),
         ('navicular', 'medial_cuneiform'), ('navicular', 'intermediate_cuneiform'), ('navicular', 'lateral_cuneiform'),
         ('medial_cuneiform', 'intermediate_cuneiform'), ('intermediate_cuneiform', 'lateral_cuneiform'), ('lateral_cuneiform', 'cuboid'),
         ('medial_cuneiform', 'metatarsal_1'), ('intermediate_cuneiform', 'metatarsal_2'), ('lateral_cuneiform', 'metatarsal_3'),
         ('cuboid', 'metatarsal_4'), ('cuboid', 'metatarsal_5'), ('medial_cuneiform', 'metatarsal_2'), ('lateral_cuneiform', 'metatarsal_4'),
         ('metatarsal_1', 'metatarsal_2'), ('metatarsal_2', 'metatarsal_3'), ('metatarsal_3', 'metatarsal_4'), ('metatarsal_4', 'metatarsal_5'),
         ('talus', 'calcaneus')]
pname = lambda a, b: SHORT[a] + '-' + SHORT[b]

# contact patches at control stance (verts of each bone within PATCH of the other) -> fast signed gaps
PATCH = 0.008
def _patch(a, b, Ma, Mb):
    Xa = world(a, Ma); Xb = world(b, Mb); d, _ = cKDTree(Xb).query(Xa, distance_upper_bound=PATCH); return np.where(np.isfinite(d))[0]
PI = {}
for a, b in PAIRS:
    ia = _patch(a, b, W0[a], W0[b]); ib = _patch(b, a, W0[b], W0[a]); PI[(a, b)] = (ia, ib)
def gap(a, b, M, tau=None):
    """signed min distance (mm) between a and b over the control contact patch; tau -> soft-min"""
    ia, ib = PI[(a, b)]; vals = []
    for (p, idx, q) in ((a, ia, b), (b, ib, a)):
        if len(idx) == 0: continue
        V, Nn, Tq = SF[q]; Mp, Mq = M[p], M[q]
        X = (SF[p][0][idx] @ Mp[:3, :3].T + Mp[:3, 3] - Mq[:3, 3]) @ Mq[:3, :3]
        d, j = Tq.query(X); sd = np.einsum('ij,ij->i', X - V[j], Nn[j]); vals.append(np.where(sd < 0, -d, d))
    if not vals: return 99.0
    v = np.concatenate(vals) * 1000
    if tau is None: return float(v.min())
    m = v.min(); return float(m - tau * np.log(np.exp(-(v - m) / tau).sum()))
def centre(a, b):
    ia, ib = PI[(a, b)]; return np.vstack([world(a, W0[a])[ia], world(b, W0[b])[ib]]).mean(0)
C_TN = centre('talus', 'navicular'); C_CC = centre('calcaneus', 'cuboid'); C_TMT1 = centre('medial_cuneiform', 'metatarsal_1')
C_NC = np.vstack([centre('navicular', k) for k in ('medial_cuneiform', 'intermediate_cuneiform', 'lateral_cuneiform')]).mean(0)

def rot_about(c, rv_deg):
    R = Rot.from_rotvec(np.radians(rv_deg)).as_matrix(); T = np.eye(4); T[:3, :3] = R; T[:3, 3] = c - R @ c; return T
# 1st TMT plantarflexion axis: horizontal, perpendicular to the MT1 long axis (positive = head down)
_V1 = world('metatarsal_1', W0['metatarsal_1']); _c1 = _V1.mean(0); _a1 = np.linalg.svd(_V1 - _c1, full_matrices=False)[2][0]
_a1 = _a1 if _a1[0] > 0 else -_a1
AX_PF1 = np.cross([0, 1.0, 0], _a1); AX_PF1 /= np.linalg.norm(AX_PF1)
if (rot_about(C_TMT1, 3 * AX_PF1)[:3, :3] @ (_V1[_V1[:, 0].argmax()] - C_TMT1))[1] > (_V1[_V1[:, 0].argmax()] - C_TMT1)[1]: AX_PF1 = -AX_PF1

MED = ['navicular', 'medial_cuneiform', 'intermediate_cuneiform', 'lateral_cuneiform', 'metatarsal_1', 'metatarsal_2', 'metatarsal_3', 'phalange_foot_1', 'phalange_foot_2', 'phalange_foot_3']
LAT = ['cuboid', 'metatarsal_4', 'metatarsal_5', 'phalange_foot_4', 'phalange_foot_5']
CUN = MED[1:]; RAY1 = ['metatarsal_1', 'phalange_foot_1']; RAY45 = ['metatarsal_4', 'metatarsal_5', 'phalange_foot_4', 'phalange_foot_5']
C_TMT45 = np.vstack([centre('cuboid', 'metatarsal_4'), centre('cuboid', 'metatarsal_5')]).mean(0)
LAT_TMT_MAX = float(os.environ.get('LAT_TMT_MAX', '0'))   # optional extension (not in ANATOMY's list): 4th/5th TMT dorsiflexion
W_LIM = 20.0
K3_MAX = float(os.environ.get('K3_MAX', '0'))   # optional: intercuneiform K2-K3 rotation of {K3, MT3, P3} (column coupling)
C_K23 = centre('intermediate_cuneiform', 'lateral_cuneiform'); RAY3 = ['lateral_cuneiform', 'metatarsal_3', 'phalange_foot_3']
def pose(x, base=W0):
    """x = [rTN(3), rCC(3), rNC(3), pf1, df45] deg -> dict of world matrices (stance)"""
    M = dict(base); T_TN = rot_about(C_TN, x[0:3]); T_CC = rot_about(C_CC, x[3:6])
    c_nc = T_TN[:3, :3] @ C_NC + T_TN[:3, 3]; T_NC = rot_about(c_nc, x[6:9]) @ T_TN
    c1 = T_NC[:3, :3] @ C_TMT1 + T_NC[:3, 3]; a1 = T_NC[:3, :3] @ AX_PF1; T_1 = rot_about(c1, x[9] * a1) @ T_NC
    for n in MED: M[n] = T_TN @ base[n]
    for n in CUN: M[n] = T_NC @ base[n]
    for n in RAY1: M[n] = T_1 @ base[n]
    for n in LAT: M[n] = T_CC @ base[n]
    if len(x) > 13 and np.any(x[11:14] != 0):
        ck = T_NC[:3, :3] @ C_K23 + T_NC[:3, 3]; Tk = rot_about(ck, x[11:14]) @ T_NC
        for n in RAY3: M[n] = Tk @ base[n]
    if len(x) > 10 and x[10] != 0:
        c45 = T_CC[:3, :3] @ C_TMT45 + T_CC[:3, 3]; a45 = T_CC[:3, :3] @ AX_PF1; T45 = rot_about(c45, -x[10] * a45) @ T_CC
        for n in RAY45: M[n] = T45 @ base[n]
    return M
def heights(M):
    low = {n: world(n, M[n])[:, 1].min() for n in FBLOCK + ['calcaneus']}
    fl = min(low.values()); return {n: (v - fl) * 1000 for n, v in low.items()}, fl
CTRL = {pname(a, b): gap(a, b, W0) for a, b in PAIRS}
LIM = dict(TN=12.0, CC=6.0, NC=6.0)
W_TRIP = float(os.environ.get('W_TRIP', '1.0')); TOL = 1.0; W_COL = float(os.environ.get('W_COL', '1.0')); TOL_COL = float(os.environ.get('TOL_COL', '1.0')); W_GAP = float(os.environ.get('W_GAP', '3.0'))
def dz(v, lo, hi): return (lo - v) if v < lo else ((v - hi) if v > hi else 0.0)
def residuals(x, M_base=W0, ctrl=CTRL, w_gap=W_GAP):
    M = pose(x, M_base); h, _ = heights(M); r = []
    r += [W_TRIP * dz(h['calcaneus'], 0, 3), W_TRIP * dz(h['metatarsal_1'], 0, 3), W_TRIP * dz(h['metatarsal_5'], 0, 3)]
    r += [0.7 * W_TRIP * dz(h['metatarsal_%d' % i], 0, 5) for i in (2, 3, 4)]
    for a, b in PAIRS:
        k = pname(a, b); g = gap(a, b, M, tau=0.25); c = ctrl[k]
        if k in ('C-N', 'T-C'): r.append(w_gap * dz(g, min(c, 0) - 0.5, 1e9)); continue
        wk = w_gap * (W_COL if k in ('K3-U', 'MT3-MT4', 'K3-MT4') else 1.0); tk = TOL_COL if k in ('K3-U', 'MT3-MT4', 'K3-MT4') else TOL
        r.append(wk * dz(g - c, -tk, tk))
    r += [W_LIM * dz(np.linalg.norm(x[0:3]), 0, LIM['TN']), W_LIM * dz(np.linalg.norm(x[3:6]), 0, LIM['CC']), W_LIM * dz(np.linalg.norm(x[6:9]), 0, LIM['NC']), W_LIM * dz(x[9], 0, 3), W_LIM * dz(x[10], 0, LAT_TMT_MAX)] + ([W_LIM * dz(np.linalg.norm(x[11:14]), 0, K3_MAX)] if len(x) > 13 else [])
    r += list(0.02 * np.asarray(x))
    return np.array(r)
def report(x, M_base=W0, ctrl=CTRL):
    M = pose(x, M_base); h, fl = heights(M); g = {pname(a, b): gap(a, b, M) for a, b in PAIRS}
    trip = dict(heel=h['calcaneus'], MT1=h['metatarsal_1'], MT2=h['metatarsal_2'], MT3=h['metatarsal_3'], MT4=h['metatarsal_4'], MT5=h['metatarsal_5'], toes=[h[p] for p in PHS])
    ok_trip = all(0 <= trip[k] <= 3 for k in ('heel', 'MT1', 'MT5')) and all(0 <= trip['MT%d' % i] <= 5 for i in (2, 3, 4))
    dev = {k: g[k] - ctrl[k] for k in g}
    viol = {k: round(v, 2) for k, v in dev.items() if k not in ('C-N', 'T-C') and abs(v) > TOL}
    newpen = {k: round(g[k], 2) for k in g if g[k] < -0.5 and g[k] < ctrl[k] - 0.05}
    return dict(x=dict(TN=list(x[0:3]), CC=list(x[3:6]), NC=list(x[6:9]), pf1=float(x[9]), df45=float(x[10]), K3=list(x[11:14]) if len(x) > 13 else [0, 0, 0], TN_deg=float(np.linalg.norm(x[0:3])), CC_deg=float(np.linalg.norm(x[3:6])), NC_deg=float(np.linalg.norm(x[6:9]))),
                above_floor_mm=trip, floor_y=fl, gaps_mm=g, control_gaps_mm=ctrl, gap_dev_mm=dev, gap_violations=viol, new_penetration=newpen, tripod_ok=ok_trip, M=M)

if __name__ == '__main__' and os.environ.get('MODE', 'stance') == 'stance':
    t0 = time.time()
    print('joint centres mm TN', (C_TN * 1000).round(1), 'CC', (C_CC * 1000).round(1), 'NC', (C_NC * 1000).round(1), 'TMT1', (C_TMT1 * 1000).round(1), 'pf1 axis', AX_PF1.round(3))
    NX = 14 if K3_MAX > 0 else 11; pad = lambda v: np.r_[v, np.zeros(NX - len(v))]
    r0 = report(np.zeros(NX)); print('control stance above floor', {k: (np.round(v, 1) if not isinstance(v, list) else np.round(v, 1).tolist()) for k, v in r0['above_floor_mm'].items()})
    print('control gaps', {k: round(v, 2) for k, v in CTRL.items()})
    best = None
    STARTS = int(os.environ.get('STARTS', '3'))
    K3S = np.array([float(t) for t in os.environ.get("K3_START", "0,0,0").split(",")])
    for x0 in [np.r_[v, K3S][:NX] if NX == 14 else v for v in (np.r_[-7.02, 6.34, 0.05, -3.81, -0.4, 4.71, -3.61, 2.82, -0.88, 0, LAT_TMT_MAX / 2], np.r_[-5.2, 6.0, 1.4, -4.5, -0.9, 4.3, -4.1, 3.0, -2.3, 0, LAT_TMT_MAX], np.zeros(11))][:STARTS]:
        sol = least_squares(residuals, x0, diff_step=1e-2, x_scale=3.0, max_nfev=400)
        print('start', x0.round(1).tolist(), 'cost %.3f' % sol.cost, 'x', sol.x.round(2).tolist(), '%.0fs' % (time.time() - t0))
        if best is None or sol.cost < best.cost: best = sol
    R = report(best.x)
    print('BEST', {k: (round(v, 2) if isinstance(v, float) else np.round(v, 2).tolist()) for k, v in R['x'].items()})
    print(' above floor', {k: (round(v, 1) if not isinstance(v, list) else np.round(v, 1).tolist()) for k, v in R['above_floor_mm'].items()}, 'tripod_ok', R['tripod_ok'])
    print(' gap dev', {k: round(v, 2) for k, v in R['gap_dev_mm'].items()})
    print(' violations', R['gap_violations'], 'new penetration', R['new_penetration'])
    out = {k: v for k, v in R.items() if k != 'M'}
    out['matrices_right'] = {n: cm(R['M'][n]) for n in FBLOCK}; out['joint_centres'] = dict(TN=C_TN.tolist(), CC=C_CC.tolist(), NC=C_NC.tolist(), TMT1=C_TMT1.tolist(), pf1_axis=AX_PF1.tolist())
    out['control'] = {k: v for k, v in r0.items() if k not in ('M',)}
    json.dump(out, open(os.path.join(ROOT, 'results', os.environ.get('OUT', 'midfoot_stance.json')), 'w'), indent=1, default=float)
