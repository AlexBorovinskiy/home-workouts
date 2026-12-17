"""LIMITATION (SHOULDER-01, #7783914032/#7783950753): the "shoulder" here is a model proxy point SH_LEN above the hip line on the trunk axis, NOT the anatomical glenohumeral centre; the arm is a rigid 0.62 m rod and the shoulder girdle does not move relative to the thorax. Arm schedules are valid for whole-body balance (arm mass 0.10 BW) but NOT for judging shoulder technique or for rotating arm meshes about this point.

MVP-11 lumbopelvic rhythm: a reusable, parameterised pelvis / lumbar / thoracic split of the trunk pitch.

Input (frozen control): results/squat_frames_v5d_r5.json (legs, hips, COM support point; cc7d6f6) and
results/trunk_arms_r5.json (world trunk pitch with arms forward). The legs, hip centres, timing and arm schedule are not
changed. For each frame the module returns
    pelvis_pitch_deg   rotation of the rigid pelvis about the bilateral hip axis (+ = anterior tilt / forward)
    lumbar_flex_deg    total L1..S1 sagittal flexion, split over the five levels (LEVEL_WEIGHTS)
    thoracic_flex_deg  extra flexion of the thorax relative to L1 (default 0: thorax rigid in this MVP)
    trunk_up_deg       world pitch of the thorax/head segment = pelvis + lumbar + thoracic
such that the whole-body COM stays over the support point of the leg solve (the same balance condition as the leg solve
and trunk_arms), and the hip flexion and the femur-pelvis contact are recomputed with the real CT meshes.

Rhythm (function of descent progress s = pelvis drop / max drop, the same s is used on the ascent):
    pelvis(s)   = smooth-min( PEL_SHARE*theta(s),  PEL_SHARE*theta(S_PK) - R*smoothstep((s-S_PK)/(1-S_PK)) )
                  i.e. the r5 rule until the peak at S_PK of descent, then a hold with R deg of retroversion;
    thoracic(s) = T_BOT * smoothstep(s);
    lumbar(s)   = from the balance condition (whole-body COM over the leg solve's support point) -> rises late.
Control: split='95/5' reproduces the r5 player (pelvis = 0.95 theta, lumbar = 0.05 theta).

Mass model (assumed, Winter 2009 segment fractions, consistent with the leg solve): HAT 0.678 BW = pelvis 0.142 +
abdomen 0.139 + thorax/head-neck 0.297 + arms 0.100. Geometry: hip and S1 endplate from the CT pelvis/sacrum in
data_sym; lumbar column from S1 towards L1 along the registered L5->L1 direction, length LUMB_LEN. The upper-segment COM
height is solved so that the straight spine reproduces the leg solve's head+trunk COM (0.361 m), so arms-along-trunk
and 95/5 reproduce trunk_arms within the model difference reported in the output.

Usage:  python3 analysis/lumbopelvic.py            (default candidate + control + tests, writes results/lumbopelvic_r5.json)
        S_PK=0.60 R=1.5 W=1.5 PEL_SHARE=0.95 T_BOT=0 OUT=... python3 analysis/lumbopelvic.py
API:    rhythm(s, theta, theta_at_peak, **params) -> (pelvis, lumbar_nominal, thoracic);  solve_frame(frame, theta, flex, params) -> dict
"""
import os, sys, json
import numpy as np
from scipy.optimize import brentq
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, '..'); sys.path.insert(0, HERE)

