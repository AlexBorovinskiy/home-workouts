"""Articular overlap check for ANATOMY-FOOT-01: share of the control contact-patch vertices of each joint lying within
OV_MM (default 2 mm, signed) of the partner bone; control vs a midfoot_cycle_<TAG> solution at stance and at depth.
ANATOMY acceptance: overlap may not drop by more than 10 percentage points. Run: TAG=A_w3 python3 analysis/midfoot_overlap.py"""
import os, sys, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); ROOT = os.path.join(HERE, '..'); os.environ['MODE'] = 'none'
import numpy as np, midfoot_chain as MC
TAG = os.environ.get('TAG', 'A_w3'); OV = float(os.environ.get('OV_MM', '2.0'))
R = json.load(open(os.path.join(ROOT, 'results', 'midfoot_cycle_%s.json' % TAG))); Ms = {n: MC.mat(v) for n, v in R['matrices_right'].items()}
def overlap(a, b, M):
    ia, ib = MC.PI[(a, b)]; n = 0; k = 0
    for p, idx, q in ((a, ia, b), (b, ib, a)):
        V, Nn, Tq = MC.SF[q]; X = (MC.SF[p][0][idx] @ M[p][:3, :3].T + M[p][:3, 3] - M[q][:3, 3]) @ M[q][:3, :3]
        d, j = Tq.query(X); n += int((d * 1000 <= OV).sum()); k += len(idx)
    return 100.0 * n / max(k, 1)
out = {}
for fi in (0, 168):
    B = MC.bones_at(fi); M = dict(B); M.update(Ms)
    out[fi] = {MC.pname(a, b): (overlap(a, b, B), overlap(a, b, M)) for a, b in MC.PAIRS}
drop = {k: max(out[fi][k][0] - out[fi][k][1] for fi in out) for k in out[0]}
bad = {k: round(v, 1) for k, v in drop.items() if v > 10}
for fi in out: print('row', fi, {k: '%.0f->%.0f' % v for k, v in out[fi].items()})
print(TAG, 'overlap drop >10 pp:', bad)
json.dump(dict(tag=TAG, ov_mm=OV, rows={str(k): v for k, v in out.items()}, max_drop_pp=drop, fail=bad), open(os.path.join(ROOT, 'results', 'midfoot_overlap_%s.json' % TAG), 'w'), indent=1)
