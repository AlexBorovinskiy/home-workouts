"""Shoulder girdle (clavicle -> scapula -> humerus on the thorax) for the whole-body squat. WORKSTREAM item 2.

Inputs (published artifacts, not modified):
  REPLAY  = replay-data.js of build b57fb9a (squat-mvp-r5-upper-clearance.zip): per-row world matrices of every mesh
  UPPER   = extracted preview/ct-v5d-upper-assets/v5d-upper-assets.zip (sha256 c5bf31d5...): local CT/AAH buffers and
            appendage-reference.json (GH, elbow, wrist, MCP at the reference pose)
All work is done in the thorax frame of each row (sternum mesh frame; ribs/sternum are rigid in it). Left side is handled
by mirroring z (thorax frame is near-symmetric; the donor asymmetry is reported, not corrected here).

Chain (ANATOMY 7463817956): SC pivot = medial clavicle articular end, AC pivot = lateral end (CT clavicle, PCA extremes);
clavicle rotates about SC (retraction about thorax +y, elevation about the thorax AP axis, posterior axial rotation about
the clavicle long axis); the scapula orientation relative to the thorax is the target (upward rotation about the scapular
plane normal, posterior tilt about TS->AA, internal rotation about thorax +y) and its position follows the moved AC
(SC first, then the AC residual -- SC angles are not added again). The GH centre (humeral head sphere centre; the rig's reference pivot is 10-14 mm away from it) is attached to the glenoid.

Modes:
  rhythm : angles from the humerothoracic elevation h (computed from the build): ST upward rotation (h-30)/3, posterior
           tilt TILT_SLOPE*(h-30), SC retraction/elevation/posterior rotation = ANATOMY's Ludewig 30->70 deg slopes,
           linearly extended (ASSUMED beyond 70 deg until ANATOMY re-interpolates at ~115 deg)
  ghfit  : SC (retraction, elevation) + ST (upward, tilt, IR) minimise |GH - GH_required|^2/SIG_GH^2 + sum((a-a_rhythm)/SIG_A)^2,
           GH_required = standing glenoid GH + the build's GH displacement relative to the thorax (hand-path driven)
The humerus+forearm+hand are re-aimed rigidly about the new GH so that GH->wrist keeps the build's direction; the hand
residual (wrist position error) is reported.

Run: SIDES=R OUT=sg_R.json python3 analysis/shoulder_girdle.py; SIDES=L OUT=sg_L.json python3 analysis/shoulder_girdle.py  (~10 min each)
     MERGE=sg_R.json,sg_L.json python3 analysis/shoulder_girdle.py   -> results/shoulder_girdle_b57.json (+ tests)
"""
import os, sys, json
import numpy as np
from scipy.spatial import cKDTree
from scipy.optimize import least_squares
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, '..')
REPLAY = os.environ.get('REPLAY', '/home/claude/work/b57/x/replay-data.js')
UPPER = os.environ.get('UPPER', '/home/claude/work/upper/x/')
TILT_SLOPE = float(os.environ.get('TILT_SLOPE', '0.12'))     # deg tilt per deg elevation beyond 30 (ASSUMED)
SC_SLOPE = dict(ret=2.824 / 40, elev=2.224 / 40, axial=8.296 / 40)   # ANATOMY Ludewig 30->70 increments per degree
SIG_GH = 2.0; SIG_A = 8.0                                     # mm, deg (regularisation of ghfit)

# ---------------- data ----------------
_u = json.load(open(os.path.join(UPPER, 'upper-assets.json'))); REF = json.load(open(os.path.join(UPPER, 'appendage-reference.json')))['arms']
def local(key):
    m = _u['meshes'][_u['meshKeys'].index(key)]
    P = np.fromfile(os.path.join(UPPER, m['positionsFile']), dtype='<f4').reshape(-1, 3).astype(float)
    if m.get('indicesFile'):
        I = np.fromfile(os.path.join(UPPER, m['indicesFile']), dtype='<u2' if m['indexType'] == 'u16' else '<u4').astype(int)
        P = P[I]
    return P                                                  # triangle soup (n*3, 3)
