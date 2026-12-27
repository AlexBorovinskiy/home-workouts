"""Full-cycle profile for the hip-ankle line rotation bound (case B of hip_ankle_rotation_bound.py: talus rotates with the
tibia, calcaneus/forefoot fixed). Per key: theta needed to bring the knee centre onto the foot axis (offset 0 mm; not a target
tolerance, only a reference), and the largest theta in 0.5 deg steps (<= 12 deg) keeping talus-calcaneus, talus-navicular and
calcaneus-fibula signed gaps >= 0 (other B witnesses are unchanged by construction). Aggregates only.
Usage: python3 analysis/hip_ankle_rotation_profile.py [frames.json] [key step]"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
FR = sys.argv[1] if len(sys.argv) > 1 else 'results/squat_frames_glideBs3par.json'; STEP = int(sys.argv[2]) if len(sys.argv) > 2 else 10
sys.argv = [sys.argv[0], FR]
src = open(os.path.join(HERE, 'hip_ankle_rotation_bound.py')).read(); exec(compile(src[:src.index('ib = int(')], 'bound', 'exec'))
import numpy as np
rows = []
for i in list(range(0, len(F), STEP)) + [int(np.argmax([f['pelvis_drop_mm'] for f in F]))]:
    f = F[i]; Mt, Mf, Mta, Mc, Mff = M(f, 'tibia'), M(f, 'fibula'), M(f, 'talus'), M(f, 'calcaneus'), M(f, 'forefoot')
    H = np.array(f['pelvis']['hip_centre_right']); K = np.array(f['knee_centre_right']); Ac = tf(Mt @ np.linalg.inv(A0[0]), L.c[None])[0]; ax = Ac - H
    s = 1.0 if (tf(rot_about(ax, H, 0.01), K[None])[0] - K)[2] < 0 else -1.0
    off0 = foot_offset(f, K); per = (off0 - foot_offset(f, tf(rot_about(ax, H, s * np.radians(1)), K[None])[0]))
    need = off0 / per if per != 0 else float('nan')
    allow = 0.0; gmin0 = None
    for th in np.arange(0, 12.01, 0.5):
        R = rot_about(ax, H, s * np.radians(th))
        g = min(gap('talus', R @ Mta, 'calcaneus', Mc), gap('talus', R @ Mta, 'navicular', Mff), gap('calcaneus', Mc, 'fibula', R @ Mf, mb=mf))
        if gmin0 is None: gmin0 = g
        if g < 0: break
        allow = th
    rows.append((i, f['t'], f['pelvis_drop_mm'], off0, per, need, allow, off0 - per * min(max(need, 0), allow), gmin0))
    print('key %3d t %.3f drop %6.1f offset %6.1f mm | %.2f mm/deg | need %5.1f deg | allowed %4.1f deg | offset at min(need,allowed) %6.1f mm | gap0 %.2f' % rows[-1], flush=True)
r = np.array(rows)
d = r[:, 5] > r[:, 6]
print(f'keys {len(r)}: need exceeds allowed at {int(d.sum())}; max need {np.nanmax(r[:,5]):.1f} deg, min allowed among keys with need>0 {r[r[:,5]>0,6].min():.1f} deg; max residual offset {r[:,7].max():.1f} mm')
