"""Talocrural axis provenance and line-location comparison (Anatomy #8104542571). Aggregates only; no coordinates printed.
In the tibia-local frame of the atlas zero pose A0[0]: the B axis = fitted cylinder DIRECTION through the SELECTED centre
(chain3.tc_rot with TC_AXIS=fit). Compares the selected line, the fitted cylinder line and a fitted cone on the same
trochlea point set (talus vertices within maxgap of the distal tibia, normals facing tibia +y), with k-fold held-out residuals
and sensitivity to the point-selection threshold. Usage (from experiments/ankle-recalibration): python3 analysis/tc_axis_provenance.py [side]
Needs private donor data in data_sym/ (not in git). Geometric diagnostic only: not a registered facet, not a dynamic or squat axis."""
import hashlib, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
os.environ.setdefault('ANKLE_DATA', os.path.join(HERE, '..', 'data_sym'))
import numpy as np
from scipy.optimize import least_squares
import fitaxis as F
from stance import Leg

side = sys.argv[1] if len(sys.argv) > 1 else 'r'
D = os.environ['ANKLE_DATA']
for f in (f'talus_{side}.npy', f'tibia_{side}.npy', 'atlas-data.json'):
    print('input', f, hashlib.sha256(open(os.path.join(D, f), 'rb').read()).hexdigest())
L = Leg(side); A0 = L.A0; Ti = np.linalg.inv(A0[0])
loc_p = lambda p: Ti[:3, :3] @ p + Ti[:3, 3]
loc_v = lambda v: F.unit(Ti[:3, :3] @ v)
unit = F.unit


def line_dist(a1, c1, a2, c2):   # distance between two lines (point c, direction a)
    n = np.cross(a1, a2)
    return abs((c2 - c1) @ n) / np.linalg.norm(n) if np.linalg.norm(n) > 1e-12 else np.linalg.norm(np.cross(c2 - c1, a1))


def cyl_res(P, ax, c, r=None):
    d = P - c; rho = np.linalg.norm(d - np.outer(d @ ax, ax), axis=1)
    return rho - (rho.mean() if r is None else r)


def fit_cone(P, ax0, c0, r0):
    def unpack(x):
        th, ph = x[:2]; ax = np.array([np.cos(th) * np.cos(ph), np.sin(th) * np.cos(ph), np.sin(ph)]); return ax, x[2:5], x[5], x[6]
    def res(x):   # radius varies linearly along the axis: r(t) = r + k t
        ax, c, r, k = unpack(x); d = P - c; t = d @ ax; rho = np.linalg.norm(d - np.outer(t, ax), axis=1)
        return (rho - (r + k * t)) / np.sqrt(1 + k * k)
    th0 = np.arctan2(ax0[1], ax0[0]); ph0 = np.arcsin(np.clip(ax0[2], -1, 1))
    s = least_squares(res, np.r_[th0, ph0, c0, r0, 0.0], loss='soft_l1', f_scale=0.0005)
    ax, c, r, k = unpack(s.x); return ax, c, r, k, float(np.sqrt(np.mean(res(s.x) ** 2)))


ang = lambda a, b: float(np.degrees(np.arccos(min(1.0, abs(a @ b)))))
axS, cS = loc_v(L.ax), loc_p(L.c)
for maxgap in (0.003, 0.005, 0.007):
    Pw, N, up = F.trochlea_points(side, A0, maxgap=maxgap); P = np.array([loc_p(p) for p in Pw])
    axF, cF, rF, rmsF = F.fit_cylinder(Pw, np.array(F.atlas['sides'][side]['axes']['ankle']['axis']))
    axF, cF = loc_v(axF), loc_p(cF)
    axC, cC, rC, kC, rmsC = fit_cone(P, axF, cF, rF)
    selS = cyl_res(P, axS, cS); hyb = cyl_res(P, axF, cS)
    print(f'maxgap {maxgap*1000:.0f} mm: points {len(P)}, extent along fit axis {np.ptp((P-cF)@axF)*1000:.1f} mm')
    print(f'  cylinder fit: radius {rF*1000:.2f} mm, rms {rmsF*1000:.3f} mm')
    print(f'  cone fit: radius {rC*1000:.2f} mm, half-angle {np.degrees(np.arctan(abs(kC))):.2f} deg, rms {rmsC*1000:.3f} mm, axis vs cylinder {ang(axC, axF):.2f} deg, line distance {line_dist(axC, cC, axF, cF)*1000:.2f} mm')
    print(f'  selected line: vs fit direction {ang(axS, axF):.2f} deg, line distance {line_dist(axS, cS, axF, cF)*1000:.2f} mm, '
          f'selected centre to fit line {np.linalg.norm(np.cross(cS-cF, axF))*1000:.2f} mm, best-radius rms {np.sqrt(np.mean(selS**2))*1000:.3f} mm')
    print(f'  B hybrid (fit direction through selected centre): best-radius rms {np.sqrt(np.mean(hyb**2))*1000:.3f} mm')
    if maxgap == 0.005:   # 5-fold held-out residuals of the cylinder fit
        rng = np.random.default_rng(0); idx = rng.permutation(len(P)); folds = np.array_split(idx, 5); ho = []; angs = []
        for f in folds:
            tr = np.setdiff1d(idx, f); a, c, r, _ = F.fit_cylinder(Pw[tr], np.array(F.atlas['sides'][side]['axes']['ankle']['axis']))
            a, c = loc_v(a), loc_p(c); ho.append(cyl_res(P[f], a, c, r)); angs.append(ang(a, axF))
        ho = np.concatenate(ho)
        print(f'  5-fold held-out cylinder residual rms {np.sqrt(np.mean(ho**2))*1000:.3f} mm, p95 |res| {np.percentile(abs(ho),95)*1000:.3f} mm, fold axis spread max {max(angs):.2f} deg')