_s = open(REPLAY).read(); RP = json.loads(_s[_s.index('{'):_s.rindex('}') + 1]); IDS = [m['id'] for m in RP['meshes']]
def kid(s): return [i for i in IDS if s in i][0]
def mat(v): return np.array(v, float).reshape(4, 4).T
def Mrow(fi, key): return mat(RP['frames'][fi]['matrices'][IDS.index(key)])
KST = kid('"sternum"')
def to_thx(fi, P): A = np.linalg.inv(Mrow(fi, KST)); return P @ A[:3, :3].T + A[:3, 3]
def from_thx(fi, P): A = Mrow(fi, KST); return P @ A[:3, :3].T + A[:3, 3]
def pose(fi, key, P): A = Mrow(fi, key); return P @ A[:3, :3].T + A[:3, 3]
NF = len(RP['frames']); BOT = max(range(NF), key=lambda i: RP['frames'][i]['pelvisDropMm'])

def unique_surface(P):
    tri = P.reshape(-1, 3, 3); q = np.round(P * 1e6).astype(np.int64); u, inv = np.unique(q, axis=0, return_inverse=True); inv = inv.ravel(); V = u / 1e6
    fn = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]); N = np.zeros_like(V)
    for j in range(3): np.add.at(N, inv[j::3], fn)
    N /= np.linalg.norm(N, axis=1, keepdims=True) + 1e-15; return V, N

def axis_rot(axis, deg):
    a = np.asarray(axis, float); a = a / np.linalg.norm(a); t = np.radians(deg); K = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]])
    return np.eye(3) + np.sin(t) * K + (1 - np.cos(t)) * K @ K

