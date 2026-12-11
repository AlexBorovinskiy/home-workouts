"""ANATOMY-ELBOW-01 (#3 7606104438), CLAUDE part, SYNTHETIC DIAGNOSTIC ONLY (no donor meshes, no literature angles imposed).
Input: TRAINER synthetic push-up elbow cycle (85474c2, docs/exercise-technique/push-up-elbow-cycle-v1.json): S, E, W per row,
axes x toward head, y up, z lateral, metres; wrist centre W fixed.
Chain kept separate: humerus -> ULNA (elbow flexion hinge, axis a_e = normal of the S-E-W plane) and ulna -> RADIUS (pronation
about a candidate axis p through the radial-head centre RH and the distal-ulnar-head centre DU), radius -> HAND (wrist extension
eps about the radiocarpal axis, deviation dlt about the palmar normal, both through W). Shoulder swivel psi rotates E about the
S-W line (segment lengths and W unchanged).
SYNTHETIC landmark placement (declared parameters, not anatomy): RH = E + RH_LAT * lateral_u, DU = W + DU_LAT * medial_u, in the
ulna frame (lateral_u = a_e oriented to world +z at t=0); placeholders until ENGINEER provides donor centres.
Hand bind at neutral (rho = eps = dlt = 0): hand long axis = forearm axis E->W continued distally, palm normal = anterior forearm
(supinated anatomical position). Target (planted hand): palm normal -y (palm toward floor), fingers +x (toward head).
Per row: solve [rho, eps, dlt, psi] minimising the palm-normal and finger-direction angular residuals with weak regularisation
(0.01/rad on eps, dlt, psi; none on rho); warm start from the previous row (continuity reported).
Baseline: rigid forearm (rho = 0, hand on the ulna). Negative control: radius alone rotated +10 deg about p at the solved pose,
elbow/wrist centres fixed -> palm residual must change (radius-hand coupling present).
Reported: angles, angular residuals, RH/DU centre offsets (radius rotation about p leaves both on the axis: 0 by construction,
reported as a consistency check), step continuity. Regional gaps: NOT AVAILABLE (no surfaces in a synthetic fixture).
Run: python3 forearm_synthetic.py CYCLE.json -> forearm_synthetic.json"""
import sys, json
import numpy as np
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation as Rot
RH_LAT, DU_LAT = 0.020, 0.012   # m, synthetic placeholders (declared, not measured)
unit = lambda v: v / np.linalg.norm(v)
def R(axis, deg): return Rot.from_rotvec(np.radians(deg) * unit(axis)).as_matrix()
D = json.load(open(sys.argv[1])); rows = D['rows']
N_T, L_T = np.array([0, -1.0, 0]), np.array([1.0, 0, 0])
ang = lambda a, b: float(np.degrees(np.arccos(np.clip(unit(a) @ unit(b), -1, 1))))
lat0 = None
def frames(S, E, W, psi):
    ax = unit(W - S); E = S + R(ax, psi) @ (E - S)
    fwd = unit(W - E); ae = unit(np.cross(S - E, W - E))
    global lat0
    if lat0 is None: lat0 = np.sign(ae[2]) or 1.0
    lat = ae * lat0; ant = unit((S - E) - ((S - E) @ fwd) * fwd)     # anterior forearm faces the humerus in flexion
    return E, fwd, lat, ant
def hand(S, E, W, x, rigid=False, extra_rho=0.0):
    rho, eps, dlt, psi = x; E, fwd, lat, ant = frames(S, E, W, psi)
    RH = E + RH_LAT * lat; DU = W - DU_LAT * lat; p = unit(DU - RH)
    Rr = np.eye(3) if rigid else R(p, rho + extra_rho)              # ulna -> radius (pronation about p)
    l0, n0 = Rr @ fwd, Rr @ ant; side = unit(np.cross(n0, l0))      # radius-fixed wrist axes
    Rw = R(n0, dlt) @ R(side, eps)                                   # extension about the radiocarpal (side) axis, deviation about the palm normal
    return Rw @ l0, Rw @ n0, dict(RH=RH, DU=DU, p=p, RH_moved=RH + Rr @ (RH - RH) , DU_moved=RH + Rr @ (DU - RH), E=E)
