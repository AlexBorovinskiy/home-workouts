"""ANKLE-FITAXIS-01 step 1 (ANATOMY 2.0 #3 7578214105): identical stance-relative angular samples, selected vs fit axis
direction (fit = family yaw=tilt=0 cylinder fit, selected centre kept, bind identical at the control stance rot r0).
Other DOFs fixed at the control stance (stj, Chopart, knee); TC_SPACE/GLIDE as in the control (env).
Per sample: talus->tibia signed gaps in four tibial quadrants (anterior/posterior by tibial AP = axis x shaft, medial/lateral
by the selected axis), minimum and area-agnostic p05 over a FIXED talar ROI (talus vertices within 4 mm of the tibia at
stance), nearest-point location, talus->fibula clearance, and signed knee displacement relative to the foot long axis
(knee centre minus heel, along C.lat, as in standing_v5c 'KOF').
Run: TC_SPACE_MM=1 TC_GLIDE_MM=2 STANDING_FILE=standing_v5c_knee2_fl0.42_tc.json python3 analysis/fitaxis_sweep.py"""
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
os.environ['TC_AXIS_R0'] = repr(r0)
def surf(P):
    P = P.reshape(-1, 3); tri = P.reshape(-1, 3, 3); q = np.round(P * 1e6).astype(np.int64)
    u, inv = np.unique(q, axis=0, return_inverse=True); inv = inv.ravel(); V = u / 1e6
    fn = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]); N = np.zeros_like(V)
    for j in range(3): np.add.at(N, inv[j::3], fn)
    N /= np.linalg.norm(N, axis=1, keepdims=True) + 1e-15; return V, N, cKDTree(V)
TAL = surf(mesh('talus', 'r')); TIB = surf(mesh('tibia', 'r')); FIB = surf(mesh('fibula', 'r'))
def signed(Va, Ma, B, Mb):
    X = (Va @ Ma[:3, :3].T + Ma[:3, 3] - Mb[:3, 3]) @ Mb[:3, :3]; d, j = B[2].query(X)
    sd = np.einsum('ij,ij->i', X - B[0][j], B[1][j]); return np.where(sd < 0, -d, d) * 1000, X
shaft = (lambda TW: (lambda c: (lambda a: a if a[1] > 0 else -a)(np.linalg.svd(TW - c, full_matrices=False)[2][0]))(TW.mean(0)))(mesh('tibia', 'r').reshape(-1, 3))
ML = C.L.ax - (C.L.ax @ shaft) * shaft; ML /= np.linalg.norm(ML); AP = np.cross(ML, shaft)
lat_sign = 1 if ML[2] > 0 else -1          # right leg: +z lateral
os.environ['TC_AXIS'] = 'selected'
T0 = C.rel3(r0, phi0, psi0)[0]; d0, X0 = signed(TAL[0], T0, TIB, C.A0[0]); ROI = np.where(d0 <= 4.0)[0]
cen = (X0[ROI]).mean(0)
quad = {}
for i in ROI:
    v = X0[i] - cen; a = v @ AP; m = (v @ ML) * lat_sign
    quad.setdefault(('anterior' if a > 0 else 'posterior') + '_' + ('lateral' if m > 0 else 'medial'), []).append(i)
quad = {k: np.array(v) for k, v in quad.items()}
# AP sign check: anterior = toward the talar head (navicular side)
head = (mesh('talus', 'r').reshape(-1, 3) @ T0[:3, :3].T + T0[:3, 3])
rows = []
for axis in ('selected', 'fit'):
    os.environ['TC_AXIS'] = axis
    for dlt in (-10, -5, 0, 5, 10, 15, 20, 25, 30, 35, 40):
        tal, cal, fore = C.rel3(r0 + dlt, phi0, psi0); d, X = signed(TAL[0][ROI], tal, TIB, C.A0[0]); dq = {}
        dall = np.full(len(TAL[0]), np.nan); dall[ROI] = d
        for k, idx in quad.items():
            v = dall[idx]; j = idx[np.nanargmin(v)]; dq[k] = dict(min=float(np.nanmin(v)), p05=float(np.nanpercentile(v, 5)))
        jmin = ROI[np.argmin(d)]; loc = X[np.argmin(d)] - cen
        df, _ = signed(TAL[0], tal, FIB, C.fib_ref(r0 + dlt))
        s_ = state2(C, r0 + dlt, phi0, psi0, f0, 0.0); kof = float((s_['K'] - HEEL) @ C.lat * 1000)
        rows.append(dict(axis=axis, delta=dlt, rot=r0 + dlt, clinical=float(C.J.clinical(tal)), quad=dq, min=float(d.min()),
                         nearest=dict(ap_mm=float(loc @ AP * 1000), ml_lateral_mm=float(loc @ ML * lat_sign * 1000), up_mm=float(loc @ shaft * 1000)),
                         fibula_min=float(df.min()), knee_lat_vs_foot_axis_mm=kof, shank=[float(x) for x in shank(C, s_['Tt'])]))
        r = rows[-1]; print('%-8s d=%+3d clin %6.1f | min %5.2f AL %5.2f AM %5.2f PL %5.2f PM %5.2f | nearest AP %+5.1f ML %+5.1f | fib %5.2f | knee lat %+6.1f mm | shank sag %5.1f front %5.1f' % (
            axis, dlt, r['clinical'], r['min'], dq.get('anterior_lateral', {}).get('min', np.nan), dq.get('anterior_medial', {}).get('min', np.nan), dq.get('posterior_lateral', {}).get('min', np.nan), dq.get('posterior_medial', {}).get('min', np.nan),
            r['nearest']['ap_mm'], r['nearest']['ml_lateral_mm'], r['fibula_min'], kof, r['shank'][0], r['shank'][1]))
json.dump(dict(schema='claude-fitaxis-sweep/1', standing_file=SF, r0=r0, stance=st, tc_space_mm=os.environ.get('TC_SPACE_MM', '0'), tc_glide_mm=os.environ.get('TC_GLIDE_MM', '0'),
               axis_selected=C.L.ax.tolist(), axis_fit=C.tc_axis_fit().tolist(), centre=C.L.c.tolist(), angle_deg=float(np.degrees(np.arccos(np.clip(C.tc_axis_fit() @ C.L.ax, -1, 1)))),
               roi_vertices=int(len(ROI)), quadrant_vertices={k: int(len(v)) for k, v in quad.items()}, frames='tibia-fixed (A0[0]) donor-symmetric frame; AP = selected axis x tibial shaft, positive anterior',
               rows=rows), open(os.path.join(ROOT, 'results', 'fitaxis_sweep.json'), 'w'), indent=1)