# ---------------- per side geometry (thorax frame of row 0, mirrored to right-handed "lateral = +z") ----------------
class Side:
    def __init__(self, s):
        self.s = s; self.mz = np.array([1, 1, 1.0]) if s == 'R' else np.array([1, 1, -1.0])
        self.kc, self.ks, self.kh = kid(s + 'A_clavicle'), kid(s + 'A_scapula'), kid(s + 'A1H')
        self.arm_keys = [m['id'] for m in RP['meshes'] if m['group'] in ('arm', 'hand') and (('"right"' in m['id']) == (s == 'R'))]
        m = lambda P: P * self.mz
        self.clav = m(to_thx(0, pose(0, self.kc, local(self.kc)))); self.scap = m(to_thx(0, pose(0, self.ks, local(self.ks))))
        c = self.clav.mean(0); ax = np.linalg.svd(self.clav - c, full_matrices=False)[2][0]; ax = ax if ax[2] > 0 else -ax
        p = (self.clav - c) @ ax; self.SC = self.clav[p < p.min() + 0.006].mean(0); self.AC = self.clav[p > p.max() - 0.006].mean(0)
        sc = self.scap; h = np.ptp(sc[:, 1]); y0 = sc[:, 1].min()
        self.AI = sc[np.argmin(sc[:, 1])]; top = sc[sc[:, 1] > sc[:, 1].max() - 0.25 * h]; self.AA = top[np.argmax(top[:, 2] - top[:, 0])]
        mid = sc[(sc[:, 1] > y0 + 0.55 * h) & (sc[:, 1] < y0 + 0.8 * h)]; self.TS = mid[np.argmin(mid[:, 2])]
        self.n_plane = np.cross(self.AA - self.TS, self.AI - self.TS); self.n_plane /= np.linalg.norm(self.n_plane)
        if self.n_plane[0] > 0: self.n_plane = -self.n_plane      # posterior-pointing normal
        # build GH (reference GH carried by the humerus matrix) in the thorax frame, every row
        A0 = Mrow(0, self.kh); ref = np.array(REF[s])
        # humeral head centre: sphere fit to the proximal AAH humerus at row 0 (the reference GH of the rig is 10-14 mm
        # away from it, so the head centre, not the rig pivot, is the joint centre attached to the glenoid)
        hw = np.unique(np.round(pose(0, self.kh, local(self.kh)), 7), axis=0)
        pr = hw[np.linalg.norm(hw - ref[0], axis=1) < 0.035]
        f = lambda P, x0: least_squares(lambda x: np.linalg.norm(P - x[:3], axis=1) - x[3], x0).x
        x = f(pr, np.r_[ref[0], 0.022]); pr = pr[np.abs(np.linalg.norm(pr - x[:3], axis=1) - x[3]) < 0.004]; x = f(pr, x)
        self.head_r = float(x[3]); self.rig_pivot_offset_mm = float(np.linalg.norm(x[:3] - ref[0]) * 1000)
        ref = np.vstack([x[:3], ref[1:]])
        self.gh_build, self.wrist_build = [], []
        for fi in range(NF):
            M = Mrow(fi, self.kh) @ np.linalg.inv(A0); P = ref @ M[:3, :3].T + M[:3, 3]
            Pt = m(to_thx(fi, P)); self.gh_build.append(Pt[0]); self.wrist_build.append(Pt[2])
        self.gh_build = np.array(self.gh_build); self.wrist_build = np.array(self.wrist_build)
        self.GH0 = self.gh_build[0]                                 # standing GH (registered)
        self.h = np.array([self.elev(fi) for fi in range(NF)])
        self.ribs = None

    def elev(self, fi):
        A0 = Mrow(0, self.kh); M = Mrow(fi, self.kh) @ np.linalg.inv(A0); ref = np.array(REF[self.s][:2]); P = ref @ M[:3, :3].T + M[:3, 3]
        d = (to_thx(fi, P) * self.mz); d = d[1] - d[0]; d /= np.linalg.norm(d); return float(np.degrees(np.arccos(-d[1])))

    def rhythm_angles(self, h):
        e = max(0.0, h - 30.0)
        return dict(ret=SC_SLOPE['ret'] * e, elev=SC_SLOPE['elev'] * e, axial=SC_SLOPE['axial'] * e, up=e / 3.0, tilt=TILT_SLOPE * e, ir=0.0)

    def chain(self, a):
        """Rigid transforms (R, t) in the thorax frame (mirrored) for clavicle and scapula; returns dict incl. GH."""
        clax = self.AC - self.SC; clax /= np.linalg.norm(clax)
        Rc = axis_rot([0, 1, 0], -a['ret']) @ axis_rot([1, 0, 0], -a['elev']) @ axis_rot(clax, -a['axial'])
        AC1 = self.SC + Rc @ (self.AC - self.SC)
        ml = self.AA - self.TS; ml /= np.linalg.norm(ml)
        Rs = axis_rot([0, 1, 0], a['ir']) @ axis_rot(ml, a['tilt']) @ axis_rot(self.n_plane, a['up'])
        ts = AC1 - Rs @ self.AC
        tc = self.SC - Rc @ self.SC
        return dict(Rc=Rc, tc=tc, Rs=Rs, ts=ts, GH=Rs @ self.GH0 + ts, AC1=AC1, AI=Rs @ self.AI + ts)

    def check_signs(self):
        c = self.chain(dict(ret=0, elev=10, axial=0, up=10, tilt=10, ir=0)); c0 = self.chain(dict(ret=0, elev=0, axial=0, up=0, tilt=0, ir=0))
        up_only = self.chain(dict(ret=0, elev=0, axial=0, up=10, tilt=0, ir=0)); tilt_only = self.chain(dict(ret=0, elev=0, axial=0, up=0, tilt=10, ir=0))
        return dict(elevation_raises_AC_mm=float((c['AC1'] - c0['AC1'])[1] * 1000),
                    upward_moves_AI_lateral_mm=float((up_only['AI'] - c0['AI'])[2] * 1000),
                    tilt_moves_AI_anterior_mm=float((tilt_only['AI'] - c0['AI'])[0] * 1000))

    def solve(self, fi, mode, base=None):
        r = self.rhythm_angles(self.h[fi])
        if mode == 'rhythm': a = r
        elif mode == 'fixed': a = dict(ret=0, elev=0, axial=0, up=0, tilt=0, ir=0)
        else:
            need = self.GH0 + (self.gh_build[fi] - self.gh_build[0])
            keys = ['ret', 'elev', 'up', 'tilt', 'ir']
            def res(x):
                a = dict(r); a.update(dict(zip(keys, x)))
                return np.r_[(self.chain(a)['GH'] - need) * 1000 / SIG_GH, (x - np.array([r[k] for k in keys])) / SIG_A]
            x = least_squares(res, np.array([r[k] for k in keys]) if base is None else base).x
            a = dict(r); a.update(dict(zip(keys, x)))
        c = self.chain(a)
        return a, c

# ---------------- evaluation ----------------
def surfaces_thorax(side, fi):
    """Thorax-frame (mirrored) unique surfaces of the same-side ribs/sternum at row fi."""
    keys = [kid('"rib%d_%s"' % (k, side.s)) for k in range(1, 13)] + [KST]
    P = np.vstack([to_thx(fi, pose(fi, k, local(k))) for k in keys]) * side.mz
    if side.s == 'L': P = P.reshape(-1, 3, 3)[:, [0, 2, 1]].reshape(-1, 3)
    return unique_surface(P)

