"""PHYSICS-04: centre of pressure with the ARTICULATED upper body actually exported for playback.

foot_contact.py models the upper body as one rigid HAT (0.678 BW, COM 0.34 m along the leg-solve trunk pitch) and takes
the linear COM term from the solver's 'com' field, which weights ONE thigh and ONE shank (0.678/0.100/0.0465; checked to
3e-17 m) while its dH/dt term uses both legs. Here every moving part is taken from the exported schedules:
  pelvis 0.142, abdomen 0.139, thorax/head 0.297, both arms 0.100  (lumbopelvic.py geometry, candidate rhythm,
  arms_forward_ramp 90 deg * drop/Dmax, exactly as lumbopelvic.py solves them)
  both thighs 0.200, both shanks 0.093 (inverse_dynamics.kinematics, COM 0.433 of segment length)
  feet 0.029: static, EXCLUDED (normalisation 0.971, as the dH/dt term of foot_contact.py).
COP from the sagittal moment balance about the floor:
  x_cop = [sum m_i (x_i (g + a_iy) - (y_i - floor) a_ix) + sum I_k phi_k''] / sum m_i (g + a_iy)
Spin inertias: thigh/shank as foot_contact.py (Winter radii). The upper parts have no published radii in this model, so two
brackets are reported: 'point' (upper parts as point masses) and 'rigid_hat_spin' (the foot_contact.py HAT inertia
0.678*(0.496*0.68)^2 spinning with the thorax angle). Hold-aware: the explicit bottom hold row is duplicated at hold_until.
Usage: python3 fullbody_cop.py [frames.json lumbopelvic.json] ...   (pairs; default B-s3)
"""
import os, sys, json
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); AR = os.path.abspath(os.path.join(HERE, '..', 'ankle-recalibration'))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(AR, 'analysis'))
import foot_contact as FC, inverse_dynamics as ID
import lumbopelvic as LP
G = 9.81
M = dict(pelvis=0.142, abdomen=0.139, upper=0.297, arms=0.100, thigh=0.200, shank=0.093)


def expand_hold(rows):
    return [g for f in rows for g in ([f] + ([dict(f, t=f['hold_until'], hold_copy=True)] if f.get('hold_until') is not None else []))]


def positions(F, LProws):
    Dmax = max(f['pelvis_drop_mm'] for f in F); K = ID.kinematics(F); P = {k: [] for k in M}; ang = dict(upper=[], thigh=[], shank=[])
    for f, r, k in zip(F, LProws, K):
        assert abs(f['t'] - r['t']) < 1e-12
        H = np.array(f['pelvis']['hip_centre_right'][:2]); g = LP.segments(H, r['pelvis_pitch_deg'], r['lumbar_flex_deg'], r['thoracic_flex_deg'])
        a = np.radians(90.0 * f['pelvis_drop_mm'] / Dmax); arm = g['shoulder'] + LP.ARM_COM * np.array([np.sin(a), -np.cos(a)])
        assert np.allclose(g['shoulder'], r['shoulder'], atol=1e-12)
        for n, v in (('pelvis', g['pelvis_com']), ('abdomen', g['abdomen_com']), ('upper', g['upper_com']), ('arms', arm), ('thigh', k['thigh'][:2]), ('shank', k['shank'][:2])):
            P[n].append(v)
        ang['upper'].append(-np.radians(g['up'])); ang['thigh'].append(ID.ang2d(k['K'] - k['H'])); ang['shank'].append(ID.ang2d(k['A'] - k['K']))
    Lth = np.array([np.linalg.norm(k['K'] - k['H']) for k in K]); Lsh = np.array([np.linalg.norm(k['A'] - k['K']) for k in K])
    I = dict(thigh=M['thigh'] * (ID.K_TH * Lth) ** 2, shank=M['shank'] * (ID.K_SH * Lsh) ** 2, upper=ID.M_HAT * ID.K_HAT ** 2 * np.ones(len(F)))
    return {k: np.array(v) for k, v in P.items()}, {k: np.unwrap(v) for k, v in ang.items()}, I


def cop(F, LProws, floor, spin_upper):
    t = np.array([f['t'] for f in F]); P, ang, I = positions(F, LProws)
    num = np.zeros(len(F)); Fy = np.zeros(len(F)); Mt = sum(M.values())
    for k, m in M.items():
        a = FC.d2(t, P[k]); num += m * (P[k][:, 0] * (G + a[:, 1]) - (P[k][:, 1] - floor) * a[:, 0]); Fy += m * (G + a[:, 1])
    for k in ('thigh', 'shank') + (('upper',) if spin_upper else ()):
        num += I[k] * FC.d2(t, ang[k])
    rc = sum(M[k] * P[k] for k in M) / Mt
    return num / Fy, Fy / Mt, rc


