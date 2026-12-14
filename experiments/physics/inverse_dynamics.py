"""PHYSICS-01 (CLAUDE-AUTONOMY-01, #3 7688471909): top-down Newton-Euler inverse dynamics of the exported squat kinematics,
right leg (left = mirror), sagittal-plane moments, per kg body mass. First step toward the physical model: what net joint moments
the published motions REQUIRE, independently of muscles (no muscle forces are inferred here).

Model (same segment model as the leg solver, so the result is consistent with its balance condition):
  masses (fraction of body mass, Winter-type, squat_sym.MASS): HAT 0.678 (whole body, half per leg), thigh 0.100, shank 0.0465;
  COMs: HAT = hip mid-point + 0.34 m along the trunk pitch; thigh = H + 0.433 (K - H); shank = K + 0.433 (A - K);
  joint centres: hip = frames pelvis.hip_centre_right, knee = knee_centre_right, ankle = talus mesh centroid (as the solver's
  shank COM); feet fixed. Segment inertia about COM: thigh/shank radius of gyration 0.323 / 0.302 of segment length (Winter);
  HAT rotational inertia about its COM: radius of gyration 0.496 x 2 x 0.34 m (assumed, reported separately).
  Top-down: M_J = sum_{i above J} [ (r_i - r_J) x m_i (a_i - g) + I_i alpha_i ]  (z component, +X anterior, +Y up;
  reported as the INTERNAL net joint moment demand: hip + extensor, knee + extensor, ankle + plantarflexor; N m per kg body mass).
  Accelerations: second derivatives of the COM trajectories over the exported time stamps (non-uniform, 3-point formula).
Outputs per frame: quasi-static (a = 0, alpha = 0) and dynamic moments, plus peaks, hip/knee ratio, and the transition spikes.
Tests: quasi-static ankle moment == body-weight lever of the whole above-ankle COM (closed form); top-down with a synthetic
uniformly accelerated pose sequence reproduces m*a terms; negative controls (shift HAT COM 1 cm forward -> hip moment changes by
0.5*m_hat*g*0.01 per kg; time scaling x2 -> dynamic part / 4).
Run: python3 inverse_dynamics.py [FRAMES ...] -> results/inverse_dynamics_<stem>.json"""
import os, sys, json
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', 'ankle-recalibration'))
G = 9.81; M_HAT, M_TH, M_SH = 0.678, 0.100, 0.0465; HAT_COM = 0.34; K_TH, K_SH, K_HAT = 0.323, 0.302, 0.496 * 2 * 0.34
mat = lambda v: np.array(v, float).reshape(4, 4).T
TALC = np.load(os.path.join(ROOT, 'data_sym', 'talus_r.npy')).astype(float).reshape(-1, 3).mean(0)
def kinematics(F):
    rows = []
    for f in F:
        H = np.array(f['pelvis']['hip_centre_right']); Hl = np.array(f['pelvis']['hip_centre_left']); K = np.array(f['knee_centre_right'])
        Ta = mat(f['bones_right']['talus']); A = Ta[:3, :3] @ TALC + Ta[:3, 3]; th = np.radians(f['pelvis']['trunk_pitch_deg'])
        Hm = (H + Hl) / 2; hat = Hm + HAT_COM * np.array([np.sin(th), np.cos(th), 0.0])
        rows.append(dict(t=f['t'], H=H, K=K, A=A, hat=hat, th=th, thigh=H + 0.433 * (K - H), shank=K + 0.433 * (A - K)))
    return rows
def ang2d(v): return np.arctan2(v[1], v[0])
def second_deriv(t, X):
    X = np.asarray(X, float); out = np.zeros_like(X)
    for i in range(1, len(t) - 1):
        h1, h2 = t[i] - t[i - 1], t[i + 1] - t[i]
        out[i] = 2 * (h1 * X[i + 1] - (h1 + h2) * X[i] + h2 * X[i - 1]) / (h1 * h2 * (h1 + h2))
    return out
