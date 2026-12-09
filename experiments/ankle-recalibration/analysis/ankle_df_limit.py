"""BALANCE-SUPPORT-01 / option (c) diagnostic for ANATOMY: what stops ankle dorsiflexion in the model.
Walks the legacy squat stage-1 path (squat_v5_A-24_knee2_dense_hz.json, heels down) and, per keyframe, reports the
talocrural rotation, clinical DF angle, shank inclination from vertical, and the closest tibia-talus / fibula-talus points
(signed, mm) with their location on the talus (anterior-posterior position relative to the dome centre, mm along the
foot axis) - i.e. whether the limit is the anterior tibial lip on the talar neck (bony impingement) or the mortise.
Writes results/ankle_df_limit.json. Run: python3 analysis/ankle_df_limit.py"""
import os, sys, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); ROOT = os.path.join(HERE, '..')
os.environ.setdefault('ANKLE_DATA', os.path.join(ROOT, 'data_sym'))
import chain as _chain
_chain.STJ_CHOICE['r'] = [-0.862, -0.5, 0.088]
from squat_sym import *
from scipy.spatial import cKDTree
C, _, _ = setup()
SRC = json.load(open(os.path.join(ROOT, 'results', 'squat_v5_A-24_knee2_dense_hz.json'))); SV = SRC['standing']
TAL = mesh('talus', 'r').reshape(-1, 3)[::3]; TIB = mesh('tibia', 'r').reshape(-1, 3); TIB = TIB[TIB[:, 1] < TIB[:, 1].min() + 0.06][::2]
FIB = mesh('fibula', 'r').reshape(-1, 3); FIB = FIB[FIB[:, 1] < FIB[:, 1].min() + 0.06][::2]
dome0 = None; rows = []
for r in SRC['stage1'][::4] + [SRC['stage1'][-1]]:
    rot = SV['rot'] + r['k']; Tt, Ta, Tc, W = C.world3(rot, r['stj'], r['heel_roll']); Mf = W @ C.fib_ref(rot)
    A = tf(Ta, TAL); B = tf(Tt, TIB); Fb = tf(Mf, FIB)
    d, j = cKDTree(B).query(A); i = int(np.argmin(d)); df, jf = cKDTree(Fb).query(A); k = int(np.argmin(df))
    dome = A[A[:, 1] > A[:, 1].max() - 0.008].mean(0)
    g = C.gaps3(rot, r['stj'], r['heel_roll'])
    rows.append(dict(k=r['k'], talocrural_rot=float(rot), clinical_df=float(C.J.clinical(C.rel3(rot, r['stj'], r['heel_roll'])[0])), shank_incl=r['shank'], gap_tibia=g['tibia'], gap_fibula=g['fibula'],
                     closest_tibia_talus_mm=float(d[i] * 1000), contact_ap_from_dome_mm=float((A[i] - dome) @ C.fwd * 1000), contact_height_above_dome_mm=float((A[i] - dome)[1] * 1000),
                     closest_fibula_talus_mm=float(df[k] * 1000), limiter=r['limiter'], min_gap=r['min_gap']))
last = rows[-1]
json.dump(dict(source='squat_v5_A-24_knee2_dense_hz.json stage1 (legacy control path)', rows=rows,
               note='contact_ap_from_dome_mm > 0 = anterior of the talar dome centre along the foot axis (talar neck side)'), open(os.path.join(ROOT, 'results', 'ankle_df_limit.json'), 'w'), indent=1)
for x in rows[::3] + [last]: print({a: (round(b, 2) if isinstance(b, float) else b) for a, b in x.items()})
