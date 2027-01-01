"""Exact edge check: muscle mesh edges vs bone triangles (_segs_cross: strict interior crossings vs boundary contacts).
Edges prefiltered exactly: midpoint within (half edge length + largest triangle centroid radius) of a bone triangle centroid."""
import sys, pickle, time, json, numpy as np
import os
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', 'muscle-06')); import real_bones as RB
from scipy.spatial import cKDTree
src = open(os.path.join(HERE, 'run_volumetric.py')).read(); exec(src[src.index('BONES ='):src.index('tris = lambda')])
B = RB.Bones2(os.environ['BONEHUB_DIR'], os.environ['VHM_MANIFEST']); t0 = time.time()
d = pickle.load(open(sys.argv[1], 'rb'))['res']; tot = dict(edges=0, near=0, strict=0, boundary=0); per = {}
for k, m in d.items():
    if not len(m['f']) or m.get('hidden'): continue
    v = m['v'].astype(float); f = m['f']; E = np.unique(np.sort(np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]]), 1), axis=0)
    tot['edges'] += len(E); s = b_ = 0
    for b in BONES:
        T, kd, rmax = RB._bone_tris(B, b); A0, A1 = v[E[:, 0]], v[E[:, 1]]; Mi = 0.5 * (A0 + A1); hl = 0.5 * np.linalg.norm(A1 - A0, axis=1)
        lo, hi = T.reshape(-1, 3).min(0), T.reshape(-1, 3).max(0); sel = np.all((Mi >= lo - hl[:, None]) & (Mi <= hi + hl[:, None]), 1)
        if not sel.any(): continue
        dd, _ = kd.query(Mi[sel]); near = dd <= hl[sel] + rmax
        idx = np.nonzero(sel)[0][near]
        if not len(idx): continue
        tot['near'] += len(idx); st, bd = RB._segs_cross(A0[idx], A1[idx], T, split=True); s += int(st.sum()); b_ += int((bd & ~st).sum())
    per[k] = (s, b_); tot['strict'] += s; tot['boundary'] += b_
print(json.dumps(tot), '%.0fs' % (time.time() - t0)); print(sorted(((v, k) for k, v in per.items()), reverse=True)[:8])
json.dump(dict(total=tot, per=per), open(sys.argv[1] + '.edges.json', 'w'))
