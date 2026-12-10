"""ANATOMY-ANKLE-01B fixed-angle sweep (ANATOMY 2.0 #3 7579510946): 2 x 4 factorial, talocrural axis direction
selected/fit x rigid lateral fibular excursion 0/0.25/0.5/1.0 mm along the tibial anatomical ML (outward), zero at stance,
ramp s=3u^2-2u^3, u=clamp(dTC/30deg,0,1). Fibula moves only (chain3.fib_exc); talus/tibia transforms are checked unchanged.
Other DOFs fixed at the control stance (standing_v5c_knee2_fl0.42_tc.json), TC_SPACE/GLIDE from env (control 1/2 mm).
Per sample: actual fibular excursion (mm, along ML and total), talus-fibula signed min/p05 (whole talus vs whole fibula),
talus-tibia min (must equal the zero-amplitude value), distal and proximal tibiofibular signed min/p05/median
(fibula vertices within 60 mm of each fibular end vs tibia), knee offset vs foot long axis (C.lat, unchanged).
Run: TC_SPACE_MM=1 TC_GLIDE_MM=2 python3 analysis/fibexc_sweep.py  -> results/fibexc_sweep.json"""
import os, sys, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); ROOT = os.path.join(HERE, '..')
os.environ.setdefault('ANKLE_DATA', os.path.join(ROOT, 'data_sym'))
import chain as _chain
_chain.STJ_CHOICE['r'] = [-0.862, -0.5, 0.088]
from squat_sym import *
from scipy.spatial import cKDTree
C, _, _ = setup(); HEEL = tf(C.L.Tcal, C.heel_local)
SF = os.environ.get('STANDING_FILE', 'standing_v5c_knee2_fl0.42_tc.json')
st = json.load(open(os.path.join(ROOT, 'results', SF)))['rows'][0]['x']; r0 = st['rot']; phi0, psi0, f0 = st['stj'], st['heel_roll'], st['knee_f']
os.environ['TC_AXIS_R0'] = repr(r0); os.environ['FIB_EXC_R0'] = repr(r0)
def surf(P):
    P = P.reshape(-1, 3); tri = P.reshape(-1, 3, 3); q = np.round(P * 1e6).astype(np.int64)
    u, inv = np.unique(q, axis=0, return_inverse=True); inv = inv.ravel(); V = u / 1e6
    fn = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]); N = np.zeros_like(V)
    for j in range(3): np.add.at(N, inv[j::3], fn)
    N /= np.linalg.norm(N, axis=1, keepdims=True) + 1e-15; return V, N, cKDTree(V)
TAL = surf(mesh('talus', 'r')); TIB = surf(mesh('tibia', 'r')); FIB = surf(mesh('fibula', 'r'))
def signed(Va, Ma, B, Mb):
    X = (Va @ Ma[:3, :3].T + Ma[:3, 3] - Mb[:3, 3]) @ Mb[:3, :3]; d, j = B[2].query(X)
    sd = np.einsum('ij,ij->i', X - B[0][j], B[1][j]); return np.where(sd < 0, -d, d) * 1000
ml, sh = C.tib_ml()
fy = (FIB[0] - FIB[0].mean(0)) @ sh; DIST = fy < fy.min() + 0.06; PROX = fy > fy.max() - 0.06
def stats(v): return dict(min=float(v.min()), p05=float(np.percentile(v, 5)), median=float(np.median(v)))
rows = []
DEL = [0, 10, 20, 25, 28, 30, 35, 40]
for axis in ('selected', 'fit'):
    os.environ['TC_AXIS'] = axis
    for amp in (0.0, 0.25, 0.5, 1.0):
        os.environ['FIB_EXC_MM'] = repr(amp)
        for dl in DEL:
            rot = r0 + dl; tal = C.rel3(rot, phi0, psi0)[0]; Mf = C.fib_ref(rot)
            os.environ['FIB_EXC_MM'] = '0'; Mf0 = C.fib_ref(rot); tal0 = C.rel3(rot, phi0, psi0)[0]; os.environ['FIB_EXC_MM'] = repr(amp)
            exc = (Mf[:3, 3] - Mf0[:3, 3]) * 1000
            tf_ = signed(TAL[0], tal, FIB, Mf); tt = signed(TAL[0], tal, TIB, C.A0[0])
            dtf = signed(FIB[0][DIST], Mf, TIB, C.A0[0]); ptf = signed(FIB[0][PROX], Mf, TIB, C.A0[0])
            s_ = state2(C, rot, phi0, psi0, f0, 0.0)
            rows.append(dict(axis=axis, amp_mm=amp, delta=dl, excursion_ml_mm=float(exc @ ml), excursion_total_mm=float(np.linalg.norm(exc)),
                             talus_unchanged_max_abs=float(np.abs(tal - tal0).max()), fib_rot_unchanged_max_abs=float(np.abs(Mf[:3, :3] - Mf0[:3, :3]).max()),
                             talus_fibula=stats(tf_), talus_tibia_min=float(tt.min()), distal_tibiofibular=stats(dtf), proximal_tibiofibular=stats(ptf),
                             knee_lat_vs_foot_axis_mm=float((s_['K'] - HEEL) @ C.lat * 1000)))
            r = rows[-1]
            print('%-8s amp %.2f d=%2d exc %.3f | tal-fib min %5.2f p05 %5.2f | tal-tib %5.2f | dist TF min %5.2f p05 %5.2f | prox TF min %5.2f | knee %+6.1f' % (
                axis, amp, dl, r['excursion_ml_mm'], r['talus_fibula']['min'], r['talus_fibula']['p05'], r['talus_tibia_min'], r['distal_tibiofibular']['min'], r['distal_tibiofibular']['p05'], r['proximal_tibiofibular']['min'], r['knee_lat_vs_foot_axis_mm']))
json.dump(dict(schema='claude-fibexc-sweep/1', r0=r0, stance=st, standing_file=SF, tc_space_mm=os.environ.get('TC_SPACE_MM', '0'), tc_glide_mm=os.environ.get('TC_GLIDE_MM', '0'),
               tibial_ml_outward=ml.tolist(), tibial_shaft=sh.tolist(), ramp='s=3u^2-2u^3, u=clamp((rot-r0)/30,0,1)', frames='tibia-fixed A0[0] right-derived symmetric frame',
               end_regions_mm=60, rows=rows), open(os.path.join(ROOT, 'results', 'fibexc_sweep.json'), 'w'), indent=1)