def flipw(P, side):
    return P if side.s == 'R' else P.reshape(-1, 3, 3)[:, [0, 2, 1]].reshape(-1, 3)

class Surf:
    """Surface with a cached KD-tree in its own local frame; placed by (R, t)."""
    def __init__(self, VN, R=np.eye(3), t=np.zeros(3)):
        self.V, self.N = VN; self.T = cKDTree(self.V); self.R, self.t = R, t
    def placed(self, R, t):
        o = object.__new__(Surf); o.V, o.N, o.T, o.R, o.t = self.V, self.N, self.T, R, t; return o
    def world(self): return self.V @ self.R.T + self.t

def sgap(A, B):
    """signed min gap (mm) and number of penetrating vertices (both directions) between placed surfaces."""
    def one(X, S):
        Xl = (X - S.t) @ S.R; d, i = S.T.query(Xl); sd = np.einsum('ij,ij->i', Xl - S.V[i], S.N[i]); return np.where(sd < 0, -d, d)
    ga = one(A.world(), B); gb = one(B.world(), A)
    return float(min(ga.min(), gb.min()) * 1000), int((ga < -0.001).sum() + (gb < -0.001).sum())

def evaluate(side, fi, a, c, thorax_surf=None, scap_local_surf=None, clav_local_surf=None):
    """Kinematics for every call; scapula-rib and clavicle-rib signed gaps (CT vs CT) when surfaces are given.
    Humerus contacts are NOT RUN here: the AAH humerus (309 vertices) is too coarse for a signed nearest-normal test."""
    d0 = side.wrist_build[fi] - side.gh_build[fi]; L = np.linalg.norm(d0); d1 = side.wrist_build[fi] - c['GH']
    e = dict(row=fi, t=RP['frames'][fi]['t'], h_deg=float(side.h[fi]), angles={k: float(v) for k, v in a.items()},
             gh_shift_mm=float(np.linalg.norm(c['GH'] - side.GH0) * 1000),
             gh_vs_build_mm=float(np.linalg.norm(c['GH'] - (side.GH0 + side.gh_build[fi] - side.gh_build[0])) * 1000),
             hand_residual_mm=float(abs(np.linalg.norm(d1) - L) * 1000))
    if thorax_surf is not None:
        e['scapula_rib_gap_mm'], e['scapula_rib_crossing_verts'] = sgap(scap_local_surf.placed(c['Rs'], c['ts']), thorax_surf)
        e['clavicle_rib_gap_mm'], e['clavicle_rib_crossing_verts'] = sgap(clav_local_surf.placed(c['Rc'], c['tc']), thorax_surf)
    return e

