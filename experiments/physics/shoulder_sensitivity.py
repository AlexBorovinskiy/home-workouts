"""SHOULDER-01 pre-check (no anatomy assumed): how far can the ARM ANCHOR move from the current proxy shoulder before the
B-s3soft+lp2 squat loses COP feasibility? The anchor is shifted by (da, du) in the thorax frame (da anterior, du along the
trunk axis up), arm schedule and all other parts unchanged; full articulated COP (fullbody_cop, both spin brackets).
This is a sensitivity map, not a GH0 estimate: the actual GH0 offset is unknown until ANATOMY's labels are accepted."""
import os, sys, json, numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import fullbody_cop as FB, foot_contact as FC
FR, LPF = 'squat_frames_glideBs3soft.json', 'lumbopelvic_glideBs3soft_lp2.json'
D = json.load(open(os.path.join(FB.AR, 'results', FR))); floor = D['floor']['y_m']
F = FB.expand_hold(D['frames']); L = FB.expand_hold(json.load(open(os.path.join(FB.AR, 'results', LPF)))['rows']['candidate'])
_pos = FB.positions
def run(da, du, spin):
    def patched(F_, L_):
        P, ang, I = _pos(F_, L_); up = -ang['upper']                     # ang['upper'] = -radians(up)
        u = np.c_[np.sin(up), np.cos(up)]; n = np.c_[np.cos(up), -np.sin(up)]
        P = dict(P); P['arms'] = P['arms'] + da * n + du * u; return P, ang, I
    FB.positions = patched
    try: xc, fz, _ = FB.cop(F, L, floor, spin)
    finally: FB.positions = _pos
    inf = 0; mm = []
    for i, f in enumerate(F):
        pts = FC.supports(f); iv, _, _ = FC.family(pts, fz[i] / 2, xc[i])
        if iv is None: inf += 1; continue
        mm.append(max(FC.margin(pts, xc[i], z) for z in np.linspace(min(pts[:, 2]), max(pts[:, 2]), 201)) * 1000)
    return inf, min(mm) if mm else None
if __name__ == '__main__':
    out = dict(frames=FR, lumbopelvic=LPF, note=__doc__, grid=[])
    for spin in (False, True):
        base = run(0, 0, spin); print('spin', spin, 'base', base)
        for da in (-0.10, -0.05, 0.0, 0.05, 0.10):
            for du in (-0.10, -0.05, 0.0, 0.05, 0.10):
                inf, m = run(da, du, spin); out['grid'].append(dict(spin_upper=spin, da_m=da, du_m=du, infeasible=inf, min_margin_mm=m)); print(spin, da, du, inf, None if m is None else round(m, 2))
    json.dump(out, open(os.path.join(HERE, 'results', 'shoulder_sensitivity_glideBs3soft_lp2.json'), 'w'), indent=1)
