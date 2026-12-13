"""Path-vs-bone crossing scan for a registry on c06 frames (geometric flag only). For the MUSCLE-01A synthetic fixture this is
expected to report crossings: the fixture is not anatomical. Run: python3 crossings_c06.py -> crossings_c06.json"""
import os, sys, json
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', 'ankle-recalibration'))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(ROOT, 'analysis')); os.chdir(ROOT); os.environ.setdefault('ANKLE_DATA', os.path.join(ROOT, 'data_sym'))
import mtu
from geom import surf
F = json.load(open(os.path.join(ROOT, 'results', 'squat_frames_tripod_sup.json')))['frames']; mat = lambda v: np.array(v, float).reshape(4, 4).T
R = mtu.load_registry(os.path.join(HERE, 'registry.muscle01a.synthetic.json')); S = {b: surf(b, 'r') for b in ('tibia', 'fibula', 'talus', 'calcaneus')}
out = {}
for i in (0, 60, 102, 168):
    pose = {b: mat(v) for b, v in F[i]['bones_right'].items()}; T = {b: (S[b][0] @ pose[b][:3, :3].T + pose[b][:3, 3])[S[b][2]] for b in S}
    out[i] = {m: {b: mtu.segment_mesh_crossings(mtu.path_length(R, m, pose)[1], T[b]) for b in S} for m in R['muscles']}
    print(i, F[i]['t'], {m: {b: c for b, c in v.items() if c} for m, v in out[i].items()})
json.dump(dict(note='synthetic MUSCLE-01A fixture on c06 frames; crossings are segment-triangle intersections with tibia/fibula/talus/calcaneus meshes; femur not scanned (separate buffer)', frames=out), open(os.path.join(HERE, 'crossings_c06.json'), 'w'), indent=1)
