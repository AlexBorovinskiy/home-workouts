"""Exact (STL, not voxel) check: muscle mesh vertices strictly inside bone solids, by ray parity (_mesh_parity,
UNKNOWN reported separately); depth = exact distance to the bone surface (surface_dist)."""
import sys, pickle, time, json, numpy as np
import os
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', 'muscle-06')); import real_bones as RB
src = open(os.path.join(HERE, 'run_volumetric.py')).read(); exec(src[src.index('BONES ='):src.index('tris = lambda')])
B = RB.Bones2(os.environ['BONEHUB_DIR'], os.environ['VHM_MANIFEST']); t0 = time.time()
d = pickle.load(open(sys.argv[1], 'rb'))['res']
keys = [k for k, m in d.items() if len(m['f']) and not m.get('hidden')]
V = np.concatenate([d[k]['v'].astype(float) for k in keys]); own = np.concatenate([np.full(len(d[k]['v']), i) for i, k in enumerate(keys)])
ins = np.zeros(len(V), bool); unk = np.zeros(len(V), bool); dep = np.zeros(len(V))
for b in BONES:
    T = RB._bone_tris(B, b)[0]; lo, hi = T.reshape(-1, 3).min(0), T.reshape(-1, 3).max(0)
    sel = np.nonzero(np.all((V >= lo) & (V <= hi), 1))[0]
    if not len(sel): continue
    i = RB._parity_inside(B, b, V[sel]); u = RB._mesh_parity.last_unknown
    if i.any(): dd = RB.surface_dist(B, b, V[sel[i]]); dep[sel[i]] = np.maximum(dep[sel[i]], dd)
    ins[sel[i]] = True; unk[sel[u]] = True
    print(b, len(sel), int(i.sum()), int(u.sum()), '%.0fs' % (time.time() - t0), flush=True)
unk &= ~ins
per = {k: dict(n=int((own == j).sum()), inside=int(ins[own == j].sum()), gt1mm=int((dep[own == j] > 1e-3).sum()), max_mm=round(float(dep[own == j].max()) * 1e3, 3)) for j, k in enumerate(keys)}
out = dict(objects=len(keys), vertices=len(V), inside=int(ins.sum()), unknown=int(unk.sum()), gt05mm=int((dep > 5e-4).sum()), gt1mm=int((dep > 1e-3).sum()), gt2mm=int((dep > 2e-3).sum()), max_mm=round(float(dep.max()) * 1e3, 3),
           worst=sorted(((v['max_mm'], k, v['inside']) for k, v in per.items()), reverse=True)[:10])
json.dump(dict(summary=out, per=per), open(sys.argv[1] + '.exact.json', 'w'), indent=1); print(json.dumps(out))
