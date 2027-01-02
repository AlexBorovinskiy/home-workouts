"""Template surfaces kept as modelled (welded, closed): midpoint subdivision (<=2 levels, median edge -> <=2.5 mm),
push_out of the donor bone (voxel SDF, displacement spreading + untangle), clean_mesh (outward, specks), report."""
import os, sys, pickle, time, numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'muscle-07')); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import vol_muscles as VM
from subdiv import subdivide
from push_field import push_field
import solid_remesh as SR
t0 = time.time(); T = pickle.load(open(sys.argv[1], 'rb'))['res']; base = pickle.load(open(sys.argv[2], 'rb')); lo_, shape, h = base['G']
G = VM.Grid.__new__(VM.Grid); G.lo = np.asarray(lo_, float); G.h = float(h); G.shape = tuple(int(x) for x in shape); occ = np.load(os.environ['BONE_OCC'])
from scipy import ndimage as _ndi
OCC_D1 = _ndi.binary_dilation(occ) if os.environ.get('DILATE_BONE') else None
out = {}; rep = {}
ONLY = os.environ.get('ONLY')
for k, m in T.items():
    if ONLY and k not in ONLY.split(','): continue
    v = m['v'].astype(float); f = m['f'].astype(np.int64); lv = 0
    while os.environ.get('SUBDIV') and lv < 2 and np.median(np.linalg.norm(v[f] - v[np.roll(f, 1, 1)], axis=2)) > 0.0025: v, f = subdivide(v, f, max_edge=0, levels=1); lv += 1
    if os.environ.get('REMESH_ALL') == '1' and 'intercostal' not in k:   # boolean difference with bone for every muscle (v6.4)
        ext = v.max(0) - v.min(0); hv = float(os.environ.get('RM_H', 0.0015))
        oc = OCC_D1 if k in os.environ.get('DILATE_BONE', '').split(',') else occ   # 1-voxel dilated bone where the STL leaves the 2 mm occupancy
        v, f, rr = SR.remesh_minus_bone(v, f, oc, G, h=hv); n1 = rr['solid_vox'] - rr['after_bone']; fl = rr['unknown_columns']
    elif 'intercostal' in k:   # interleave with the ribs: solid by scanline parity minus bone, re-meshed (pushing would bunch them)
        v, f, rr = SR.remesh_minus_bone(v, f, occ, G, h=0.0012, smooth=0); n1 = rr['solid_vox'] - rr['after_bone']; fl = rr['unknown_columns']
    else: v, hist = push_field(v, occ, G); n1 = hist[0]; fl = hist[-1]   # fold-free smooth field; fl = vertices still inside (voxel)
    v, f, cr = VM.clean_mesh(v, f, orient='global' if (os.environ.get('REMESH_ALL') == '1' or 'intercostal' in k) else 'component')
    out[k] = dict(v=v.astype(np.float32), f=f.astype(np.int32), T=None, src=m['src'])
    rep[k] = dict(levels=lv, faces=int(len(f)), pushed=n1, flipped=fl, clean=cr); print(k, rep[k], '%.0fs' % (time.time() - t0), flush=True)
pickle.dump(dict(res=out, report=rep, G=base['G']), open(sys.argv[3], 'wb')); print('done %.0fs' % (time.time() - t0))
