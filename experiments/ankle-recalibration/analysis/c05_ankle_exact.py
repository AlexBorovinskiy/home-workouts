"""RELEASE-04 / RELEASE-05 (#3 7614299428, 7614331626): provenance and exact ankle check for the c05 candidate.
c05 (3b8ebf3, mvp-report 'bent.inputs.r5.json' sha256 52d81a4d...) takes its lower-limb motion from
results/squat_frames_v5d_r5.json (same sha256; 337 frames; foot meshes equal e91dccb per c05 README). That export uses the
LEGACY mechanism (selected talocrural axis, no TC space/glide, legacy support point, no tripod grounding), so the four
ANATOMY-ANKLE-01D boundary poses (claude/ankle-fitaxis 7432e47, fit / fit+ML1mm) do NOT occur in c05: NO MATCH.
This script checks the c05 ankle directly: per frame, talus relative to tibia and fibula relative to tibia from the exported
right-side matrices (left = exact mirror), solver proxy gaps (fast.Faster nearest-vertex, fixed samples) and EXACT signed
vertex-to-triangle distances (certified pruning, generalized-winding sign on the closed meshes) for the 30 lowest proxy
samples per direction (talus->tibia, tibia->talus, talus->fibula, fibula->talus). Also reports whether the fibula is rigid
with the tibia. Run: python3 analysis/c05_ankle_exact.py -> results/c05_ankle_exact.json"""
import os, sys, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); ROOT = os.path.join(HERE, '..')
os.environ.setdefault('ANKLE_DATA', os.path.join(ROOT, 'data_sym'))
for k in ('TC_SPACE_MM', 'TC_GLIDE_MM', 'TC_AXIS', 'TC_AXIS_R0', 'FIB_EXC_MM', 'SUPPORT_FL', 'GROUND_FILE'): os.environ.pop(k, None)
import numpy as np
from scipy.spatial import cKDTree
from stance import Leg
from geom import surf
from common import tf
src = open(os.path.join(HERE, 'gap_discontinuity.py')).read()
ns = {'np': np, 'tf': tf}; exec(src[src.index('def closest_tri'):src.index('def detail')], ns)
exact_signed = ns['exact_signed']
L = Leg('r'); J = L.J; A0 = L.A0
tibS, fibS, talS = surf('tibia', 'r'), surf('fibula', 'r'), surf('talus', 'r')
mat = lambda v: np.array(v, float).reshape(4, 4).T
F = json.load(open(os.path.join(ROOT, 'results', 'squat_frames_v5d_r5.json')))['frames']
def proxy(pts, tree, P, N):
    d, i = tree.query(pts); sd = np.einsum('ij,ij->i', pts - P[i], N[i]); return np.where(sd < 0, -d, d)
rows = []; seen = {}
for fi, f in enumerate(F):
    B = f['bones_right']; Tt, Ta, Tf = mat(B['tibia']), mat(B['talus']), mat(B['fibula'])
    tal = A0[0] @ np.linalg.inv(Tt) @ Ta; fib = A0[0] @ np.linalg.inv(Tt) @ Tf   # poses in the tibia reference frame (tibia at A0[0])
    key = tuple(np.round(tal, 12).ravel())
    if key in seen: r = dict(seen[key]); r.update(frame=fi, t=f['t'], pelvis_drop_mm=f['pelvis_drop_mm'], duplicate_of=seen[key]['frame']); rows.append(r); continue
    fib_dev = float(np.abs(fib - A0[1]).max())
    tw = tf(tal, J.talVn); inv = np.linalg.inv(tal)
    g = dict(g1=proxy(tw, J.tT, J.tw, J.tn), g2=proxy(tf(inv, J.tw2), J.talT, J.talV, J.talN), g3=proxy(tw, J.fT, J.fw, J.fn), g4=proxy(tf(inv, J.fw2), J.talT, J.talV, J.talN))
    pts = dict(g1=tw, g2=J.tw2, g3=tw, g4=J.fw2); tgt = dict(g1=(tibS, A0[0]), g2=(talS, tal), g3=(fibS, A0[1]), g4=(talS, tal))
    ex = {}
    for n in g:
        o = np.argsort(g[n])[:30]; e = exact_signed(pts[n][o], *tgt[n]); ex[n] = float(e.min() * 1e3)
    r = dict(frame=fi, t=f['t'], pelvis_drop_mm=f['pelvis_drop_mm'], fibula_vs_rest_max_abs=fib_dev,
             tibia_proxy_mm=float(min(g['g1'].min(), g['g2'].min()) * 1e3), fibula_proxy_mm=float(min(g['g3'].min(), g['g4'].min()) * 1e3),
             tibia_exact_mm=min(ex['g1'], ex['g2']), fibula_exact_mm=min(ex['g3'], ex['g4']), exact_by_direction=ex)
    seen[key] = r; rows.append(r)
    print('frame %3d t %.3f drop %5.1f | tibia proxy %.3f exact %.3f | fibula proxy %.3f exact %.3f' % (fi, f['t'], f['pelvis_drop_mm'], r['tibia_proxy_mm'], r['tibia_exact_mm'], r['fibula_proxy_mm'], r['fibula_exact_mm']), flush=True)
mins = {k: min(r[k] for r in rows) for k in ('tibia_proxy_mm', 'fibula_proxy_mm', 'tibia_exact_mm', 'fibula_exact_mm')}
neg = [r['frame'] for r in rows if r['tibia_exact_mm'] < 0 or r['fibula_exact_mm'] < 0]
print('MIN', mins, 'frames with exact < 0:', len(neg))
json.dump(dict(schema='claude-c05-ankle-exact/1', c05='3b8ebf3f0bc864300eb6eed2d1e644ac2e5d598c', lower_limb_source='results/squat_frames_v5d_r5.json sha256 52d81a4d043f359e8cff160bc3247206e9ed98316db0f3cabd62f37a8bf6b88e (= c05 mvp-report bent.inputs r5.json)',
               provenance_vs_ANKLE_01D='NO MATCH: c05/r5 uses the legacy mechanism (selected TC axis, no TC space/glide, legacy support point, no grounding); the 01D poses come from the fit/fit+ML1mm tripod experiment',
               method='proxy = solver nearest-vertex (fixed Faster samples); exact = vertex-to-triangle with certified pruning and winding sign, 30 lowest proxy samples per direction; left side exact mirror',
               minima_mm=mins, frames_with_exact_negative=neg, n_frames=len(rows), rows=rows), open(os.path.join(ROOT, 'results', 'c05_ankle_exact.json'), 'w'), indent=1)