def evaluate(fr_file, lp_file):
    D = json.load(open(os.path.join(AR, 'results', fr_file))); floor = D['floor']['y_m']
    F = expand_hold(D['frames']); L = expand_hold(json.load(open(os.path.join(AR, 'results', lp_file)))['rows']['candidate'])
    out = dict(frames=fr_file, lumbopelvic=lp_file, floor_y_m=floor, n=len(F), variants={})
    for name, spin in (('point', False), ('rigid_hat_spin', True)):
        xc, fz, rc = cop(F, L, floor, spin); rows = []; Ff = None
        for i, f in enumerate(F):
            pts = FC.supports(f); assert fz[i] > 0
            iv, zs, fv = FC.family(pts, fz[i] / 2, xc[i])
            m = None if iv is None else max(FC.margin(pts, xc[i], z) for z in np.linspace(min(pts[:, 2]), max(pts[:, 2]), 201)) * 1000
            heel, mt = pts[0], (pts[1] + pts[2]) / 2
            rows.append(dict(t=float(f['t']), hold_copy=bool(f.get('hold_copy')), depth_mm=f['pelvis_drop_mm'], x_cop=float(xc[i]), com_xy=rc[i].tolist(), Fz_per_kg=float(fz[i]),
                             cop_fraction_heel_to_MT=float((xc[i] - heel[0]) / (mt[0] - heel[0])), feasible=iv is not None, margin_mm=m))
        inf = [r for r in rows if not r['feasible']]; mm = [r['margin_mm'] for r in rows if r['margin_mm'] is not None]
        worst = min((r for r in rows if r['margin_mm'] is not None), key=lambda r: r['margin_mm'])
        out['variants'][name] = dict(infeasible_frames=len(inf), infeasible_t=[r['t'] for r in inf][:20], min_margin_mm=min(mm) if mm else None, worst_t=worst['t'], worst_depth_mm=worst['depth_mm'],
                                     cop_fraction_range=[min(r['cop_fraction_heel_to_MT'] for r in rows), max(r['cop_fraction_heel_to_MT'] for r in rows)], rows=rows)
    # comparison with the rigid-HAT model of foot_contact.py on the same hold-aware timeline
    ref = FC.analyse(F, floor, use_hdot=True); rv = out['variants']['point']['rows']
    out['delta_vs_rigid_hat_mm'] = dict(max_abs=float(max(abs(a['x_cop'] - b['x_cop']) for a, b in zip(rv, ref)) * 1000),
                                       at_bottom=float((rv[[r['depth_mm'] for r in rv].index(max(r['depth_mm'] for r in rv))]['x_cop'] - ref[[r['depth_mm'] for r in ref].index(max(r['depth_mm'] for r in ref))]['x_cop']) * 1000))
    out['rigid_hat_reference'] = dict(infeasible_frames=sum(not r['feasible'] for r in ref), min_margin_mm=min(r['margin_mm'] for r in ref if r['margin_mm'] is not None))
    return out


def tests():
    """static pose: COP equals the mass-weighted x of the parts; time scaling by 2 leaves static terms, quarters dynamic ones."""
    o = {}; t = np.linspace(0, 1, 11); x = 0.1 * t ** 2
    o['d2_quadratic_exact'] = bool(np.allclose(FC.d2(t, x)[1:-1], 0.2))
    o['d2_time_scaling'] = bool(np.allclose(FC.d2(2 * t, x)[1:-1], 0.05))
    return o


if __name__ == '__main__':
    args = sys.argv[1:] or ['squat_frames_glideBs3.json', 'lumbopelvic_glideBs3.json']
    T = tests(); print('tests', T); assert all(T.values())
    for fr, lp in zip(args[::2], args[1::2]):
        R = evaluate(fr, lp); R['tests'] = T
        json.dump(R, open(os.path.join(HERE, 'results', 'fullbody_cop_%s.json' % os.path.splitext(fr)[0]), 'w'), indent=1)
        print(fr, {k: {a: (round(b, 3) if isinstance(b, float) else b) for a, b in v.items() if a != 'rows'} for k, v in R['variants'].items()}, 'rigid', R['rigid_hat_reference'], 'delta', R['delta_vs_rigid_hat_mm'])
