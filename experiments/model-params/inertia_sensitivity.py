"""MASTER-PLAN-01 §08 (Claude): which body-segment parameters matter for the B squat, and how Rajagopal 2023 masses compare with
de Leva (1996) male fractions. Uses the public par B kinematics (squat_frames_glideBs3par.json on this branch) and the generic
Rajagopal 2023 body masses/inertias (read from the local opensim-models checkout). Hold-aware: the stored keys jump from t=2.0 to
2.5698 s and the hold 2.0-2.5 s is inserted explicitly (linear interpolation across it would invent an acceleration spike).
Estimates only - no muscle forces, no donor masses. Usage: python3 inertia_sensitivity.py /path/to/Models/Rajagopal"""
import json, os, sys
import numpy as np
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
FRAMES = os.path.join(HERE, '..', 'ankle-recalibration', 'results', 'squat_frames_glideBs3par.json')
DE_LEVA_MALE = {'head_trunk': 0.0694 + 0.4346, 'thigh': 0.1416, 'shank': 0.0433, 'foot': 0.0137, 'upper_arm': 0.0271,
                'forearm': 0.0162, 'hand': 0.0061}   # de Leva 1996, J Biomech 29:1223, adjusted Zatsiorsky-Seluyanov, mass/body mass


def rajagopal(d):
    r = ET.parse(os.path.join(d, 'RajagopalLaiUhlrich2023.osim')).getroot()
    B = {b.get('name'): dict(m=float(b.find('mass').text), com=[float(x) for x in b.find('mass_center').text.split()],
                             I=[float(x) for x in b.find('inertia').text.split()]) for b in r.iter('Body')}
    T = sum(b['m'] for b in B.values())
    grp = {'head_trunk': ['pelvis', 'torso'], 'thigh': ['femur_r'], 'shank': ['tibia_r', 'patella_r'],
           'foot': ['talus_r', 'calcn_r', 'toes_r'], 'upper_arm': ['humerus_r'], 'forearm': ['ulna_r', 'radius_r'], 'hand': ['hand_r']}
    frac = {k: sum(B[n]['m'] for n in v) / T for k, v in grp.items()}
    return B, T, {k: dict(rajagopal2023=round(frac[k], 4), de_leva_male=DE_LEVA_MALE[k],
                          diff_pct=round(100 * (frac[k] - DE_LEVA_MALE[k]) / DE_LEVA_MALE[k], 1)) for k in grp}


def sensitivity(B):
    d = json.load(open(FRAMES)); F = d['frames']; t = np.array([f['t'] for f in F])
    i2 = int(np.where(t == 2.0)[0][0])
    def hold(x):
        return np.insert(t, i2 + 1, 2.5), np.insert(x, i2 + 1, x[i2])
    def sag(name):
        return np.unwrap([np.arctan2(-M[0, 1], M[1, 1]) for M in (np.array(f['bones_right'][name]).reshape(4, 4).T for f in F)])
    def acc(x):
        tt, xx = hold(np.asarray(x, float)); v = np.diff(xx) / np.diff(tt); tm = (tt[1:] + tt[:-1]) / 2
        return np.abs(np.diff(v) / np.diff(tm))
    out = {}
    a = acc([f['com'][1] for f in F])
    out['com_vertical'] = dict(acc_p99=round(float(np.percentile(a, 99)), 3), acc_max=round(float(a.max()), 3),
                               fraction_of_g_max=round(float(a.max() / 9.81), 4))
    for seg, x, body, lever in (('thigh', sag('femur'), 'femur_r', 0.17), ('shank', sag('tibia'), 'tibia_r', 0.1867),
                                ('trunk', np.radians([f['pelvis']['trunk_pitch_deg'] for f in F]), 'torso', 0.32)):
        a = acc(x); Izz = B[body]['I'][2]; m = B[body]['m']; p = float(np.percentile(a, 99))
        out[seg] = dict(alpha_p99=round(p, 3), I_alpha_p99_Nm=round(Izz * p, 3), own_weight_lever_Nm=round(m * 9.81 * lever, 2),
                        ratio=round(Izz * p / (m * 9.81 * lever), 4))
    return out


if __name__ == '__main__':
    B, T, frac = rajagopal(sys.argv[1])
    res = dict(rajagopal_total_mass_kg=T, mass_fractions=frac, dynamics=sensitivity(B),
               note='Generic model masses scaled to 75.337 kg; donor body mass not established. Estimates, not forces.')
    json.dump(res, open(os.path.join(HERE, 'inertia_sensitivity.json'), 'w'), indent=1); print(json.dumps(res, indent=1))
