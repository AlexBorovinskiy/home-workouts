"""MTP joints (calf-raise prerequisite, TRAINER-REF-01): metatarsal head centres (sphere fit to the metatarsal vertices within
12 mm of the proximal phalanx) and the oblique metatarsal-break axis through the 1st and 5th heads. Donor reference coords
(data/vhm, metres), right foot. Writes results/mtp_axis_r.json."""
import os, json
import numpy as np
from scipy.optimize import least_squares
from scipy.spatial import cKDTree
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
heads = {}
for i in range(1, 6):
    M = np.load(os.path.join(ROOT, 'data', 'vhm', 'metatarsal_%d_r.npy' % i)).astype(float).reshape(-1, 3)
    P = np.load(os.path.join(ROOT, 'data', 'vhm', 'phalange_foot_%d_r.npy' % i)).astype(float).reshape(-1, 3)
    d = cKDTree(P).query(M)[0]; H = M[d < 0.012]
    x = least_squares(lambda x: np.linalg.norm(H - x[:3], axis=1) - x[3], np.r_[H.mean(0), 0.008]).x
    heads[i] = dict(centre=x[:3].tolist(), radius_mm=float(x[3] * 1000), min_gap_to_phalanx_mm=float(d.min() * 1000))
a, b = np.array(heads[1]['centre']), np.array(heads[5]['centre']); ax = (b - a) / np.linalg.norm(b - a)
mid = [np.array(heads[i]['centre']) for i in (2, 3, 4)]; off = [float(np.linalg.norm(np.cross(m - a, ax)) * 1000) for m in mid]
out = dict(frame='donor reference (data/vhm), metres', heads=heads, axis=dict(point=a.tolist(), direction=ax.tolist(), length_mm=float(np.linalg.norm(b - a) * 1000),
           distance_of_heads_2_4_from_axis_mm=off), note='oblique metatarsal break axis MT1->MT5; heads 2-4 lie off it (transverse arch), so a single MTP hinge is an approximation')
json.dump(out, open(os.path.join(ROOT, 'results', 'mtp_axis_r.json'), 'w'), indent=1)
print(json.dumps(out['axis'], indent=1))
