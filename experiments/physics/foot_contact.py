"""PHYSICS-02 (CLAUDE-AUTONOMY-01): foot-floor contact of the exported squats as three registered support regions per foot
(heel, MT1, MT5 = lowest nominal-skin point of each plantar.json region, world, per frame). No tissue stiffness is assumed.

Per frame (bilateral symmetric motion, each foot carries half): total vertical reaction per kg Fz = g + a_y(COM); per-foot F = Fz/2.
Sagittal centre of pressure from whole-body moment balance about the COM on a flat floor (no external moment about z):
x_cop = x_com - h a_x/(g + a_y) + (dH_z/dt)/(m (g + a_y)), H_z = angular momentum of the segment model about the COM
(ANATOMY 7691847648; POINT_MASS=1 drops the last term). Endpoints: second differences set to zero at t=0 and t=T (rest).
With three point supports, sum f = F and sum f x_i = F x_cop fix two equations; the medio-lateral COP z of each foot is NOT
determined by the bilateral sagittal model (it needs the frontal-plane load sharing), so the solution is a one-parameter family
f(z). Reported: the admissible z interval (all f_i >= 0), empty -> the COP lies outside the support polygon (the motion cannot be
supported by these three regions: tipping); the minimum-norm member (min |f|^2 over the admissible z) as ONE representative,
not a prediction; the sagittal stability margin = best distance of x_cop to the polygon edge along x over all medio-lateral positions z (positive inside).
Run: python3 foot_contact.py [FRAMES ...] -> results/foot_contact_<stem>.json ; tests run first."""
import os, sys, json
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', 'ankle-recalibration'))
G = 9.81
mat = lambda v: np.array(v, float).reshape(4, 4).T
P = json.load(open(os.path.join(ROOT, 'data_sym', 'plantar.json'))); NOM = P['calibration']['morphologiesMm']['nominal']
REG = {r['zone']: (('calcaneus' if 'CALC' in r['meshFile'] else 'forefoot'), np.array(r['vertices']) + NOM[r['zone']] / 1000 * np.array(r['normal'])) for r in P['regions'] if r['side'] == 'r'}
ZONES = ('heel', 'mt1', 'mt5')
def supports(f):
    out = []
    for z in ZONES:
        b, V = REG[z]; M = mat(f['bones_right'][b]); W = V @ M[:3, :3].T + M[:3, 3]; out.append(W[np.argmin(W[:, 1])])
    return np.array(out)
def family(pts, F, xc):
    """f(z) = F * A^-1 [1, xc, z]; returns admissible [zlo, zhi] (or None) and the min-norm member."""
    A = np.vstack([np.ones(3), pts[:, 0], pts[:, 2]]); Ai = np.linalg.inv(A)
    f0 = F * Ai @ np.array([1, xc, 0.0]); f1 = F * Ai[:, 2]                  # f(z) = f0 + z f1
    lo, hi = -np.inf, np.inf
    for a, b in zip(f0, f1):                                                 # a + z b >= 0
        if abs(b) < 1e-15:
            if a < -1e-12: return None, None, None
        elif b > 0: lo = max(lo, -a / b)
        else: hi = min(hi, -a / b)
    if lo > hi + 1e-15: return None, None, None
    zs = -(f0 @ f1) / (f1 @ f1); zs = min(max(zs, lo), hi); return (lo, hi), zs, f0 + zs * f1
def margin(pts, xc, z):
    """signed distance (m) along x from x_cop to the support-triangle boundary at height z (positive inside)."""
    xs = []
    for i in range(3):
        a, b = pts[i], pts[(i + 1) % 3]
        if (a[2] - z) * (b[2] - z) <= 0 and abs(b[2] - a[2]) > 1e-15: xs.append(a[0] + (z - a[2]) * (b[0] - a[0]) / (b[2] - a[2]))
    if len(xs) < 2: return -np.inf
    return float(min(xc - min(xs), max(xs) - xc))
