"""ANATOMY-FOOT-01 E4 support test (ANATOMY #3 7531676126): full 337 rows, ONE fixed floor, per support proxy
(heel tuberosity, MT1 head, MT5 head): bone height, signed skin gap for an assumed constant tissue thickness, tangential
slip of the proxy contact point (relative to stance), and an INDEPENDENT load estimate for the heel from the model's own
balance (not from bone displacement):
    quasi-static 2-point split per foot: s_heel(t) = (x_fore(t) - x_com) / (x_fore(t) - x_heel(t))
    vertical dynamics: F_foot(t) = m/2 * (g + a_com_y(t)),  a from the actual COM height timeline (central differences)
    F_heel(t) = s_heel(t) * F_foot(t);  reported relative to stance (mass cancels in the ratio; m = 70 kg ASSUMED for N).
Load-driven compression hypothesis: c(t) = k * (F_heel(t) - F_heel(0)), k [mm/N] swept; the k needed to absorb the
inherited 2.46 mm heel drop is reported, NOT fitted to bone motion as proof (ANATOMY: kinematics-driven fits are circular).
x_com: COM x of the control frames (held over the support by the MVP-11 balance solve). x_heel / x_fore: x of the lowest
proxy vertex (heel) and mean of the MT1/MT5 proxy contact points.
Run: TAG=E4_k0 [DT_HEEL_MM=..] python3 analysis/midfoot_e4_support.py -> results/midfoot_e4_support_<TAG>.json"""
import os, sys, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); ROOT = os.path.join(HERE, '..')
import numpy as np
import midfoot_e4 as E; MC = E.MC
TAG = os.environ.get('TAG', 'E4_k0'); MASS = 70.0; G = 9.81
R = json.load(open(os.path.join(ROOT, 'results', 'midfoot_stance_%s.json' % TAG))); assert abs(R.get('dt_heel_mm_assumed', 0) - E.DT_HEEL) < 1e-9
Ms = {n: MC.mat(v) for n, v in R['matrices_right'].items()}
def contact_pt(M, key):
    n, idx = E.PROXY[key]; V = MC.world(n, M[n])[idx]; return V[V[:, 1].argmin()]
B0 = MC.bones_at(0); M0 = dict(B0); M0.update(Ms); FLOOR = min(E.support_y(M0).values())
t = np.array([f['t'] for f in MC.FR]); ycom = np.array([f['com'][1] for f in MC.FR]); xcom = np.array([f['com'][0] for f in MC.FR])
v = np.gradient(ycom, t); a = np.gradient(v, t)
rows = []; p0 = {k: contact_pt(M0, k) for k in E.PROXY}
for fi in range(len(MC.FR)):
    B = MC.bones_at(fi); M = dict(B); M.update(Ms); sy = E.support_y(M); P = {k: contact_pt(M, k) for k in E.PROXY}
    xf = 0.5 * (P['MT1'][0] + P['MT5'][0]); s = (xf - xcom[fi]) / (xf - P['heel'][0]); Ff = MASS / 2 * (G + a[fi])
    # NOTE: the control COM (x ~17 mm) lies POSTERIOR to the heel proxy (x ~52 mm), so s > 1 is not a physical 2-point split;
    # the quasi-static share is constant by construction (MVP-11 holds COM x fixed), only the dynamic factor (g+a)/g is usable.
    rows.append(dict(row=fi, t=float(t[fi]), skin_gap_const_mm={k: sy[k] - FLOOR for k in sy}, bone_height_mm={k: float(P[k][1] * 1000 - FLOOR - 0) for k in P},
                     slip_mm={k: float(np.linalg.norm((P[k] - p0[k])[[0, 2]]) * 1000) for k in P}, heel_share=float(s), a_com=float(a[fi]), F_foot_N=float(Ff), F_heel_N=float(s * Ff)))
F0 = rows[0]['F_heel_N']; dF = np.array([r['F_heel_N'] - F0 for r in rows]); dh = np.array([r['skin_gap_const_mm']['heel'] - rows[0]['skin_gap_const_mm']['heel'] for r in rows])
k_need = float(-dh[np.argmin(dh)] / dF[np.argmin(dh)]) if abs(dF[np.argmin(dh)]) > 1e-6 else float('inf')
sweep = {}
for k in (0.0, 0.005, 0.01, 0.02):
    g = np.array([r['skin_gap_const_mm']['heel'] for r in rows]) + k * dF   # more load -> more compression -> skin moves down relative to bone -> gap... see note
    sweep[str(k)] = dict(heel_gap_range_mm=[float(g.min()), float(g.max())])
summ = dict(rows=len(rows), heel_load_rel_dynamic_range=[float(((G + a) / G).min()), float(((G + a) / G).max())], heel_load_rel_at_heel_drop_max=float((G + a[int(np.argmin(dh))]) / G),
            compression_needed_mm_per_unit_rel_load=float(-dh.min() / max(1e-9, (G + a[int(np.argmin(dh))]) / G - 1)),
            com_x_minus_heel_proxy_x_mm_stance=float((xcom[0] - p0['heel'][0]) * 1000), com_x_minus_fore_x_mm_stance=float((xcom[0] - 0.5 * (p0['MT1'][0] + p0['MT5'][0])) * 1000),
            INVALID_heel_share_range=[min(r['heel_share'] for r in rows), max(r['heel_share'] for r in rows)], heel_share_stance=rows[0]['heel_share'], heel_share_depth=rows[168]['heel_share'],
            a_com_range=[float(a.min()), float(a.max())], F_heel_rel_range=[min(r['F_heel_N'] for r in rows) / F0, max(r['F_heel_N'] for r in rows) / F0], F_heel_rel_at_heel_drop_max=float(rows[int(np.argmin(dh))]['F_heel_N'] / F0),
            heel_drop_max_mm=float(-dh.min()), k_needed_mm_per_N=k_need, dF_at_drop_N=float(dF[np.argmin(dh)]),
            skin_gap_const_range_mm={k: [min(r['skin_gap_const_mm'][k] for r in rows), max(r['skin_gap_const_mm'][k] for r in rows)] for k in E.PROXY},
            slip_max_mm={k: max(r['slip_mm'][k] for r in rows) for k in E.PROXY}, compression_sweep=sweep)
out = dict(schema='claude-midfoot-e4-support/1', tag=TAG, dt_heel_mm_assumed=E.DT_HEEL, mass_kg_assumed=MASS, floor_proxy_mm=FLOOR,
           note='heel_share/F_heel from the model balance (COM x held over the support by MVP-11) and COM vertical acceleration; independent of bone displacement. Compression sweep: gap_heel(t) = const-thickness gap + k*(F_heel(t)-F_heel(0)) [more load -> more pad compression -> thinner pad -> skin surface closer to the bone -> larger gap to the floor; less load -> smaller gap (sign fixed after ENGINEER 7534993134)].',
           summary=summ, rows=rows)
json.dump(out, open(os.path.join(ROOT, 'results', 'midfoot_e4_support_%s.json' % TAG), 'w'), default=float)
print(json.dumps(summ, indent=1, default=float))