# ---------------- parameters ----------------
DEFAULT = dict(S_PK=0.60, R=1.5, W=1.5, PEL_SHARE=0.95, T_BOT=0.0)
LEVEL_WEIGHTS = {'L5-S1': 0.24, 'L4-L5': 0.24, 'L3-L4': 0.20, 'L2-L3': 0.17, 'L1-L2': 0.15}   # assumed share of lumbar flexion
LUMBAR_LIMIT_DEG = 40.0          # diagnostic upper bound of total lumbar flexion in a loaded squat (not a clinical norm)
PELVIS_RETRO_LIMIT_DEG = 3.0     # allowed retroversion after the pelvis peak (late "butt wink" diagnostic)
MASS = dict(pelvis=0.142, abdomen=0.139, upper=0.297, arms=0.100, thigh=0.100, shank=0.0465)
M_HAT = 0.678; M_TOT = M_HAT + MASS['thigh'] + MASS['shank']
HAT_COM = 0.34; SH_LEN = 0.52; ARM_COM = 0.32; ARM_LEN = 0.62
# SHOULDER-01 hook: optional arm-anchor offset from the proxy shoulder in the THORAX frame, 'da,du' metres (da anterior,
# du along the trunk axis up). Unset (default) = proxy shoulder, results byte-identical to before. To be filled ONLY from
# accepted GH0 landmarks (ANATOMY/QA), never guessed; the value used is written to the output params.
ARM_ANCHOR = np.array([float(v) for v in os.environ['ARM_ANCHOR_THORAX_M'].split(',')]) if os.environ.get('ARM_ANCHOR_THORAX_M') else np.zeros(2)
X_HT = (M_HAT * HAT_COM - MASS['arms'] * (SH_LEN - ARM_COM)) / (M_HAT - MASS['arms'])   # 0.361 m
PELVIS_COM = np.array([0.0, 0.05])        # pelvis COM in the pelvis frame relative to the hip axis (assumed)
S1_REL = np.array([-0.0394, 0.1100])      # S1 superior endplate relative to the hip axis (CT sacrum, data_sym, standing)
LUMB_DIR0 = np.array([0.030, 0.129]) / np.hypot(0.030, 0.129)   # registered L5->L1 direction at standing
LUMB_LEN = 0.17
NECK_R = 0.028                     # femoral head radius ~20.5 mm (CT) + 7.5 mm: beyond it = neck / trochanters


def smoothstep(x):
    x = np.clip(x, 0.0, 1.0); return x * x * (3 - 2 * x)


def rhythm(s, theta, theta_at_peak=None, S_PK=None, R=None, W=None, PEL_SHARE=None, T_BOT=None, split=None):
    """Pelvis target and thoracic flexion at descent progress s for the target trunk pitch theta (degrees).
    The pelvis follows PEL_SHARE*theta (the r5 rule) until it reaches its peak PEL_SHARE*theta(S_PK), then retroverts by
    R degrees towards the bottom; the two branches are joined by a smooth minimum of width W. The lumbar flexion is not
    prescribed here: solve_frame() sets it from the balance condition. Returns (pelvis, lumbar_nominal, thoracic)."""
    P = dict(DEFAULT); P.update({k: v for k, v in dict(S_PK=S_PK, R=R, W=W, PEL_SHARE=PEL_SHARE, T_BOT=T_BOT).items() if v is not None})
    if split == '95/5':
        return 0.95 * theta, 0.05 * theta, 0.0
    a = P['PEL_SHARE'] * theta
    cap = P['PEL_SHARE'] * theta_at_peak - P['R'] * smoothstep((s - P['S_PK']) / (1 - P['S_PK']))
    w = P['W'] * min(1.0, s / 0.1)
    pel = 0.5 * (a + cap - np.sqrt((a - cap) ** 2 + w * w))
    tho = P['T_BOT'] * smoothstep(s)
    return pel, theta - pel - tho, tho


def rot(v, deg):
    a = np.radians(-deg); c, s_ = np.cos(a), np.sin(a); return np.array([c * v[0] - s_ * v[1], s_ * v[0] + c * v[1]])


def upper_com_height():
    """Distance of the thorax/head COM from L1 along the trunk so that the straight spine reproduces X_HT."""
    L1 = S1_REL + LUMB_LEN * LUMB_DIR0; ab = S1_REL + 0.5 * LUMB_LEN * LUMB_DIR0
    need = ((M_HAT - MASS['arms']) * X_HT - MASS['pelvis'] * PELVIS_COM[1] - MASS['abdomen'] * ab[1]) / MASS['upper']
    return need - L1[1]


D_UP = upper_com_height()