if __name__ == '__main__' and not os.environ.get('MERGE') and not os.environ.get('HUMERUS') and not os.environ.get('EXPORT'):
    out = dict(schema='claude-shoulder-girdle/1', inputs=dict(replay=REPLAY, upper=UPPER, build='b57fb9a', upper_zip_sha256='c5bf31d5b6190b9d9bd33cb1d4b129c7cc0d1035b6399a06bd03b7c022523536'),
               assumed=dict(tilt_slope=TILT_SLOPE, sc_slopes=SC_SLOPE, upward_rule='(h-30)/3', sig_gh_mm=SIG_GH, sig_angle_deg=SIG_A), sides={})
    rows_sel = sorted(set(list(range(0, BOT + 1, 12)) + [BOT]))
    for s in os.environ.get('SIDES', 'RL'):
        sd = Side(s); signs = sd.check_signs()
        scap_l = Surf(unique_surface(flipw(sd.scap, sd))); clav_l = Surf(unique_surface(flipw(sd.clav, sd)))
        thV, thN = surfaces_thorax(sd, 0); lo = np.minimum(sd.scap.min(0), sd.clav.min(0)) - 0.06; hi = np.maximum(sd.scap.max(0), sd.clav.max(0)) + 0.06
        keep = np.all((thV > lo) & (thV < hi), axis=1); th = Surf((thV[keep], thN[keep]))
        lm = {k: (getattr(sd, k) * sd.mz * 1000).round(1).tolist() for k in ('SC', 'AC', 'AI', 'AA', 'TS', 'GH0')}
        info = dict(landmarks_thorax_mm=lm, gh_to_nearest_scapula_vertex_mm=float(np.linalg.norm(sd.scap - sd.GH0, axis=1).min() * 1000), humeral_head_radius_mm=sd.head_r * 1000, rig_pivot_to_head_centre_mm=sd.rig_pivot_offset_mm,
                    sign_checks=signs, h_bottom_deg=float(sd.h[BOT]))
        print(s, info)
        # bottom grid (scapula-rib / clavicle-rib contacts)
        grid = []
        for up in (0, 12.4, 20, 28.7, 35):
            for tilt in (0, 5.3, 10):
                r = sd.rhythm_angles(sd.h[BOT]); a = dict(r, up=up, tilt=tilt); c = sd.chain(a)
                e = evaluate(sd, BOT, a, c, th, scap_l, clav_l); grid.append(e)
                print(s, 'grid up %4.1f tilt %4.1f | GH vs build %5.1f | hand %5.1f | scap-rib %6.2f (%d) clav-rib %6.2f (%d)'
                      % (up, tilt, e['gh_vs_build_mm'], e['hand_residual_mm'], e['scapula_rib_gap_mm'], e['scapula_rib_crossing_verts'], e['clavicle_rib_gap_mm'], e['clavicle_rib_crossing_verts']))
        modes = {}
        for mode in ('fixed', 'rhythm', 'ghfit'):
            rows = []; base = None
            for fi in range(NF):
                a, c = sd.solve(fi, mode, base)
                if mode == 'ghfit': base = np.array([a[k] for k in ('ret', 'elev', 'up', 'tilt', 'ir')])
                cont = (fi % int(os.environ.get('CSTRIDE', '24')) == 0 or fi == BOT)
                rows.append(evaluate(sd, fi, a, c, *((th, scap_l, clav_l) if cont else ())))
            modes[mode] = rows; b = rows[BOT]; ct = [r for r in rows if 'scapula_rib_gap_mm' in r]
            print(s, '%-6s bottom: up %.1f tilt %.1f ir %.1f ret %.1f elev %.1f | GH vs build bottom %.1f max %.1f | hand max %.1f | scap-rib min %.2f (max %d verts) clav-rib min %.2f'
                  % (mode, b['angles']['up'], b['angles']['tilt'], b['angles']['ir'], b['angles']['ret'], b['angles']['elev'], b['gh_vs_build_mm'], max(r['gh_vs_build_mm'] for r in rows),
                     max(r['hand_residual_mm'] for r in rows), min(r['scapula_rib_gap_mm'] for r in ct), max(r['scapula_rib_crossing_verts'] for r in ct), min(r['clavicle_rib_gap_mm'] for r in ct)))
        out['sides'][s] = dict(info=info, bottom_grid=grid, modes=modes)
    json.dump(out, open(os.path.join(ROOT, 'results', os.environ.get('OUT', 'shoulder_girdle_b57.json')), 'w'), indent=1)


def merge_and_test(parts, out_name):
    """Merge per-side outputs (SIDES=R / SIDES=L runs) and run the acceptance tests."""
    res = None
    for p in parts:
        d = json.load(open(os.path.join(ROOT, 'results', p)))
        if res is None: res = d
        else: res['sides'].update(d['sides'])
    T = {}
    for s, d in res['sides'].items():
        m = d['modes']; sc = d['info']['sign_checks']
        T[s + ':sign_checks_positive'] = all(v > 5 for v in sc.values())
        T[s + ':stance_zero'] = all(abs(v) < 0.1 for mode in ('rhythm', 'ghfit') for v in m[mode][0]['angles'].values())
        T[s + ':return_zero'] = all(abs(v) < 0.1 for mode in ('rhythm', 'ghfit') for v in m[mode][-1]['angles'].values())
        T[s + ':continuity_step_below_1deg'] = max(abs(a['angles'][k] - b['angles'][k]) for mode in ('rhythm', 'ghfit') for a, b in zip(m[mode], m[mode][1:]) for k in a['angles']) < 1.0
        T[s + ':ghfit_reproduces_build_GH_within_1mm'] = max(r['gh_vs_build_mm'] for r in m['ghfit']) < 1.0
        T[s + ':ghfit_within_15deg_of_rhythm'] = max(abs(r['angles'][k] - (m['rhythm'][i]['angles'][k])) for i, r in enumerate(m['ghfit']) for k in ('ret', 'elev', 'up', 'tilt', 'ir')) < 15.0
        T[s + ':no_scapula_rib_crossing_rhythm_ghfit'] = all(r.get('scapula_rib_crossing_verts', 0) == 0 for mode in ('rhythm', 'ghfit') for r in m[mode])
        T[s + ':no_clavicle_rib_crossing'] = all(r.get('clavicle_rib_crossing_verts', 0) == 0 for mode in ('rhythm', 'ghfit') for r in m[mode])
        neg = [g for g in d['bottom_grid'] if g['angles']['up'] == 0 and g['angles']['tilt'] == 10.0][0]
        T[s + ':negative_control_tilt10_no_upward_detected'] = neg['scapula_rib_crossing_verts'] > 0
        d['summary'] = {mode: dict(bottom_angles=m[mode][BOT]['angles'], gh_vs_build_max_mm=max(r['gh_vs_build_mm'] for r in m[mode]),
                                   hand_residual_max_mm=max(r['hand_residual_mm'] for r in m[mode]),
                                   scapula_rib_min_gap_mm=min(r['scapula_rib_gap_mm'] for r in m[mode] if 'scapula_rib_gap_mm' in r),
                                   clavicle_rib_min_gap_mm=min(r['clavicle_rib_gap_mm'] for r in m[mode] if 'clavicle_rib_gap_mm' in r)) for mode in m}
    res['tests'] = T; res['not_run'] = ['humerus-scapula / humerus-acromion contacts (AAH humerus 309 vertices; needs an inside test or the CT humerus)']
    json.dump(res, open(os.path.join(ROOT, 'results', out_name), 'w'), indent=1)
    for k, v in T.items(): print('TEST', k, v)
    return res


