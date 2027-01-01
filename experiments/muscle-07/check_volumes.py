import os
import pickle, json, numpy as np
from scipy import ndimage as ndi
d = pickle.load(open(os.environ.get('OUT_DIR', '.') + '/final_LR.pkl', 'rb')); lo, shape, h = d['G']; occ = np.load(os.environ.get('OUT_DIR', '.') + '/bone_occ.npy')
sdf = (ndi.distance_transform_edt(~occ) - ndi.distance_transform_edt(occ)).astype(np.float32) * h     # + outside bone
VREF = {'deltoid': 380.5, 'supraspinatus': 50.0, 'infraspinatus': 118.6, 'subscapularis': 164.5, 'teres_minor': 28.0, 'teres_major': 32.7, 'pectoralis_major': 290.0, 'latissimus_dorsi': 262.3}
rows = {}; allv = 0; deep1 = 0; deep2 = 0; mx = 0
for k, m in d['res'].items():
    v = m['v'].astype(float)
    if not len(v): continue
    c = ((v - lo) / h).T; s = ndi.map_coordinates(sdf, c, order=1, mode='nearest')
    pen = np.maximum(-s, 0); allv += len(v); deep1 += int((pen > 0.001).sum()); deep2 += int((pen > 0.002).sum()); mx = max(mx, float(pen.max()))
    rows[k] = dict(vol_cm3=round(m['vox'] * h ** 3 * 1e6, 1), T_mm=m['T'], verts=len(v), pen_gt1mm=int((pen > 0.001).sum()), pen_max_mm=round(float(pen.max()) * 1e3, 2))
vol = {}
for side in 'LR':
    for mname, vr in VREF.items():
        vol[f'{side}:{mname}'] = (round(sum(r['vol_cm3'] for k, r in rows.items() if k.startswith(f'{side}:{mname}'))), vr)
print('objects', len(rows), 'vertices', allv, 'inside bone >1mm', deep1, '(%.2f%%)' % (100 * deep1 / allv), '>2mm', deep2, 'max %.2f mm' % (mx * 1e3))
print('volumes vs Holzbaur 2007', vol)
print('worst', sorted(((r['pen_max_mm'], k) for k, r in rows.items()), reverse=True)[:8])
json.dump(dict(rows=rows, vol=vol), open(os.environ.get('OUT_DIR', '.') + '/final_check.json', 'w'), indent=1)