def d2(t, X):
    X = np.asarray(X, float); out = np.zeros_like(X)
    for i in range(1, len(t) - 1):
        h1, h2 = t[i] - t[i - 1], t[i + 1] - t[i]; out[i] = 2 * (h1 * X[i + 1] - (h1 + h2) * X[i] + h2 * X[i - 1]) / (h1 * h2 * (h1 + h2))
    return out
def hdot_per_kg(F):
    """dH_z/dt of the bilateral segment model about the whole-body COM (ANATOMY 7691847648): H = sum m (r - r_c) x v + I w,
    same segments/masses/inertias as inverse_dynamics.py (HAT 0.678, 2 thighs 0.100, 2 shanks 0.0465; feet static), per kg."""
    sys.path.insert(0, HERE); import inverse_dynamics as ID
    R = ID.kinematics(F); t = np.array([r['t'] for r in R]); m = dict(hat=ID.M_HAT, thigh=2 * ID.M_TH, shank=2 * ID.M_SH)
    P = {k: np.array([r[k] for r in R])[:, :2] for k in m}; M = sum(m.values()); rc = sum(m[k] * P[k] for k in m) / M
    Lth = np.array([np.linalg.norm(r['K'] - r['H']) for r in R]); Lsh = np.array([np.linalg.norm(r['A'] - r['K']) for r in R])
    phi = dict(thigh=np.unwrap([ID.ang2d(r['K'] - r['H']) for r in R]), shank=np.unwrap([ID.ang2d(r['A'] - r['K']) for r in R]), hat=np.array([-r['th'] for r in R]))
    I = dict(hat=ID.M_HAT * ID.K_HAT ** 2 * np.ones(len(R)), thigh=2 * ID.M_TH * (ID.K_TH * Lth) ** 2, shank=2 * ID.M_SH * (ID.K_SH * Lsh) ** 2)
    def d1(x): return np.gradient(x, t, axis=0)
    H = np.zeros(len(R))
    for k in m:
        d = P[k] - rc; v = d1(P[k]); H += m[k] * (d[:, 0] * v[:, 1] - d[:, 1] * v[:, 0]) + I[k] * d1(phi[k])
    return d1(H), float(M)
def analyse(F, floor_y, use_hdot=True):
    t = np.array([f['t'] for f in F]); C = np.array([f['com'] for f in F]); a = d2(t, C); rows = []
    Hd, Mm = hdot_per_kg(F) if use_hdot else (np.zeros(len(F)), 1.0)
    for i, f in enumerate(F):
        pts = supports(f); Fz = G + a[i, 1]
        if not Fz > 0: raise ValueError('non-positive vertical reaction at t=%.4f' % f['t'])      # ANATOMY 7691847648
        Ff = Fz / 2; xc = C[i, 0] - (C[i, 1] - floor_y) * a[i, 0] / Fz + Hd[i] / (Mm * Fz)
        iv, zs, fv = family(pts, Ff, xc); heel, mt = pts[0], (pts[1] + pts[2]) / 2
        frac = float((xc - heel[0]) / (mt[0] - heel[0]))                    # 0 = heel point, 1 = MT1/MT5 midpoint (along x)
        rows.append(dict(t=float(t[i]), depth_mm=f['pelvis_drop_mm'], phase=f['phase'], Fz_per_kg=float(Fz), x_cop=float(xc), hdot_term_m=float(Hd[i] / (Mm * Fz)), friction_ratio_required=float(abs(a[i, 0]) / Fz), cop_fraction_heel_to_MT=frac,
                         admissible_z=(None if iv is None else [float(iv[0]), float(iv[1])]), feasible=iv is not None,
                         minnorm_share=(None if fv is None else dict(zip(ZONES, (fv / Ff).tolist()))), margin_mm=(None if iv is None else max(margin(pts, xc, z) for z in np.linspace(min(pts[:, 2]), max(pts[:, 2]), 201)) * 1000)))
    return rows
