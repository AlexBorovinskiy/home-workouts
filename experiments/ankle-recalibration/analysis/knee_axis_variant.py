"""Diagnostic knee-to-foot-axis variant of an exported producer track (separately versioned; B is never overwritten).
Per key: theta(t) = ALPHA * ramp_w(offset) * per/(per^2+eps^2) (signed, continuous; was softplus(ALPHA*need) with a sign branch at 64e3956c), need = rotation about the line hip_centre_right -> talocrural centre that puts
the knee centre on the foot axis (hip_ankle_rotation_bound.py, case B). Femur, patella, tibia, fibula and talus rotate together
(knee, patellofemoral and mortise relations unchanged); calcaneus and forefoot stay fixed (support and foot direction unchanged).
Left side = S R S (export left = S M S exactly). Checks every key: all seven ankle/foot witnesses of chain3.KEYS as signed
nearest-vertex gaps (gaps.pair_gap convention, negative = penetration). Writes the private variant track and prints aggregates.
Usage (from experiments/ankle-recalibration): ANKLE_DATA=$PWD/data_sym python3 analysis/knee_axis_variant.py SRC OUT [ALPHA>=0] [W_MM>0]   (env KNEE_AXIS_EPS>=1e-3 mm/deg; 0<KNEE_AXIS_DTH<=1 deg)
Geometric diagnostic: the talus-calcaneus rotation is not about the subtalar axis; no force, load, ligament or clinical claim."""
import hashlib, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
SRC, OUT = sys.argv[1], sys.argv[2]; ALPHA = float(sys.argv[3]) if len(sys.argv) > 3 else 1.0; WD = float(sys.argv[4]) if len(sys.argv) > 4 else 1.0
if os.path.exists(OUT): raise SystemExit(f'FAIL: {OUT} exists')
import math
EPS = float(os.environ.get('KNEE_AXIS_EPS', '0.5')); DTH = float(os.environ.get('KNEE_AXIS_DTH', '0.1'))
for nm, v, ok in (('ALPHA', ALPHA, ALPHA >= 0), ('W_MM', WD, WD > 0), ('KNEE_AXIS_EPS', EPS, EPS >= 1e-3), ('KNEE_AXIS_DTH', DTH, 0 < DTH <= 1)):
    if not (math.isfinite(v) and ok): raise SystemExit(f'FAIL: invalid {nm}={v} (Nord #8126397652)')
sys.argv = [sys.argv[0], SRC]
src = open(os.path.join(HERE, 'hip_ankle_rotation_bound.py')).read(); exec(compile(src[:src.index('ib = int(')], 'bound', 'exec'))
import numpy as np
D0 = json.load(open(SRC)); F = D0['frames']
Sm = np.diag([1.0, 1.0, -1.0, 1.0]); MOVED = ('femur', 'patella', 'tibia', 'fibula', 'talus')
def ramp(x):   # C1 one-sided ramp on the knee offset (mm): exactly 0 for x <= 0, x - WD/2 for x >= WD (Nord #8125219144); WD in mm here
    return 0.0 if x <= 0 else (x * x / (2 * WD) if x < WD else x - WD / 2)
