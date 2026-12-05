import os
import json,numpy as np
D=os.environ.get('ANKLE_DATA',os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','data'))+'/'
def M(a): return np.array(a,float).reshape(4,4).T  # column-major -> row matrix
def tf(m,p): return p@m[:3,:3].T+m[:3,3]
def mesh(name,s):
    f=D+f'{name}_{s}.npy'
    if not os.path.exists(f): f=D+f'foot/{name}_{s}.npy'
    return np.load(f).astype(float)
atlas=json.load(open(D+'atlas-data.json'))
def atlas_frame(s,joint,angle):
    for f in atlas['sides'][s]['motions'][joint]['frames']:
        if abs(f['angle']-angle)<1e-9: return [M(x) for x in f['matrices']]
    raise KeyError(angle)
axial=json.load(open(D+'axial-track.json'))
KEYS=[json.loads(k) for k in axial['meshKeys']]
def axial_mat(file,frame=0):
    i=[k[4] for k in KEYS].index(file)
    return M(axial['frames'][frame]['matrices'][i])