if __name__ == '__main__' and os.environ.get('MERGE'):
    merge_and_test(os.environ['MERGE'].split(','), os.environ.get('OUT', 'shoulder_girdle_b57.json'))


# ---------------- humerus contacts by generalized winding number (robust for the coarse AAH humerus) ----------------
def winding(Q, tri, chunk=4000):
    """Generalized winding number of points Q (m,3) w.r.t. a triangle soup tri (n,3,3); ~1 inside a closed surface."""
    out = np.zeros(len(Q))
    for i in range(0, len(Q), chunk):
        q = Q[i:i + chunk, None, None, :]; v = tri[None] - q                      # (c,n,3,3)
        a, b, c = v[..., 0, :], v[..., 1, :], v[..., 2, :]
        la, lb, lc = (np.linalg.norm(x, axis=-1) for x in (a, b, c))
        num = np.einsum('...i,...i', a, np.cross(b, c))
        den = la * lb * lc + np.einsum('...i,...i', a, b) * lc + np.einsum('...i,...i', b, c) * la + np.einsum('...i,...i', c, a) * lb
        out[i:i + chunk] = (2 * np.arctan2(num, den)).sum(1) / (4 * np.pi)
    return out

def humerus_pose(side, fi, c):
    hum = flipw(to_thx(fi, pose(fi, side.kh, local(side.kh))) * side.mz, side)
    d0 = side.wrist_build[fi] - side.gh_build[fi]; d1 = side.wrist_build[fi] - c['GH']
    ax = np.cross(d0, d1); ang = np.degrees(np.arctan2(np.linalg.norm(ax), d0 @ d1)); Ra = axis_rot(ax, ang) if np.linalg.norm(ax) > 1e-12 else np.eye(3)
    return (hum - side.gh_build[fi]) @ Ra.T + c['GH']

def humerus_contacts(side, fi, c, scap_soup_local):
    hum = humerus_pose(side, fi, c).reshape(-1, 3, 3); hv = np.unique(np.round(hum.reshape(-1, 3), 7), axis=0)
    scap = (scap_soup_local @ c['Rs'].T + c['ts']).reshape(-1, 3, 3)
    sv = np.unique(np.round(scap.reshape(-1, 3), 7), axis=0)
    lo, hi = hv.min(0) - 0.005, hv.max(0) + 0.005; near = sv[np.all((sv > lo) & (sv < hi), axis=1)]
    w_s = winding(near, hum) if len(near) else np.zeros(0)                        # scapula vertices inside the humerus
    cen = scap.mean(1); keep = np.all((cen > lo - 0.02) & (cen < hi + 0.02), axis=1)
    w_h = winding(hv, scap[keep]) if keep.any() else np.zeros(len(hv))            # humerus vertices inside the scapula
    ins_s = near[w_s > 0.5]; ins_h = hv[w_h > 0.5]
    T_h = cKDTree(hum.reshape(-1, 3)); T_s = cKDTree(sv)
    depth = max([T_h.query(ins_s)[0].max() if len(ins_s) else 0.0, T_s.query(ins_h)[0].max() if len(ins_h) else 0.0]) * 1000
    # where: inside points far from the GH centre are extra-glenoid (acromion/coracoid) contacts
    allp = np.vstack([ins_s, ins_h]) if (len(ins_s) + len(ins_h)) else np.zeros((0, 3))
    extra = int((np.linalg.norm(allp - c['GH'], axis=1) > 0.032).sum()) if len(allp) else 0
    clear = float(T_s.query(hv[np.linalg.norm(hv - c['GH'], axis=1) > 0.032])[0].min() * 1000)
    return dict(scapula_verts_inside_humerus=int(len(ins_s)), humerus_verts_inside_scapula=int(len(ins_h)), extraglenoid_inside=extra,
                max_depth_mm=float(depth), extraglenoid_humerus_clearance_mm=clear)