out = []; th_all = []; worst = {}
for i, f in enumerate(F):
    Mt = M(f, 'tibia'); H = np.array(f['pelvis']['hip_centre_right']); K = np.array(f['knee_centre_right'])
    Ac = tf(Mt @ np.linalg.inv(A0[0]), L.c[None])[0]; ax = Ac - H
    s = 1.0   # fixed orientation of the hip->ankle axis (Nord #8125219144): no per-key sign branch; per carries the sign
    off0 = foot_offset(f, K)   # per = -d(offset)/d(theta), central difference +-DTH deg (Nord #8126397652: a 1 deg probe is not a derivative)
    per = (foot_offset(f, tf(rot_about(ax, H, -np.radians(DTH)), K[None])[0]) - foot_offset(f, tf(rot_about(ax, H, np.radians(DTH)), K[None])[0])) / (2 * DTH)
    need = off0 * per / (per * per + EPS * EPS)          # signed rotation (deg) that would zero the offset (reported only)
    th = float(ALPHA * ramp(off0) * per / (per * per + EPS * EPS)); th_all.append(th)   # signed; 0 for off0 <= 0 and for alpha = 0
    R = rot_about(ax, H, np.radians(th)); g = dict(f)
    br = {b: (R @ M(f, b)).T.reshape(-1).tolist() if b in MOVED else f['bones_right'][b] for b in f['bones_right']}
    bl = {b: (Sm @ R @ Sm @ np.array(f['bones_left'][b], float).reshape(4, 4).T).T.reshape(-1).tolist() if b in MOVED else f['bones_left'][b] for b in f['bones_left']}
    g['bones_right'], g['bones_left'] = br, bl; Kr = tf(R, K[None])[0]; g['knee_centre_right'] = Kr.tolist()
    if 'knee_centre_left' in f: g['knee_centre_left'] = (Sm[:3, :3] @ np.array(Kr)).tolist()
    Mn = lambda b: np.array(br[b], float).reshape(4, 4).T
    gg = dict(tibia=gap('talus', Mn('talus'), 'tibia', Mn('tibia'), mb=mt), fibula=gap('talus', Mn('talus'), 'fibula', Mn('fibula'), mb=mf),
              talus_calc=gap('talus', Mn('talus'), 'calcaneus', Mn('calcaneus')), talus_nav=gap('talus', Mn('talus'), 'navicular', Mn('forefoot')),
              calc_fibula=gap('calcaneus', Mn('calcaneus'), 'fibula', Mn('fibula'), mb=mf))
    for k, v in gg.items():
        if k not in worst or v < worst[k][0]: worst[k] = (v, i, f['t'])
    g['knee_axis_variant'] = dict(theta_deg=th, need_deg=float(need), knee_offset_before_mm=off0, knee_offset_after_mm=foot_offset(f, Kr), gaps_mm=gg)
    out.append(g)
    if i % 50 == 0: print(f'key {i} t {f["t"]:.3f} theta {th:.2f} offset {off0:.1f} -> {foot_offset(f, Kr):.1f} mm | ' + ' '.join(f'{k} {v:.2f}' for k, v in gg.items()), flush=True)
th = np.array(th_all); t = np.array([f['t'] for f in F])
D1 = dict(D0); D1['frames'] = out
D1['mechanism'] = dict(D0['mechanism'], knee_axis_variant=dict(source=os.path.basename(SRC), source_sha256=hashlib.sha256(open(SRC, 'rb').read()).hexdigest(), alpha=ALPHA, ramp_w_mm=WD, eps_mm_per_deg=EPS, probe_deg=DTH,
                       rule='rigid femur+patella+tibia+fibula+talus rotation about hip_centre->talocrural centre; calcaneus/forefoot fixed; left = S R S',
                       note='joints{} angles are those of the source and are not recomputed'))
dth = np.diff(th) / np.diff(t); m = np.diff(t) > 1e-9
nz = th[np.abs(th) > 1e-12]; flips = int(np.sum(np.diff(np.sign(nz)) != 0)) if len(nz) > 1 else 0
print('signed theta min %.3f max %.3f deg; sign changes among nonzero keys %d; max |dtheta/dt| %.1f deg/s; max |step| %.4f deg' % (th.min(), th.max(), flips, np.abs(dth[m]).max(), np.abs(np.diff(th)).max()))
print('worst gaps (mm, key, t):', {k: (round(v[0], 3), v[1], round(v[2], 3)) for k, v in worst.items()})
off_b = [o['knee_axis_variant']['knee_offset_before_mm'] for o in out]; off_a = [o['knee_axis_variant']['knee_offset_after_mm'] for o in out]
print('knee offset lateral of foot axis: before max %.1f mm, after max %.1f mm' % (max(off_b), max(off_a)))
tmp = OUT + '.tmp'; json.dump(D1, open(tmp, 'w')); os.replace(tmp, OUT)   # written only after the summary (Nord #8127625832)
print('OUT', OUT, 'sha256', hashlib.sha256(open(OUT, 'rb').read()).hexdigest(), 'bytes', os.path.getsize(OUT))