def segments(H, pel, lum, tho):
    """2-D (x,y) positions of the HAT parts for a pelvis pitch, lumbar flexion and thoracic flexion (deg).
    The lumbar column bends uniformly in 5 steps of LEVEL_WEIGHTS; pitch is + forward (clockwise in x-y)."""
    S1 = H + rot(S1_REL, pel); d = rot(LUMB_DIR0, pel); p = S1.copy(); pts = [p.copy()]; acc = pel
    for w in LEVEL_WEIGHTS.values():          # from L5-S1 upwards
        acc_d = rot(LUMB_DIR0, acc + w * lum); p = p + LUMB_LEN / 5 * acc_d; pts.append(p.copy()); acc += w * lum
    L1 = p; up = acc + tho; u = np.array([np.sin(np.radians(up)), np.cos(np.radians(up))])
    return dict(S1=S1, L1=L1, lumbar_pts=np.array(pts), u_up=u, up=up,
                pelvis_com=H + rot(PELVIS_COM, pel), abdomen_com=np.array(pts).mean(0),
                upper_com=L1 + D_UP * u, shoulder=H + (L1 - H) + (SH_LEN - (S1_REL + LUMB_LEN * LUMB_DIR0)[1]) * u
                         + ARM_ANCHOR[0] * np.array([u[1], -u[0]]) + ARM_ANCHOR[1] * u)


def hat_com_x(H, pel, lum, tho, flex):
    g = segments(H, pel, lum, tho)
    if flex is None: armdir = -g['u_up']
    else: a = np.radians(flex); armdir = np.array([np.sin(a), -np.cos(a)])
    arm = g['shoulder'] + ARM_COM * armdir
    x = (MASS['pelvis'] * g['pelvis_com'][0] + MASS['abdomen'] * g['abdomen_com'][0] + MASS['upper'] * g['upper_com'][0]
         + MASS['arms'] * arm[0])
    return x, g, g['shoulder'] + ARM_LEN * armdir


def solve_frame(f, theta, flex, params):
    """Balance-consistent split for one frame. The lumbar term absorbs the correction so that the whole-body COM x equals
    the leg solve's support point. Returns a dict (angles in degrees, positions in metres, symmetric world frame)."""
    H = np.array(f['pelvis']['hip_centre_right'][:2]); D = params['_Dmax']; s = f['pelvis_drop_mm'] / D
    pel, lum0, tho = rhythm(s, theta, params['_theta_of'](params.get('S_PK', DEFAULT['S_PK'])), **{k: v for k, v in params.items() if not k.startswith('_')})
    legs_x = f['com'][0] * M_TOT - M_HAT * (H[0] + HAT_COM * np.sin(np.radians(f['pelvis']['trunk_pitch_deg'])))
    target = f['com'][0] + params.get('_com_offset', 0.0)
    g = lambda lum: (legs_x + hat_com_x(H, pel, lum, tho, flex)[0]) / M_TOT - target
    try: lum = brentq(g, lum0 - 40, lum0 + 40, xtol=1e-10)
    except ValueError: lum = float('nan')
    x, geo, hand = hat_com_x(H, pel, lum, tho, flex)
    hip_flex = f['joints']['hip_flex_deg'] - f['pelvis']['trunk_pitch_deg'] + pel
    return dict(t=f['t'], direction=f['direction'], s=s, drop_mm=f['pelvis_drop_mm'], theta_target_deg=theta,
                pelvis_pitch_deg=pel, lumbar_flex_deg=lum, lumbar_rhythm_deg=lum0, thoracic_flex_deg=tho,
                lumbar_levels_deg={k: w * lum for k, w in LEVEL_WEIGHTS.items()}, trunk_up_deg=geo['up'],
                hip_flex_deg=hip_flex, com_residual_mm=1000 * g(lum) if lum == lum else float('nan'),
                shoulder=geo['shoulder'].tolist(), hand=hand.tolist(), L1=geo['L1'].tolist(), S1=geo['S1'].tolist())


# ---------------- femur-pelvis contact with the CT meshes ----------------
_CT = {}
def _ct():
    if _CT: return _CT
    os.environ.setdefault('ANKLE_DATA', os.path.join(ROOT, 'data_sym'))
    from symmetric import M, tf, HIP, D, unique_surface, sgap
    from scipy.spatial import cKDTree
    t = json.load(open(os.path.join(ROOT, 'data_sym', 'axial-track.json'))); keys = [json.loads(k) for k in t['meshKeys']]
    idx = {(k[2], k[4]): i for i, k in enumerate(keys)}; fr0 = t['frames'][0]['matrices']
    restP = M(HIP['sides']['r']['meshes']['pelvis']['restToWorld'])
    Wp = M(fr0[idx[('pelvis', 'HIP_RIGHT.stl')]]) @ np.linalg.inv(restP)
    _CT.update(PEL0=tf(Wp, np.load(os.path.join(ROOT, 'data', 'vhm', 'hip_right_world.npy')).astype(float)),
               FR=np.load(os.path.join(ROOT, 'data', 'vhm', 'femur_right_world.npy')).astype(float), unique_surface=unique_surface, sgap=sgap,
               cKDTree=cKDTree)
    return _CT


