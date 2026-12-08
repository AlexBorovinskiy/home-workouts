"""Thorax-plane mirroring of the left upper limb (MVP-08b follow-up). Inputs via env: UPPER (upper-assets dir), REPLAY_B57, REPLAY_MH.
Run: python3 analysis/thorax_mirror.py -> results/thorax_mirror_left_66b7c24.json"""
import json, numpy as np
import os
UP=os.environ.get('UPPER','/home/claude/work/upper/x/')
_u=json.load(open(UP+'upper-assets.json'))
def local(key):
    i=_u['meshKeys'].index(key); m=_u['meshes'][i]
    return np.fromfile(UP+m['positionsFile'],dtype='<f4').reshape(-1,3).astype(float)
def K(group,module,body,side=None,src=None): return json.dumps([group,module,body,side,src,"mesh"],separators=(',',':'))
def mat(v): return np.array(v,float).reshape(4,4).T
def world(R,fi,key,P):
    j=[m['id'] for m in R['meshes']].index(key); A=mat(R['frames'][fi]['matrices'][j]); return P@A[:3,:3].T+A[:3,3]

def rp(path):
    s=open(path).read(); s=s[s.index('{'):s.rindex('}')+1]; return json.loads(s)
B=rp(os.environ.get('REPLAY_B57','/home/claude/work/b57/x/replay-data.js')); H=rp(os.environ.get('REPLAY_MH','/home/claude/work/mh/x/replay-data.js'))
def wpts(R,fi,mid):
    m=[x for x in R['meshes'] if x['id']==mid][0]; j=R['meshes'].index(m); A=mat(R['frames'][fi]['matrices'][j])
    P=local(m['geometry']).copy()
    if m['mirrorZ']: P[:,2]*=-1
    return P@A[:3,:3].T+A[:3,3]
from scipy.optimize import least_squares
J=lambda *k: json.dumps(list(k),separators=(',',':'))
def cents(R,fi):
    out=[]
    for i in range(1,13):
        r=wpts(R,fi,J('CTThorax','fhs','rib%d_R'%i,None,None,'mesh')); l=wpts(R,fi,J('CTThorax','fhs','rib%d_L'%i,None,None,'mesh'))
        out.append((r.mean(0),l.mean(0)))
    return out
def refl(n,d):
    n=n/np.linalg.norm(n); M=np.eye(4); M[:3,:3]=np.eye(3)-2*np.outer(n,n); M[:3,3]=2*d*n; return M
def fit(R,fi):
    C=cents(R,fi)
    def res(x):
        M=refl(np.array([x[0],x[1],1.0]),x[2]); return np.concatenate([(M[:3,:3]@a+M[:3,3])-b for a,b in C])
    x=least_squares(res,[0,0,0.016]).x; n=np.array([x[0],x[1],1.0]); s=np.linalg.norm(n)
    return n/s, x[2]/s, np.abs(res(x)).reshape(-1,3)
OUT=os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','results','')
ids=[m['id'] for m in H['meshes']]; ks=J('CTThorax','fhs','sternum',None,None,'mesh'); js=ids.index(ks)
n,d,res=fit(H,0); Rw=refl(n,d); S0=mat(H['frames'][0]['matrices'][js]); Rt=np.linalg.inv(S0)@Rw@S0      # reflection in sternum-local coords
Z=np.diag([1,1,-1.0,1])
left=[m for m in H['meshes'] if m['mirrorZ'] and m['group'] in ('arm','hand','shoulder')]
pair={m['id']:ids.index([x for x in H['meshes'] if x['id']==m['geometry']][0]['id']) for m in left}
frames=[]; dets=[]
for fi,f in enumerate(H['frames']):
    Sf=mat(f['matrices'][js]); row=[]
    for m in left:
        AR=mat(f['matrices'][pair[m['id']]]); AL=Sf@Rt@np.linalg.inv(Sf)@AR@Z; dets.append(np.linalg.det(AL[:3,:3]))
        row.append([round(float(x),9) for x in AL.T.reshape(-1)])
    frames.append(row)
# checks: SC residual vs the native left clavicle (b57, thorax unchanged) over the cycle, and mirror exactness
def sc_of(P,lat):
    c=P.mean(0); ax=np.linalg.svd(P-c,full_matrices=False)[2][0]; ax=ax if ax[2]*lat>0 else -ax; p=(P-c)@ax; return P[p<p.min()+0.006].mean(0)
kcl=J('CTShoulder','left','LA_clavicle',None,None,'mesh'); jl=[m['id'] for m in left].index(kcl)
loc=local(J('CTShoulder','right','RA_clavicle',None,None,'mesh'))*[1,1,-1]
resid=[]
for fi in range(0,len(H['frames']),24):
    A=np.array(frames[fi][jl]).reshape(4,4).T; P=loc@A[:3,:3].T+A[:3,3]; resid.append(float(np.linalg.norm(sc_of(P,-1)-sc_of(wpts(B,fi,kcl),-1))*1000))
out=dict(schema='claude-thorax-mirror/1',source=dict(replay='66b7c24 mirrored-arms replay-data.js sha256 536cde17…',native_left_clavicle='b57fb9a'),
         plane_world_row0=dict(normal=n.tolist(),offset_m=float(d),rib_pair_rms_mm=float(np.sqrt((res**2).sum(1).mean())*1000)),
         convention='left meshes keep mirrorZ local buffers (right geometry, z flipped); matrices 4x4 local->world column-major, replace the replay matrices of exactly these ids',
         checks=dict(det_min=float(min(dets)),det_max=float(max(dets)),left_SC_residual_vs_native_mm_over_cycle=[min(resid),max(resid)]),
         meshIds=[m['id'] for m in left],t=[f['t'] for f in H['frames']],frames=frames)
json.dump(out,open(OUT+'thorax_mirror_left_66b7c24.json','w'))
print(out['plane_world_row0'],out['checks'],len(left),'meshes')
