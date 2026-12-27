"""Signed per-key trace of the applied knee-axis correction (Anatomy #8122288427, Nord #8122621895). Recovers the rotation actually
applied from the variant track itself (R = M_variant @ inv(M_source) for femur, tibia, fibula, talus, patella), its signed angle
about the hip->talocrural line, and the branch fields (per, need, s) recomputed with the same helper as knee_axis_variant.py.
Usage: ANKLE_DATA=$PWD/data_sym python3 analysis/knee_axis_trace.py SRC VARIANT TRACE_OUT.json"""
import hashlib, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
SRC, VAR, OUT = sys.argv[1:4]; sys.argv = [sys.argv[0], SRC]
src = open(os.path.join(HERE, 'hip_ankle_rotation_bound.py')).read(); exec(compile(src[:src.index('ib = int(')], 'bound', 'exec'))
import numpy as np
from scipy.spatial.transform import Rotation as Rot
FV = json.load(open(VAR))['frames']; rows = []
for i, (f, g) in enumerate(zip(F, FV)):
    Mt = M(f, 'tibia'); H = np.array(f['pelvis']['hip_centre_right']); K = np.array(f['knee_centre_right'])
    Ac = tf(Mt @ np.linalg.inv(A0[0]), L.c[None])[0]; ax = (Ac - H) / np.linalg.norm(Ac - H)
    s = 1.0 if (tf(rot_about(Ac - H, H, 0.01), K[None])[0] - K)[2] < 0 else -1.0
    off0 = foot_offset(f, K); per = off0 - foot_offset(f, tf(rot_about(Ac - H, H, s * np.radians(1)), K[None])[0])
    Rs = {}
    for b in ('femur', 'patella', 'tibia', 'fibula', 'talus'):
        Rs[b] = np.array(g['bones_right'][b], float).reshape(4, 4).T @ np.linalg.inv(M(f, b))
    rv = Rot.from_matrix(Rs['tibia'][:3, :3]).as_rotvec(); ang = np.linalg.norm(rv)
    signed = float(np.degrees(rv @ ax)) if ang > 1e-12 else 0.0      # signed angle about the (hip->ankle) unit axis
    spread = max(np.abs(Rs[b] - Rs['tibia']).max() for b in Rs)       # same rigid R for all moved bones
    fix = np.abs(np.array(g['bones_right']['calcaneus']) - np.array(f['bones_right']['calcaneus'])).max() + np.abs(np.array(g['bones_right']['forefoot']) - np.array(f['bones_right']['forefoot'])).max()
    hipmove = float(np.linalg.norm(tf(Rs['tibia'], H[None])[0] - H) * 1000)
    rows.append(dict(key=i, t=f['t'], per_mm_per_deg=per, s=s, off0_mm=off0, need_deg=g['knee_axis_variant']['need_deg'], theta_deg=g['knee_axis_variant']['theta_deg'],
                     applied_signed_deg_about_hip_ankle=signed, applied_abs_deg=float(np.degrees(ang)), off_axis_rot_deg=float(np.degrees(np.linalg.norm(rv - (rv @ ax) * ax))),
                     moved_bones_R_spread=float(spread), foot_matrix_change=float(fix), hip_centre_shift_mm=hipmove))
th = np.array([r['applied_signed_deg_about_hip_ankle'] for r in rows]); t = np.array([r['t'] for r in rows]); S_ = np.array([r['s'] for r in rows])
d = np.abs(np.diff(th)); dt = np.diff(t); m = dt > 1e-9
act = np.array([r['need_deg'] > 0 for r in rows]); pmin = min(r['per_mm_per_deg'] for r in rows if r['need_deg'] > -5)
json.dump(dict(schema='claude-knee-axis-trace/1', source_sha256=hashlib.sha256(open(SRC, 'rb').read()).hexdigest(), variant_sha256=hashlib.sha256(open(VAR, 'rb').read()).hexdigest(), rows=rows), open(OUT, 'w'))
print('keys', len(rows), '| s values', sorted(set(S_.tolist())), '| signed applied angle min %.4f max %.4f deg' % (th.min(), th.max()))
print('max |dtheta| between consecutive keys %.4f deg; max |dtheta/dt| %.2f deg/s; per at keys with need>-5: min %.3f mm/deg' % (d.max(), (d[m] / dt[m]).max(), pmin))
print('branch per<=0.5 used at %d keys, all with off0 <= %.2f mm' % (sum(r['per_mm_per_deg'] <= 0.5 for r in rows), max([r['off0_mm'] for r in rows if r['per_mm_per_deg'] <= 0.5] or [float('nan')])))
print('max off-axis rotation %.2e deg, max moved-bone R spread %.2e, max foot matrix change %.2e, max hip centre shift %.2e mm' % (max(r['off_axis_rot_deg'] for r in rows), max(r['moved_bones_R_spread'] for r in rows), max(r['foot_matrix_change'] for r in rows), max(r['hip_centre_shift_mm'] for r in rows)))
print('TRACE', OUT, hashlib.sha256(open(OUT, 'rb').read()).hexdigest(), os.path.getsize(OUT))