def tests():
    out = {}; pts = np.array([[0.0, 0, 0.0], [0.15, 0, -0.03], [0.14, 0, 0.04]]); F = 4.9
    c = pts.mean(0); iv, zs, fv = family(pts, F, c[0]); f_c = F * np.linalg.solve(np.vstack([np.ones(3), pts[:, 0], pts[:, 2]]), [1, c[0], c[2]])
    out['centroid_equal_shares'] = bool(np.allclose(f_c, F / 3, atol=1e-12))
    out['sum_equals_F'] = bool(abs(fv.sum() - F) < 1e-12 and abs(fv @ pts[:, 0] - F * c[0]) < 1e-12)
    out['outside_polygon_infeasible'] = family(pts, F, -0.01)[0] is None and family(pts, F, 0.16)[0] is None
    sh0 = family(pts, F, 0.08)[2][0] / F; sh1 = family(pts, F, 0.03)[2][0] / F
    out['neg_cop_back_heel_share_up'] = bool(sh1 > sh0)
    mpts = pts * [1, 1, -1]; out['mirror_symmetry'] = bool(np.allclose(family(mpts, F, 0.08)[2], family(pts, F, 0.08)[2], atol=1e-12))
    out['margin_sign'] = margin(pts, 0.08, 0.0) > 0 and margin(pts, -0.01, 0.0) < 0
    return out
if __name__ == '__main__':
    T = tests(); print('tests', T); assert all(T.values())
    files = sys.argv[1:] or ['squat_frames_v5d_r5.json', 'squat_frames_tripod_sup.json', 'squat_frames_glideB.json', 'squat_frames_glideBs.json']
    for fn in files:
        D = json.load(open(os.path.join(ROOT, 'results', fn)))
        floor = D.get('floor', {}).get('y_m')
        if floor is None:   # c05/r5: no registered floor -> stance-fixed nominal floor (lowest support at t=0), as plantar_gaps.py
            floor = float(min(supports(D['frames'][0])[:, 1]))
        FR = D['frames']
        if os.environ.get('HOLD_AWARE'):   # QA #7710913932: explicit bottom hold -> duplicate the hold row at t=hold_until before differencing
            FR = [g for f in FR for g in ([f] + ([dict(f, t=f['hold_until'], hold_copy=True)] if f.get('hold_until') is not None else []))]
        rows = analyse(FR, floor, use_hdot=not os.environ.get('POINT_MASS')); desc = [r for r in rows if r['t'] <= 2.0]
        inf = [r for r in rows if not r['feasible']]; mm = [r['margin_mm'] for r in rows if r['margin_mm'] is not None]
        b = max(rows, key=lambda r: r['depth_mm'])
        summ = dict(frames=fn, model=('point mass' if os.environ.get('POINT_MASS') else 'segment angular momentum'), floor_y_m=floor, max_hdot_term_mm=max(abs(r['hdot_term_m']) for r in rows) * 1000, max_friction_ratio=max(r['friction_ratio_required'] for r in rows), n=len(rows), infeasible_frames=len(inf), first_infeasible_t=(inf[0]['t'] if inf else None),
                    cop_fraction_range=[min(r['cop_fraction_heel_to_MT'] for r in rows), max(r['cop_fraction_heel_to_MT'] for r in rows)],
                    min_margin_mm=(min(mm) if mm else None), Fz_per_kg_range=[min(r['Fz_per_kg'] for r in rows), max(r['Fz_per_kg'] for r in rows)],
                    bottom=dict(t=b['t'], cop_fraction=b['cop_fraction_heel_to_MT'], minnorm_share=b['minnorm_share'], admissible_z=b['admissible_z']))
        json.dump(dict(summary=summ, tests=T, rows=rows), open(os.path.join(HERE, 'results', 'foot_contact_%s%s.json' % (os.path.splitext(fn)[0], ('_pointmass' if os.environ.get('POINT_MASS') else '') + ('_hold' if os.environ.get('HOLD_AWARE') else ''))), 'w'), indent=1)
        print(fn, json.dumps({k: (round(v, 4) if isinstance(v, float) else v) for k, v in summ.items() if k != 'bottom'}), '| bottom', {k: (np.round(v, 3).tolist() if isinstance(v, (list, float)) else ({a: round(c, 3) for a, c in v.items()} if isinstance(v, dict) else v)) for k, v in summ['bottom'].items()})