def solve(r, x0, rigid=False):
    S, E, W = (np.array(r[k]) for k in ('S', 'E', 'W'))
    def res(x):
        l, n, _ = hand(S, E, W, x, rigid)
        return [np.radians(ang(n, N_T)), np.radians(ang(l, L_T)), 0.01 * np.radians(x[1]), 0.01 * np.radians(x[2]), 0.01 * np.radians(x[3])]
    if rigid:
        f = lambda y: res(np.r_[0.0, y]); y = least_squares(f, x0[1:]).x; x = np.r_[0.0, y]
    else: x = least_squares(res, x0).x
    l, n, g = hand(S, E, W, x, rigid); return x, ang(n, N_T), ang(l, L_T), g
out = []; x = np.array([90.0, 60.0, 0.0, 0.0]); xb = x.copy()
for r in rows:
    x, rn, rl, g = solve(r, x); xb, bn, bl, _ = solve(r, xb, rigid=True)
    S, E, W = (np.array(r[k]) for k in ('S', 'E', 'W'))
    ln, nn, _ = hand(S, E, W, x, extra_rho=10.0)
    out.append(dict(t=r['t'], flex=r['f'], rho_pronation_deg=float(x[0]), wrist_ext_deg=float(x[1]), wrist_dev_deg=float(x[2]), swivel_deg=float(x[3]),
                    resid_palm_deg=rn, resid_fingers_deg=rl, rigid=dict(wrist_ext_deg=float(xb[1]), wrist_dev_deg=float(xb[2]), swivel_deg=float(xb[3]), resid_palm_deg=bn, resid_fingers_deg=bl),
                    negative_control_rho_plus10=dict(resid_palm_deg=ang(nn, N_T), resid_fingers_deg=ang(ln, L_T)),
                    RH_offset_mm=float(np.linalg.norm(g['RH_moved'] - g['RH']) * 1e3), DU_offset_mm=float(np.linalg.norm(g['DU_moved'] - g['DU']) * 1e3)))
st = lambda k: max(abs(out[i][k] - out[i - 1][k]) for i in range(1, len(out)))
summ = dict(max_resid_palm_deg=max(o['resid_palm_deg'] for o in out), max_resid_fingers_deg=max(o['resid_fingers_deg'] for o in out),
            rigid_max_resid_palm_deg=max(o['rigid']['resid_palm_deg'] for o in out), rigid_max_resid_fingers_deg=max(o['rigid']['resid_fingers_deg'] for o in out),
            negctl_min_resid_palm_deg=min(o['negative_control_rho_plus10']['resid_palm_deg'] for o in out),
            ranges={k: [min(o[k] for o in out), max(o[k] for o in out)] for k in ('rho_pronation_deg', 'wrist_ext_deg', 'wrist_dev_deg', 'swivel_deg')},
            max_step_deg={k: st(k) for k in ('rho_pronation_deg', 'wrist_ext_deg', 'wrist_dev_deg', 'swivel_deg')},
            max_RH_DU_offset_mm=max(max(o['RH_offset_mm'], o['DU_offset_mm']) for o in out))
print(json.dumps(summ, indent=1))
json.dump(dict(schema='claude-forearm-synthetic/1', classification='synthetic diagnostic, not measured, not a gate', input=dict(commit='85474c236a480b6b51ba85fa3f4bda51fcc81b05', file='docs/exercise-technique/push-up-elbow-cycle-v1.json'),
               synthetic_parameters=dict(RH_LAT_m=RH_LAT, DU_LAT_m=DU_LAT, targets=dict(palm_normal=N_T.tolist(), fingers=L_T.tolist())), regional_gaps='not available: no surfaces in the synthetic fixture',
               summary=summ, rows=out), open('forearm_synthetic.json', 'w'), indent=1)