if __name__ == '__main__' and os.environ.get('HUMERUS'):
    src = json.load(open(os.path.join(ROOT, 'results', os.environ.get('ANGLES', 'shoulder_girdle_b57.json')))); out = {}
    rows = sorted(set(list(range(0, BOT + 1, 12)) + [BOT]))
    for s in os.environ.get('SIDES', 'RL'):
        sd = Side(s); scap_soup = flipw(sd.scap, sd); out[s] = {}
        for mode in ('fixed', 'rhythm', 'ghfit'):
            res = []
            for fi in rows:
                a = src['sides'][s]['modes'][mode][fi]['angles']; c = sd.chain(a)
                e = dict(row=fi, h_deg=float(sd.h[fi]), **humerus_contacts(sd, fi, c, scap_soup)); res.append(e)
            out[s][mode] = res; b = res[-1]
            print(s, '%-6s bottom: inside scap->hum %d hum->scap %d extra %d depth %.1f mm clearance %.1f | worst over rows: extra %d depth %.1f'
                  % (mode, b['scapula_verts_inside_humerus'], b['humerus_verts_inside_scapula'], b['extraglenoid_inside'], b['max_depth_mm'], b['extraglenoid_humerus_clearance_mm'],
                     max(r['extraglenoid_inside'] for r in res), max(r['max_depth_mm'] for r in res)), flush=True)
    json.dump(dict(method='generalized winding number (inside test) between the AAH humerus (re-aimed about the attached GH) and the CT scapula', rows=out),
              open(os.path.join(ROOT, 'results', os.environ.get('OUT', 'shoulder_girdle_humerus_b57.json')), 'w'), indent=1)