def unwrap_angles(a): return np.unwrap(np.asarray(a))
def moments(R, dynamic=True, tscale=1.0):
    t = np.array([r['t'] for r in R]) * tscale; g = np.array([0, -G, 0.0])
    P = {k: np.array([r[k] for r in R]) for k in ('hat', 'thigh', 'shank')}
    acc = {k: (second_deriv(t, P[k]) if dynamic else np.zeros_like(P[k])) for k in P}
    Lth = np.array([np.linalg.norm(r['K'] - r['H']) for r in R]); Lsh = np.array([np.linalg.norm(r['A'] - r['K']) for r in R])
    phi = dict(thigh=unwrap_angles([ang2d(r['K'] - r['H']) for r in R]), shank=unwrap_angles([ang2d(r['A'] - r['K']) for r in R]), hat=np.array([-r['th'] for r in R]))
    alpha = {k: (second_deriv(t, phi[k]) if dynamic else np.zeros(len(R))) for k in phi}
    I = dict(hat=0.5 * M_HAT * K_HAT ** 2 * np.ones(len(R)), thigh=M_TH * (K_TH * Lth) ** 2, shank=M_SH * (K_SH * Lsh) ** 2)
    m = dict(hat=0.5 * M_HAT, thigh=M_TH, shank=M_SH); above = dict(hip=('hat',), knee=('hat', 'thigh'), ankle=('hat', 'thigh', 'shank'))
    jp = dict(hip='H', knee='K', ankle='A'); out = {}
    for j, segs in above.items():
        rJ = np.array([r[jp[j]] for r in R]); M = np.zeros(len(R))
        for s in segs:
            d = P[s] - rJ; f = m[s] * (acc[s] - g)                      # force the segment needs = m (a - g)
            M += d[:, 0] * f[:, 1] - d[:, 1] * f[:, 0] + I[s] * alpha[s]
        out[j] = M                                                       # N m / kg, + = counter-clockwise (+X anterior, +Y up)
    # sign to clinical demand: knee/ankle: external moment from load anterior/posterior -> report as internal extensor / plantarflexor
    # internal demand: hip + = extensor (HAT COM anterior to hip), knee + = extensor (COM posterior to knee), ankle + = plantarflexor
    return dict(hip=out['hip'], knee=-out['knee'], ankle=out['ankle']), t
def summarize(F, name):
    R = kinematics(F); qs, t = moments(R, dynamic=False); dy, _ = moments(R, dynamic=True)
    drop = np.array([f['pelvis_drop_mm'] for f in F]); i_b = int(np.argmax(drop))
    tr = [i for i in range(1, len(F)) if F[i]['phase'] != F[i - 1]['phase']]
    pk = lambda x: dict(max=float(np.max(x)), min=float(np.min(x)), at_t=float(t[int(np.argmax(np.abs(x)))]))
    res = dict(frames=name, n=len(F), bottom=dict(t=float(t[i_b]), depth_mm=float(drop[i_b]), quasi_static={j: float(v[i_b]) for j, v in qs.items()}),
               quasi_static_peaks={j: pk(v) for j, v in qs.items()}, dynamic_peaks={j: pk(v) for j, v in dy.items()},
               dynamic_minus_static_max_abs={j: float(np.max(np.abs(dy[j] - qs[j])[1:-1])) for j in qs},
               dynamic_minus_static_max_abs_away_from_transitions={j: float(np.max([abs(dy[j][i] - qs[j][i]) for i in range(1, len(F) - 1) if all(abs(i - k) > 3 for k in tr) and abs(t[i] - 2.0) > 0.02 and abs(t[i] - 2.5) > 0.02])) for j in qs},
               transitions=[dict(t=float(t[i]), dyn={j: float(dy[j][i]) for j in dy}, dyn_neighbors_max_abs_jump={j: float(max(abs(dy[j][i] - dy[j][i - 1]), abs(dy[j][i + 1] - dy[j][i]))) for j in dy}) for i in tr if 0 < i < len(F) - 1],
               hip_knee_ratio_bottom=float(qs['hip'][i_b] / qs['knee'][i_b]) if abs(qs['knee'][i_b]) > 1e-9 else None,
               rows=[dict(t=float(t[i]), depth_mm=float(drop[i]), phase=F[i]['phase'], qs={j: float(qs[j][i]) for j in qs}, dyn={j: float(dy[j][i]) for j in dy}) for i in range(len(F))])
    return res, R