def femur_pelvis_gap(f, pel, H0):
    c = _ct(); Hw = np.array(f['pelvis']['hip_centre_right'])
    Mf = np.array(f['bones_right']['femur']).reshape(4, 4).T
    fem = c['FR'].reshape(-1, 3) @ Mf[:3, :3].T + Mf[:3, 3]
    a = np.radians(-pel); R = np.array([[np.cos(a), -np.sin(a), 0], [np.sin(a), np.cos(a), 0], [0, 0, 1]])
    pv = (c['PEL0'].reshape(-1, 3) - H0) @ R.T + Hw
    A = c['unique_surface'](fem.reshape(c['FR'].shape)); B = c['unique_surface'](pv.reshape(c['PEL0'].shape))
    def near(X, Y, rr=0.015):
        k = c['cKDTree'](Y[0]).query(X[0], distance_upper_bound=rr)[0] < rr; return (X[0][k], X[1][k])
    a_, b_ = near(A, B), near(B, A)
    art = None if (len(a_[0]) == 0 or len(b_[0]) == 0) else float(c['sgap'](a_, b_)[0])
    # extra-articular clearance (impingement metric): femoral neck/trochanter vertices beyond NECK_R from the hip centre
    neck = A[0][np.linalg.norm(A[0] - Hw, axis=1) > NECK_R]
    clear = float(c['cKDTree'](B[0]).query(neck)[0].min() * 1000)
    return dict(articular_min_gap_mm=art, extra_articular_clearance_mm=clear)


# ---------------- run: control, candidate(s), tests ----------------
def run(params, frames, trunk_rows, flex_of):
    return [solve_frame(f, r['trunk_pitch_deg'], flex_of(f), params) for f, r in zip(frames, trunk_rows)]


def summary(rows):
    desc = [r for r in rows if r['direction'] in ('descent', 'standing') or r['direction'] == rows[0]['direction']]
    desc = [r for r in rows if r['t'] <= max(q['t'] for q in rows if q['s'] >= 0.999)]
    pk = max(desc, key=lambda r: r['pelvis_pitch_deg']); bot = max(rows, key=lambda r: r['s'])
    after = [r for r in desc if r['s'] >= pk['s']]
    return dict(pelvis_peak_deg=pk['pelvis_pitch_deg'], pelvis_peak_at_descent_fraction=pk['s'],
                pelvis_bottom_deg=bot['pelvis_pitch_deg'], pelvis_retroversion_after_peak_deg=pk['pelvis_pitch_deg'] - min(r['pelvis_pitch_deg'] for r in after),
                lumbar_bottom_deg=bot['lumbar_flex_deg'], trunk_up_bottom_deg=bot['trunk_up_deg'], hip_flex_bottom_deg=bot['hip_flex_deg'],
                hip_flex_max_deg=max(r['hip_flex_deg'] for r in rows), max_com_residual_mm=max(abs(r['com_residual_mm']) for r in rows),
                max_step_deg=max(max(abs(a[k] - b[k]) for k in ('pelvis_pitch_deg', 'lumbar_flex_deg', 'trunk_up_deg')) for a, b in zip(rows, rows[1:])),
                shoulder_bottom=bot['shoulder'], hand_bottom=bot['hand'])


