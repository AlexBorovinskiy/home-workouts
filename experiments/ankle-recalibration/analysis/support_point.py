"""BALANCE-SUPPORT-01 (owner-approved 2026-12-09): physiological balance support point.
The legacy support point (results/squat_sym.json reference.comx0, 'where the v4 standing COM fell') lies at the very
back of the heel: in the r5 standing world the COM x is ~17 mm, the bony heel back ~28.5 mm, the heel plantar proxy
~52 mm, the talar dome ~76 mm, the MT heads 163-192 mm, the hallux tip ~249 mm (0 % of foot length).
In quiet standing the mean centre of pressure (= COM projection) lies at ~41-44 % of foot length from the hindmost
heel point (PMC5545985 Table 3). New support point: SUP = heel_back + SUPPORT_FL * (toe_tip - heel_back), measured along
the foot forward axis C.fwd in the rig frame, at heel height, on the same heel->forward line as the legacy point.
Foot length is BONY (calcaneus back -> hallux distal phalanx tip); skin adds a few mm at both ends (not modelled).
heel_back uses the calcaneus at the legacy standing (standing_v5c_knee2, A=-24); it moves < 1 mm with the stance change.
Env: SUPPORT_FL (fraction, unset -> legacy comx0)."""
import os, json
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, '..')

def support_point(C, HEEL, cx0, tf, mesh, standing_file='standing_v5c_knee2.json', A=-24.0):
    fl = os.environ.get('SUPPORT_FL')
    if fl is None:
        SUP = np.array([cx0, HEEL[1], 0.0]); SUP[2] = HEEL[2] + (cx0 - HEEL[0]) * C.fwd[2] / C.fwd[0]; return SUP, dict(mode='legacy', comx0=cx0)
    fl = float(fl)
    SV = [r for r in json.load(open(os.path.join(ROOT, 'results', standing_file)))['rows'] if r['A'] == A][0]['x']
    Tc = C.world3(SV['rot'], SV['stj'], SV['heel_roll'])[2]
    cal = tf(Tc, mesh('calcaneus', 'r').reshape(-1, 3))
    ph1 = tf(C.L.Tcal, np.load(os.path.join(ROOT, 'data_sym', 'foot', 'phalange_foot_1_r.npy')).astype(float).reshape(-1, 3))
    f = C.fwd / np.linalg.norm(C.fwd)
    back = float(((cal - HEEL) @ f).min()); tip = float(((ph1 - HEEL) @ f).max())
    s = back + fl * (tip - back)                            # signed distance from HEEL along fwd
    x = HEEL[0] + s * f[0]
    SUP = np.array([x, HEEL[1], 0.0]); SUP[2] = HEEL[2] + (x - HEEL[0]) * C.fwd[2] / C.fwd[0]
    return SUP, dict(mode='foot_length_fraction', fraction=fl, heel_back_from_HEEL_mm=back * 1000, toe_tip_from_HEEL_mm=tip * 1000,
                     foot_length_bony_mm=(tip - back) * 1000, legacy_comx0=cx0, legacy_fraction=float(((cx0 - HEEL[0]) / f[0] - back) / (tip - back)), new_x=float(x))