# ---------------- export: ready world matrices in the replay mesh order (ghfit) ----------------
def export_world(mode='ghfit', out_name='shoulder_girdle_matrices_b57.json'):
    src = json.load(open(os.path.join(ROOT, 'results', os.environ.get('ANGLES', 'shoulder_girdle_b57.json'))))
    Z = np.diag([1.0, 1.0, -1.0, 1.0]); H = lambda R, t: np.block([[R, np.asarray(t)[:, None]], [np.zeros((1, 3)), np.ones((1, 1))]])
    S0 = Mrow(0, KST); mesh_ids = []; per_side = {}
    for s in [x for x in 'RL' if x in src['sides']]:
        sd = Side(s); Zs = np.eye(4) if s == 'R' else Z
        keys = dict(clavicle=[sd.kc], scapula=[sd.ks], arm=sd.arm_keys); per_side[s] = (sd, Zs, keys); mesh_ids += [sd.kc, sd.ks] + sd.arm_keys
    frames = []; checks = dict(max_gh_error_mm=0.0, max_wrist_error_mm=0.0, max_row0_deviation=0.0, min_det=9.0, max_det=-9.0)
    for fi in range(NF):
        Sf = Mrow(fi, KST); row = {}
        for s, (sd, Zs, keys) in per_side.items():
            a = src['sides'][s]['modes'][mode][fi]['angles']; c = sd.chain(a)
            Gc = Zs @ H(c['Rc'], c['tc']) @ Zs; Gs = Zs @ H(c['Rs'], c['ts']) @ Zs
            d0 = sd.wrist_build[fi] - sd.gh_build[fi]; d1 = sd.wrist_build[fi] - c['GH']; ax = np.cross(d0, d1)
            Ra = axis_rot(ax, np.degrees(np.arctan2(np.linalg.norm(ax), d0 @ d1))) if np.linalg.norm(ax) > 1e-12 else np.eye(3)
            Ga = Zs @ H(Ra, c['GH'] - Ra @ sd.gh_build[fi]) @ Zs
            for k in keys['clavicle']: row[k] = Sf @ Gc @ np.linalg.inv(S0) @ Mrow(0, k)
            for k in keys['scapula']: row[k] = Sf @ Gs @ np.linalg.inv(S0) @ Mrow(0, k)
            for k in keys['arm']: row[k] = Sf @ Ga @ np.linalg.inv(Sf) @ Mrow(fi, k)
            if os.environ.get('DELTA'):
                # delta mode: apply only the change relative to the zero-angle export, so zero angles reproduce the
                # build exactly (no re-aim drift from the fitted head centre vs the build's arm pivot)
                z = dict(ret=0.0, elev=0.0, axial=0.0, up=0.0, tilt=0.0, ir=0.0); c0 = sd.chain(z)
                Gc0 = Zs @ H(c0['Rc'], c0['tc']) @ Zs; Gs0 = Zs @ H(c0['Rs'], c0['ts']) @ Zs
                d1 = sd.wrist_build[fi] - c0['GH']; ax0 = np.cross(d0, d1)
                Ra0 = axis_rot(ax0, np.degrees(np.arctan2(np.linalg.norm(ax0), d0 @ d1))) if np.linalg.norm(ax0) > 1e-12 else np.eye(3)
                Ga0 = Zs @ H(Ra0, c0['GH'] - Ra0 @ sd.gh_build[fi]) @ Zs
                for kk, G1, G0 in [(k, Gc, Gc0) for k in keys['clavicle']] + [(k, Gs, Gs0) for k in keys['scapula']] + [(k, Ga, Ga0) for k in keys['arm']]:
                    zero = Sf @ G0 @ np.linalg.inv(S0 if kk not in keys['arm'] else Sf) @ (Mrow(0, kk) if kk not in keys['arm'] else Mrow(fi, kk))
                    row[kk] = row[kk] @ np.linalg.inv(zero) @ Mrow(fi, kk)
            # checks: head centre and wrist reproduced in world
            gh_w = from_thx(fi, (c['GH'] * sd.mz)[None])[0]
            A0 = Mrow(0, sd.kh); ref = np.array(REF[s]); M = row[sd.kh] @ np.linalg.inv(A0)
            wr_w = M[:3, :3] @ ref[2] + M[:3, 3]; wr_target = from_thx(fi, (sd.wrist_build[fi] * sd.mz)[None])[0]
            head_local0 = None
            checks['max_wrist_error_mm'] = max(checks['max_wrist_error_mm'], float(np.linalg.norm(wr_w - wr_target) * 1000))
            # head centre carried by the new humerus matrix (head centre at row 0 in world -> through M)
            hc0 = from_thx(0, (sd.gh_build[0] * sd.mz)[None])[0]; hc = M[:3, :3] @ hc0 + M[:3, 3]
            checks['max_gh_error_mm'] = max(checks['max_gh_error_mm'], float(np.linalg.norm(hc - gh_w) * 1000))
        for k, A in row.items():
            dt = np.linalg.det(A[:3, :3]); checks['min_det'] = min(checks['min_det'], dt); checks['max_det'] = max(checks['max_det'], dt)
            if fi == 0: checks['max_row0_deviation'] = max(checks['max_row0_deviation'], float(np.abs(A - Mrow(0, k)).max()))
        frames.append([[round(float(x), 9) for x in row[k].T.reshape(-1)] for k in mesh_ids])
    out = dict(schema='claude-shoulder-girdle-matrices/1', mode=mode, source=dict(replay='b57fb9a replay-data.js', upper_assets='c5bf31d5', angles='results/shoulder_girdle_b57.json'),
               convention='4x4 local->world, column-major (16 numbers), same local buffers and world frame as replay-data.js; one row per replay frame (same t); replaces the replay matrices of exactly these meshes',
               meshIds=mesh_ids, t=[RP['frames'][i]['t'] for i in range(NF)], checks=checks, frames=frames)
    json.dump(out, open(os.path.join(ROOT, 'results', out_name), 'w'))
    print(checks); return out

if __name__ == '__main__' and os.environ.get('EXPORT'):
    export_world(os.environ.get('EXPORT_MODE', 'ghfit'), os.environ.get('OUT', 'shoulder_girdle_matrices_b57.json'))
