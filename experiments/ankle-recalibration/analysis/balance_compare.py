"""BALANCE-SUPPORT-01: compare the legacy control (r5, support at -5 % foot length) with re-solved squats whose balance
support point is at SUPPORT_FL of the bony foot length. Inputs per variant: squat_frames_v5d_<rev>.json + lumbopelvic_<rev>.json.
Outputs results/balance_compare.json (metrics) and results/balance_compare_side.png (side view, stance and bottom).
Run: python3 analysis/balance_compare.py"""
import os, sys, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); ROOT = os.path.join(HERE, '..')
os.environ.setdefault('ANKLE_DATA', os.path.join(ROOT, 'data_sym'))
import numpy as np
import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
from squat_sym import mesh
V = [('control r5 (legacy, -5 % FL)', 'squat_frames_v5d_r5.json', 'lumbopelvic_r5.json', 'squat_v5_A-24_knee2_dense_hz.json'),
     ('FL 25 %', 'squat_frames_v5d_r6_fl0.25.json', 'lumbopelvic_r6_fl0.25.json', 'squat_v5_A-24_knee2_dense_hz_fl0.25.json'),
     ('FL 42 %', 'squat_frames_v5d_r6_fl0.42.json', 'lumbopelvic_r6_fl0.42.json', 'squat_v5_A-24_knee2_dense_hz_fl0.42.json')]
V += [tuple(x.split(',')) for x in os.environ.get('EXTRA', '').split(';') if x]
mat = lambda v: np.array(v, float).reshape(4, 4).T
FOOT = os.path.join(ROOT, 'data_sym', 'foot')
FB = ['navicular', 'cuboid', 'medial_cuneiform', 'intermediate_cuneiform', 'lateral_cuneiform'] + ['metatarsal_%d' % i for i in range(1, 6)] + ['phalange_foot_%d' % i for i in range(1, 6)]
LOC = {n: mesh(n, 'r').reshape(-1, 3)[::25] for n in ['tibia', 'fibula', 'talus', 'calcaneus']}
LOC.update({n: np.load(os.path.join(ROOT, 'data', 'vhm', n + '_right_world.npy')).astype(float).reshape(-1, 3)[::25] for n in ['femur', 'patella']})
LOC.update({n: np.load(os.path.join(FOOT, n + '_r.npy')).astype(float).reshape(-1, 3)[::25] for n in FB})
def pts(fr):
    B = fr['bones_right']; out = []
    for n, P in LOC.items():
        M = mat(B['forefoot'] if n in FB else B[n]); out.append(P @ M[:3, :3].T + M[:3, 3])
    return np.vstack(out)
res = {}; fig, axs = plt.subplots(2, len(V), figsize=(5.2 * len(V), 10), sharex=True, sharey=True)
for j, (lab, ff, lf, sf) in enumerate(V):
    F = json.load(open(os.path.join(ROOT, 'results', ff)))['frames']; L = json.load(open(os.path.join(ROOT, 'results', lf))); S = json.load(open(os.path.join(ROOT, 'results', sf)))
    rows = L['rows']['candidate']; summ = L['summary']['candidate']
    P0 = pts(F[0]); cal = mat(F[0]['bones_right']['calcaneus']); heel_back = (LOC['calcaneus'] @ cal[:3, :3].T + cal[:3, 3])[:, 0].min()
    FF = mat(F[0]['bones_right']['forefoot']); toe = (LOC['phalange_foot_1'] @ FF[:3, :3].T + FF[:3, 3])[:, 0].max()
    com_x = F[0]['com'][0]; fl = (com_x - heel_back) / (toe - heel_back)
    ib = int(np.argmax([f['pelvis_drop_mm'] for f in F])); jb = F[ib]['joints']; j0 = F[0]['joints']
    res[lab] = dict(frames=ff, support=S.get('support'), com_x_mm=com_x * 1000, com_fraction_of_bony_foot_length=fl, heel_back_x_mm=heel_back * 1000, toe_tip_x_mm=toe * 1000,
                    pelvis_drop_bottom_mm=F[ib]['pelvis_drop_mm'], frames_n=len(F), knee_flex_bottom_deg=jb['knee_flex_deg'], hip_flex_bottom_deg=summ['hip_flex_bottom_deg'], shank_incl_stance_deg=j0['shank_inclination_deg'], shank_incl_bottom_deg=jb['shank_inclination_deg'],
                    talocrural_rot_bottom_deg=jb['talocrural_rot_deg'], calcaneal_eversion_bottom_deg=jb.get('calcaneal_eversion_deg'), trunk_up_bottom_deg=summ['trunk_up_bottom_deg'], pelvis_bottom_deg=summ['pelvis_bottom_deg'], lumbar_bottom_deg=summ['lumbar_bottom_deg'],
                    max_com_residual_mm=summ['max_com_residual_mm'], foot_min_gap_min_mm=min(f['foot_min_gap_mm'] for f in F), deepest_stage2=S['deepest'])
    for i, fi in enumerate((0, ib)):
        ax = axs[i, j]; P = pts(F[fi]); ax.scatter(P[:, 0] * 1000, P[:, 1] * 1000, s=0.3, c='0.45')
        r = rows[fi]; chain = np.array([F[fi]['pelvis']['hip_centre_right'][:2], r['S1'][:2], r['L1'][:2], r['shoulder'][:2], r['hand'][:2]]) * 1000
        ax.plot(chain[:, 0], chain[:, 1], '-o', c='#2a6f97', ms=3, lw=1.5)
        c = np.array(F[fi]['com'][:2]) * 1000; ax.plot([c[0], c[0]], [c[1], -945], ':', c='#c1121f', lw=1); ax.plot(*c, 'o', c='#c1121f', ms=6)
        ax.plot([heel_back * 1000, toe * 1000], [-950, -950], '-', c='k', lw=3)
        ax.set_aspect('equal'); ax.set_title('%s — %s\nCOM x = %.0f mm (%.0f %% FL)' % (lab, 'stance' if fi == 0 else 'bottom', c[0], 100 * (c[0] / 1000 - heel_back) / (toe - heel_back)), fontsize=9)
        ax.axhline(-950, c='0.8', lw=0.5)
plt.tight_layout(); plt.savefig(os.path.join(ROOT, 'results', 'balance_compare_side.png'), dpi=110)
json.dump(res, open(os.path.join(ROOT, 'results', 'balance_compare.json'), 'w'), indent=1, default=float)
for k, v in res.items(): print(k, {a: (round(b, 1) if isinstance(b, float) else b) for a, b in v.items() if a not in ('support', 'deepest_stage2', 'frames')})
