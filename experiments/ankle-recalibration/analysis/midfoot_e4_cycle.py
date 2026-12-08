"""ANATOMY-FOOT-01 E4: full-cycle check on ALL 337 rows (descent + ascent), both sides.
Planted midfoot/forefoot bones = constant world matrices from results/midfoot_stance_<TAG>.json; leg, talus, calcaneus =
control rows (results/squat_frames_v5d_r5.json, = e91dccb). Per row: min signed gap of every midfoot pair vs control at the
same row, facet coverage C(t) (same fixed masks as midfoot_e4), proximity deficit, penetration area, support-proxy gaps to
ONE fixed floor (set at stance, never re-zeroed), bone heights. Pairs between two planted bones are constant by
construction and are evaluated once (verified on rows 0 and 168).
Left side: matrices S.M.S with the LEFT meshes (data_sym/foot/*_l.npy, mesh(...,'l')) on rows 0, 84, 168, 252 - checks
the mirror numerically instead of assuming it.
Negative controls: (a) MT3 shifted +1 mm along the MT3-MT4 facet normal, (b) cuboid moved 2 mm away from K3 - the
deficit / coverage diagnostics must respond.
Run: TAG=E4_k0 python3 analysis/midfoot_e4_cycle.py  -> results/midfoot_e4_cycle_<TAG>.json"""
import os, sys, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); ROOT = os.path.join(HERE, '..')
import numpy as np
import midfoot_e4 as E; MC = E.MC
from scipy.spatial import cKDTree
TAG = os.environ.get('TAG', 'E4_k0')
_R0 = json.load(open(os.path.join(ROOT, 'results', 'midfoot_stance_%s.json' % TAG)))
assert abs(_R0.get('dt_heel_mm_assumed', 0.0) - E.DT_HEEL) < 1e-9, 'set DT_HEEL_MM to the stance value %s' % _R0.get('dt_heel_mm_assumed')
R = json.load(open(os.path.join(ROOT, 'results', 'midfoot_stance_%s.json' % TAG))); Ms = {n: MC.mat(v) for n, v in R['matrices_right'].items()}
HIND = ('talus', 'calcaneus')
MOVING = [(a, b) for a, b in MC.PAIRS if a in HIND or b in HIND]
B0 = MC.bones_at(0); M0 = dict(B0); M0.update(Ms)
sy0 = E.support_y(M0); FLOOR = min(sy0.values())                       # fixed floor (mm), proxy-based
def row_eval(fi):
    B = MC.bones_at(fi); M = dict(B); M.update(Ms); o = dict(row=fi, t=MC.FR[fi]['t'])
    o['gap'] = {MC.pname(a, b): MC.gap(a, b, M) for a, b in MOVING}; o['gap_ctrl'] = {MC.pname(a, b): MC.gap(a, b, B) for a, b in MOVING}
    fc = {MC.pname(a, b): (E.facet(a, b, B), E.facet(a, b, M)) for a, b in MOVING}
    o['deficit'] = {k: E.deficit(c['C'], n['C']) for k, (c, n) in fc.items()}; o['pen_area'] = {k: (c['pen'], n['pen']) for k, (c, n) in fc.items()}
    o['C2'] = {k: (float(c['C'][2]), float(n['C'][2])) for k, (c, n) in fc.items()}
    sy = E.support_y(M); o['support_gap_mm'] = {k: v - FLOOR for k, v in sy.items()}
    o['heel_bone_y_mm'] = float(MC.world('calcaneus', M['calcaneus'])[:, 1].min() * 1000)
    o['min_bone_minus_bonefloor_mm'] = float(min(MC.world(n, M[n])[:, 1].min() for n in ('talus', 'calcaneus')) * 1000 - R['floor_y'] * 1000)
    return o
rows = [row_eval(fi) for fi in range(len(MC.FR))]
static = {}
for a, b in MC.PAIRS:
    if (a, b) in MOVING: continue
    k = MC.pname(a, b); f0 = E.facet(a, b, M0); c0 = E.COV_CTRL[k]
    B1 = MC.bones_at(168); M1 = dict(B1); M1.update(Ms)
    static[k] = dict(gap=MC.gap(a, b, M0), gap_ctrl=MC.CTRL[k], gap_row168=MC.gap(a, b, M1), deficit=E.deficit(c0['C'], f0['C']), C=f0['C'].tolist(), C_ctrl=c0['C'].tolist(), pen=(c0['pen'], f0['pen']), q=dict(ctrl=c0['q'], new=f0['q']))
# left side, actual left meshes
S = MC.S
def surf_l(n): return MC.surf(np.load(os.path.join(MC.FOOT, n + '_l.npy')).astype(float) if n not in HIND else MC.mesh(n, 'l'))
SFL = {n: surf_l(n) for n in ('talus', 'calcaneus', 'navicular', 'cuboid')}
def gap_l(a, b, M):
    vals = []
    for p, q in ((a, b), (b, a)):
        V, Nn, Tq = SFL[q]; X = (SFL[p][0] @ M[p][:3, :3].T + M[p][:3, 3] - M[q][:3, 3]) @ M[q][:3, :3]; d, j = Tq.query(X)
        sd = np.einsum('ij,ij->i', X - V[j], Nn[j]); vals.append(np.where(sd < 0, -d, d).min())
    return float(min(vals) * 1000)