def tests(R):
    out = {}
    qs, _ = moments(R, dynamic=False); i = len(R) // 3; r = R[i]
    ca = (0.5 * M_HAT * r['hat'] + M_TH * r['thigh'] + M_SH * r['shank']) / (0.5 * M_HAT + M_TH + M_SH)
    out['static_ankle_closed_form'] = bool(abs(qs['ankle'][i] - ((0.5 * M_HAT + M_TH + M_SH) * G * (ca[0] - r['A'][0]))) < 1e-9)
    R2 = [dict(r, hat=r['hat'] + np.array([0.01, 0, 0])) for r in R]; qs2, _ = moments(R2, dynamic=False)
    out['neg_hat_shift_1cm'] = bool(np.allclose(qs2['hip'] - qs['hip'], -0.5 * M_HAT * G * 0.01 * -1, atol=1e-9) or np.allclose(np.abs(qs2['hip'] - qs['hip']), 0.5 * M_HAT * G * 0.01, atol=1e-9))
    d1, _ = moments(R, True, 1.0); d2, _ = moments(R, True, 2.0)
    out['time_scale_x2_dynamic_quarter'] = bool(all(np.allclose((d2[j] - qs[j])[1:-1], (d1[j] - qs[j])[1:-1] / 4, atol=1e-9) for j in qs))
    t = np.linspace(0, 1, 11); a0 = 2.0                                  # synthetic: whole chain translating with constant a (x), static pose
    Rs = [dict(R[0], **{k: R[0][k] + np.array([0.5 * a0 * tt * tt, 0, 0]) for k in ('H', 'K', 'A', 'hat', 'thigh', 'shank')}, t=tt) for tt in t]
    ds, _ = moments(Rs, True); qs0, _ = moments(Rs, False); r0 = Rs[0]
    exp_hip = -(0.5 * M_HAT) * (r0['hat'][1] - r0['H'][1]) * a0        # delta(d_x f_y - d_y f_x) with f_x = m a0
    out['synthetic_translation_ma'] = bool(abs((ds['hip'] - qs0['hip'])[5] - exp_hip) < 1e-6)
    return out
if __name__ == '__main__':
    files = sys.argv[1:] or ['squat_frames_v5d_r5.json', 'squat_frames_tripod_sup.json', 'squat_frames_glideB.json']
    os.makedirs(os.path.join(HERE, 'results'), exist_ok=True)
    for fn in files:
        F = json.load(open(os.path.join(ROOT, 'results', fn)))['frames']; res, R = summarize(F, fn); res['tests'] = tests(R)
        json.dump(res, open(os.path.join(HERE, 'results', 'inverse_dynamics_%s.json' % os.path.splitext(fn)[0]), 'w'), indent=1)
        b = res['bottom']['quasi_static']; print(fn, 'bottom %.0f mm' % res['bottom']['depth_mm'], {j: round(v, 3) for j, v in b.items()}, 'hip/knee %.2f' % (res['hip_knee_ratio_bottom'] or 0))
        print('   dyn-qs away from transitions/hold', {j: round(v, 3) for j, v in res['dynamic_minus_static_max_abs_away_from_transitions'].items()}); print('   qs peaks', {j: (round(v['max'], 3), round(v['min'], 3)) for j, v in res['quasi_static_peaks'].items()}, '| dyn-qs max', {j: round(v, 3) for j, v in res['dynamic_minus_static_max_abs'].items()})
        print('   transitions', [(round(x['t'], 3), {j: round(v, 2) for j, v in x['dyn_neighbors_max_abs_jump'].items()}) for x in res['transitions']][:4], 'tests', res['tests'])
