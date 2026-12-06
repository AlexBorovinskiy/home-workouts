"""v5: bilateral heels-down squat on the symmetric model with the v4h-v4k foot mechanism.
Foot chain (per talocrural step k): subtalar axis B, neutral standing foot A=-22 deg, clinical coupling c=0.5
(tibial IR vs calcaneus = 0.5 x calcaneal eversion) and knees-out tolerance D=60 mm, taken from
results/rearfoot_path_r_stjB_couple0.5_drift60.json (same reference geometry; the symmetric frame only moves the world).
Knee: rig hinge f + tibial axial rotation u. Pelvis rigid and symmetric (hip lateral position fixed), COM over the
standing point. Stage 1: trunk parallel to the shank change (v4 cue) along the foot path. Stage 2: at the last
contact-free foot step, free trunk with deeper knee flexion until hip flexion 120 deg or trunk 60 deg (v4b).
Stage 3: femur-tibia and femur-pelvis gaps at the deepest pose (v4c method)."""
import os,sys,json
HERE=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,HERE); ROOT=os.path.join(HERE,'..')
os.environ.setdefault('ANKLE_DATA',os.path.join(ROOT,'data_sym'))
import chain as _chain
_chain.STJ_CHOICE['r']=[-0.862,-0.5,0.088]
import squat_sym as Q
from squat_sym import *
from scipy.optimize import least_squares, brentq
PATH=json.load(open(os.path.join(ROOT,'results','rearfoot_path_r_stjB_couple0.5_drift60.json')))
R4=json.load(open(os.path.join(ROOT,'results','squat_sym.json'))); cx0=R4['reference']['comx0']
C,rot0_old,psi0_old=setup(); st=PATH['standing']
rows_f=[r for r in PATH['rows'] if r['min_gap']>=0]
Hz=H0[2]
s00=state2(C,st['rot'],st['phi'],st['psi'],0,0); Q.SH0=shank(C,s00['Tt'])[0]
def hipflex(s,th):
    t=np.array([np.sin(np.radians(th)),np.cos(np.radians(th)),0]); d=unit(s['K']-s['H']); return float(180-np.degrees(np.arccos(np.clip(d@t,-1,1))))
def solve_knee(rot,phi,psi,theta_fn,x):
    def res(v):
        s=state2(C,rot,phi,psi,v[0],v[1]); th=theta_fn(s)
        return [(s['H'][2]-Hz)*1000,(com_x(C,s,rot,phi,psi,th)-cx0)*1000,0.02*v[1]]
    r=least_squares(res,x,bounds=([-150,-20],[10,20])); return r.x,float(np.abs(r.fun[:2]).max())
stage1=[]; x=np.array([-1.0,0.0])
for r in rows_f:
    rot=st['rot']+r['k']; th_fn=lambda s: shank(C,s['Tt'])[0]-Q.SH0
    x,res=solve_knee(rot,r['phi'],r['psi'],th_fn,x); s=state2(C,rot,r['phi'],r['psi'],*x)
    stage1.append(dict(k=r['k'],shank=shank(C,s['Tt'])[0],shank_from_standing=shank(C,s['Tt'])[0]-Q.SH0,knee_flex=float(-x[0]),tibrot=float(x[1]),residual_mm=res,
                       pelvis_drop_mm=float((H0[1]-s['H'][1])*1000),trunk=float(th_fn(s)),hip_flex=hipflex(s,th_fn(s))))
L1=stage1[-1]; print('stage1 standing: knee %.1f tibrot %.1f res %.2f drop %.0f | last: shank %.1f (from standing %.1f) knee %.0f drop %.0f mm res %.2f'%(stage1[0]['knee_flex'],stage1[0]['tibrot'],stage1[0]['residual_mm'],stage1[0]['pelvis_drop_mm'],L1['shank'],L1['shank_from_standing'],L1['knee_flex'],L1['pelvis_drop_mm'],L1['residual_mm']))
# stage 2: free trunk at the last foot step
r=rows_f[-1]; rot=st['rot']+r['k']; stage2=[]; u=L1['tibrot']
for f in np.arange(-L1['knee_flex'],-150,-2.0):
    def res(v):
        s=state2(C,rot,r['phi'],r['psi'],f,v[0]); return [(s['H'][2]-Hz)*1000,(com_x(C,s,rot,r['phi'],r['psi'],v[1])-cx0)*1000]
    sol=least_squares(res,[u,L1['trunk']],bounds=([-20,-20],[20,89])); u,th=sol.x
    s=state2(C,rot,r['phi'],r['psi'],f,u); hf=hipflex(s,th)
    stage2.append(dict(knee_flex=float(-f),tibrot=float(u),trunk=float(th),hip_flex=hf,pelvis_drop_mm=float((H0[1]-s['H'][1])*1000),residual_mm=float(np.abs(sol.fun).max())))
    if th>60 or hf>120: break
ok=[q for q in stage2 if q['trunk']<=60 and q['hip_flex']<=120 and q['residual_mm']<0.5]
D2=ok[-1]; print('stage2 deepest: knee %.0f hip %.0f trunk %.0f tibrot %.1f drop %.0f mm'%(D2['knee_flex'],D2['hip_flex'],D2['trunk'],D2['tibrot'],D2['pelvis_drop_mm']))
# stage 3: contacts at the deepest pose
from symmetric import unique_surface, sgap
from scipy.spatial import cKDTree
t=json.load(open(os.path.join(ROOT,'data_sym','axial-track.json'))); keys=[json.loads(k) for k in t['meshKeys']]
idx={(k[2],k[4]):i for i,k in enumerate(keys)}; fr0=t['frames'][0]['matrices']
restP=M(HP['sides']['r']['meshes']['pelvis']['restToWorld'])
FR=np.load(os.path.join(ROOT,'data','vhm','femur_right_world.npy')).astype(float)
Wp=M(fr0[idx[('pelvis','HIP_RIGHT.stl')]])@np.linalg.inv(restP); PEL0=tf(Wp,np.load(os.path.join(ROOT,'data','vhm','hip_right_world.npy')).astype(float))
def near(A,B,rr=0.015):
    k=cKDTree(B[0]).query(A[0],distance_upper_bound=rr)[0]<rr; return (A[0][k],A[1][k])
def gap(Ap,Bp):
    A=unique_surface(Ap); B=unique_surface(Bp); a=near(A,B); b=near(B,A)
    if len(a[0])==0 or len(b[0])==0: return None
    g,ga,gb=sgap(a,b); return float(g)
s=state2(C,rot,r['phi'],r['psi'],-D2['knee_flex'],D2['tibrot']); fem=tf(s['W']@s['Rf'],FR)
Hst=s00['H']
def Rz(a): c,s_=np.cos(a),np.sin(a); T=np.eye(4); T[:2,:2]=[[c,-s_],[s_,c]]; return T
def pel(share):
    T=np.eye(4); T[:3,3]=-Hst; B=np.eye(4); B[:3,3]=s['H']; return tf(B@Rz(-np.radians(D2['trunk']*share))@T,PEL0)
contacts=dict(femur_tibia=gap(fem,tf(s['Tt'],mesh('tibia','r'))),femur_pelvis_share1=gap(fem,pel(1.0)),femur_pelvis_share05=gap(fem,pel(0.5)))
print('stage3 contacts mm',{k:(round(v,2) if v is not None else None) for k,v in contacts.items()})
json.dump(dict(foot_path='results/rearfoot_path_r_stjB_couple0.5_drift60.json',stage1=stage1,stage2=stage2,deepest=D2,contacts=contacts),open(os.path.join(ROOT,'results','squat_v5.json'),'w'),indent=1)