left = []
for fi in (0, 84, 168, 252):
    B = MC.bones_at(fi); M = dict(B); M.update(Ms); ML = {n: S @ M[n] @ S for n in SFL}
    left.append(dict(row=fi, TN_l=gap_l('talus', 'navicular', ML), CC_l=gap_l('calcaneus', 'cuboid', ML), TN_r=MC.gap('talus', 'navicular', M), CC_r=MC.gap('calcaneus', 'cuboid', M)))
# negative controls
def shifted(M, n, v): T = np.eye(4); T[:3, 3] = v; M2 = dict(M); M2[n] = T @ M[n]; return M2
c34 = (MC.centre('metatarsal_3', 'metatarsal_4') - MC.centre('metatarsal_3', 'metatarsal_3') if False else None)
d34 = MC.world('metatarsal_4', M0['metatarsal_4']).mean(0) - MC.world('metatarsal_3', M0['metatarsal_3']).mean(0); d34 /= np.linalg.norm(d34)
dku = MC.world('cuboid', M0['cuboid']).mean(0) - MC.world('lateral_cuneiform', M0['lateral_cuneiform']).mean(0); dku /= np.linalg.norm(dku)
neg = {}
for lab, (n, v, k, pr) in dict(MT3_away_1mm=('metatarsal_3', -0.001 * d34, 'MT3-MT4', ('metatarsal_3', 'metatarsal_4')), cuboid_away_2mm=('cuboid', 0.002 * dku, 'K3-U', ('lateral_cuneiform', 'cuboid'))).items():
    M2 = shifted(M0, n, v); f = E.facet(*pr, M2); neg[lab] = dict(deficit_before=static[k]['deficit'], deficit_after=E.deficit(E.COV_CTRL[k]['C'], f['C']), C2_before=static[k]['C'][2], C2_after=float(f['C'][2]), responds=E.deficit(E.COV_CTRL[k]['C'], f['C']) > static[k]['deficit'] + 0.02)
dev = {k: (min(r['gap'][k] - r['gap_ctrl'][k] for r in rows), max(r['gap'][k] - r['gap_ctrl'][k] for r in rows)) for k in rows[0]['gap']}
summ = dict(rows=len(rows), unique_rows=len({r['row'] for r in rows}), moving_pair_gap_dev_range=dev, moving_pair_deficit_max={k: max(r['deficit'][k] for r in rows) for k in rows[0]['deficit']},
            static_gap_dev={k: v['gap'] - v['gap_ctrl'] for k, v in static.items()}, static_deficit=({k: v['deficit'] for k, v in static.items()}),
            static_drop2_pp={k: 100 * (v['C_ctrl'][2] - v['C'][2]) for k, v in static.items()},
            support_gap_range_mm={k: (min(r['support_gap_mm'][k] for r in rows), max(r['support_gap_mm'][k] for r in rows)) for k in rows[0]['support_gap_mm']},
            cc_depth=(rows[168]['gap']['C-U'], rows[168]['gap_ctrl']['C-U']), left_mirror_max_abs_mm=max(max(abs(l['TN_l'] - l['TN_r']), abs(l['CC_l'] - l['CC_r'])) for l in left),
            static_constant_check_mm=max(abs(v['gap'] - v['gap_row168']) for v in static.values()), negative_controls=neg)
out = dict(schema='claude-midfoot-e4-cycle/1', tag=TAG, stance=dict(angles=R.get('angles_deg', R.get('x')), k3_cap=R.get('k3_cap_deg'), dt_heel_mm_assumed=R.get('dt_heel_mm_assumed', 0.0)), fixed_floor_proxy_mm=FLOOR,
           summary=summ, static_pairs=static, left_check=left, rows=rows, matrices_right=R['matrices_right'], matrices_left={n: MC.cm(S @ Ms[n] @ S) for n in Ms},
           floor_shift_vs_control_mm=(R['floor_y'] - MC.heights(MC.W0)[1]) * 1000,
           contract='per-bone constant world matrices for the planted midfoot+forefoot; left = S.M.S; talus/calcaneus/leg = control rows; floorY += floor_shift_vs_control_mm (bone floor); support proxies use assumed t_eff (synthetic)')
json.dump(out, open(os.path.join(ROOT, 'results', 'midfoot_e4_cycle_%s.json' % TAG), 'w'), default=float)
r2 = lambda d: {k: (tuple(round(x, 2) for x in v) if isinstance(v, (tuple, list)) else round(v, 3)) for k, v in d.items()}
print(TAG, 'rows', summ['rows'], 'unique', summ['unique_rows'], 'CC depth %.2f (ctrl %.2f)' % summ['cc_depth'], 'left mirror %.4f mm' % summ['left_mirror_max_abs_mm'], 'static const %.4f' % summ['static_constant_check_mm'])
print(' moving dev', r2(summ['moving_pair_gap_dev_range'])); print(' moving deficit max', r2(summ['moving_pair_deficit_max']))
print(' static dev', r2({k: v for k, v in summ['static_gap_dev'].items()})); print(' static deficit', r2({k: v for k, v in summ['static_deficit'].items() if v > 0.01})); print(' drop2', r2({k: v for k, v in summ['static_drop2_pp'].items() if v > 5}))
print(' support', r2(summ['support_gap_range_mm'])); print(' neg', neg)