if __name__ == '__main__':
    FR_IN = os.environ.get('FRAMES', 'squat_frames_v5d_r5.json'); TA_IN = os.environ.get('TRUNK', 'trunk_arms_r5.json')
    frames = json.load(open(os.path.join(ROOT, 'results', FR_IN)))['frames']
    TA = json.load(open(os.path.join(ROOT, 'results', TA_IN)))
    trunk_rows = [r for r in TA['rows'] if r['schedule'] == 'arms_forward_ramp']
    assert len(trunk_rows) == len(frames) and all(abs(a['t'] - b['t']) < 1e-9 for a, b in zip(frames, trunk_rows))
    Dmax = max(f['pelvis_drop_mm'] for f in frames)
    flex_of = lambda f: 90.0 * f['pelvis_drop_mm'] / Dmax
    desc = [(f['pelvis_drop_mm'] / Dmax, r['trunk_pitch_deg']) for f, r in zip(frames, trunk_rows) if f['t'] <= next(q['t'] for q in frames if q['pelvis_drop_mm'] >= Dmax - 1e-9)]
    ss, tt = map(np.array, zip(*sorted(desc)))
    theta_of = lambda x: float(np.interp(x, ss, tt))
    # calibrate the multi-segment HAT to the leg solve at stance: straight spine (all angles 0) must balance frame 0
    f0 = frames[0]; H00 = np.array(f0['pelvis']['hip_centre_right'][:2])
    legs0 = f0['com'][0] * M_TOT - M_HAT * (H00[0] + HAT_COM * np.sin(np.radians(f0['pelvis']['trunk_pitch_deg'])))
    com_offset = (legs0 + hat_com_x(H00, 0.0, 0.0, 0.0, 0.0)[0]) / M_TOT - f0['com'][0]
    cand = dict(DEFAULT, **{k: float(os.environ[k]) for k in DEFAULT if k in os.environ}, _Dmax=Dmax, _theta_of=theta_of, _com_offset=com_offset)
    variants = {'control_95_5': dict(cand, split='95/5'), 'candidate': cand,
                'changed_input_peak0.5_R3': dict(cand, S_PK=0.50, R=3.0),
                'negative_peak0.2_R8': dict(cand, S_PK=0.20, R=8.0)}
    res = {k: run(p, frames, trunk_rows, flex_of) for k, p in variants.items()}
    summ = {k: summary(v) for k, v in res.items()}
    # carry the lower-chain bottom hold onto every row (shared timebase; QA/TRAINER #7704194281, #7704202526)
    for v in res.values():
        for r, f in zip(v, frames):
            assert abs(r['t'] - f['t']) < 1e-12
            if f.get('hold_until') is not None: r['hold_until'] = f['hold_until']
    # contacts with the CT meshes: every 8th row plus the bottom row, right side (left is the exact mirror)
    import squat_sym as Q; H0 = Q.H0
    pick = sorted(set(list(range(0, len(frames), 8)) + [max(range(len(frames)), key=lambda i: frames[i]['pelvis_drop_mm'])]))
    contacts = {}
    for k in ('control_95_5', 'candidate', 'changed_input_peak0.5_R3'):
        gaps = [(i, femur_pelvis_gap(frames[i], res[k][i]['pelvis_pitch_deg'], H0)) for i in pick]
        art = [g['articular_min_gap_mm'] for _, g in gaps if g['articular_min_gap_mm'] is not None]
        contacts[k] = dict(rows=[i for i, _ in gaps], per_row=[g for _, g in gaps], articular_min_gap_mm=min(art),
                           extra_articular_min_clearance_mm=min(g['extra_articular_clearance_mm'] for _, g in gaps),
                           extra_articular_clearance_bottom_mm=gaps[[i for i, _ in gaps].index(pick[-1] if frames[pick[-1]]['pelvis_drop_mm'] >= Dmax - 1e-9 else max(pick, key=lambda i: frames[i]['pelvis_drop_mm']))][1]['extra_articular_clearance_mm'])
    # tests
    c, d = res['control_95_5'], res['candidate']
    tests = {
        'control_reproduces_95_5': max(abs(r['pelvis_pitch_deg'] - 0.95 * r['theta_target_deg']) for r in c) < 1e-9,
        'stance_and_return_zero': all(abs(r[k]) < 1e-6 for r in (d[0], d[-1]) for k in ('pelvis_pitch_deg', 'lumbar_flex_deg', 'thoracic_flex_deg')),
        'cycle_closed_stance_equals_return': all(abs(d[0][k] - d[-1][k]) < 1e-9 for k in ('pelvis_pitch_deg', 'lumbar_flex_deg', 'thoracic_flex_deg')),   # stance need not be 0 when the input stance trunk is tilted (tripod: 0.198 deg)
        'stance_input_trunk_pitch_deg': float(d[0]['theta_target_deg']),
        'balance_residual_below_0.01mm': all(summ[k]['max_com_residual_mm'] < 0.01 for k in ('control_95_5', 'candidate', 'changed_input_peak0.5_R3')),
        'continuity_step_below_1deg': summ['candidate']['max_step_deg'] < 1.0,
        'pelvis_peak_in_55_80pct': 0.55 <= summ['candidate']['pelvis_peak_at_descent_fraction'] <= 0.80,
        'pelvis_retroversion_within_limit': summ['candidate']['pelvis_retroversion_after_peak_deg'] <= PELVIS_RETRO_LIMIT_DEG,
        'lumbar_bottom_in_8_15': 8.0 <= summ['candidate']['lumbar_bottom_deg'] <= 15.0,
        'hand_path_change_vs_control_mm': max(1000 * np.hypot(a['hand'][0] - b['hand'][0], a['hand'][1] - b['hand'][1]) for a, b in zip(c, d)),
        'articular_gap_not_worse_than_control': contacts['candidate']['articular_min_gap_mm'] >= contacts['control_95_5']['articular_min_gap_mm'] - 0.05,
        'extra_articular_clearance_not_worse_than_control': contacts['candidate']['extra_articular_min_clearance_mm'] >= contacts['control_95_5']['extra_articular_min_clearance_mm'] - 0.05,
        'changed_input_responds': abs(summ['changed_input_peak0.5_R3']['lumbar_bottom_deg'] - summ['candidate']['lumbar_bottom_deg']) > 3,
        'negative_control_flagged': not (summ['negative_peak0.2_R8']['lumbar_bottom_deg'] <= 15.0 and summ['negative_peak0.2_R8']['pelvis_retroversion_after_peak_deg'] <= PELVIS_RETRO_LIMIT_DEG),
    }
    tests = {k: (bool(v) if isinstance(v, (bool, np.bool_)) else float(v)) for k, v in tests.items()}
    out = dict(schema='claude-lumbopelvic/1', source=dict(frames='results/' + FR_IN, trunk='results/' + TA_IN, r5_commit='cc7d6f6'),
               frame='symmetric world (data_sym): metres, +X anterior, +Y up; pitch + = forward; pelvis rotates about the bilateral hip axis',
               params=dict(stance_com_calibration_mm=1000 * com_offset, DEFAULT=DEFAULT, pelvis_peak_theta_deg=theta_of(cand['S_PK']), candidate={k: v for k, v in cand.items() if not k.startswith('_')}, level_weights=LEVEL_WEIGHTS,
                           mass=MASS, geometry=dict(arm_anchor_thorax_m=ARM_ANCHOR.tolist(), S1_rel_hip_m=S1_REL.tolist(), lumbar_dir0=LUMB_DIR0.tolist(), lumbar_len_m=LUMB_LEN, upper_com_from_L1_m=D_UP)),
               assumed=['segment masses/COMs (Winter)', 'level weights', 'lumbar column straight segment from S1 along registered L5->L1, length 0.17 m',
                        'same rhythm on ascent as descent (function of drop)', 'thorax rigid (T_BOT=0)'],
               computed=['pelvis/lumbar split per frame', 'balance (COM over support point)', 'hip flexion', 'femur-pelvis CT mesh gap'],
               summary=summ, contacts=contacts, tests=tests,
               rows={k: res[k] for k in ('control_95_5', 'candidate')})
    json.dump(out, open(os.path.join(ROOT, 'results', os.environ.get('OUT', 'lumbopelvic_r5.json')), 'w'), indent=1)
    for k, v in summ.items():
        print('%-24s pelvis peak %5.1f @ %.2f  bottom %5.1f  retro %4.1f | lumbar bottom %5.1f | trunk_up %5.1f | hip max %5.1f | com res %.1e mm | step %.2f'
              % (k, v['pelvis_peak_deg'], v['pelvis_peak_at_descent_fraction'], v['pelvis_bottom_deg'], v['pelvis_retroversion_after_peak_deg'],
                 v['lumbar_bottom_deg'], v['trunk_up_bottom_deg'], v['hip_flex_max_deg'], v['max_com_residual_mm'], v['max_step_deg']))
    for k, v in contacts.items(): print('contact', k, 'articular min gap %.2f mm | extra-articular min clearance %.1f mm (bottom %.1f)' % (v['articular_min_gap_mm'], v['extra_articular_min_clearance_mm'], v['extra_articular_clearance_bottom_mm']))
    for k, v in tests.items(): print('TEST', k, v)
