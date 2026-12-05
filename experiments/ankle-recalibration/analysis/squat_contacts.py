"""v4c: bone contacts along the free-trunk squat (results/squat_depth.json) on the symmetric model.
Femur = reference femur carried by the knee hinge (+ tibial rotation) from the tibia; pelvis = standing pelvis
translated with the hip centre and pitched about it by PELVIS_SHARE * trunk pitch (1.0 = rigid lumbar spine,
worst case for anterior hip impingement; 0.5 = lumbar spine takes half). Signed gaps (mm, nearest vertex with
area-weighted normals): femur-tibia, femur-pelvis (incl. head-acetabulum), femur-fibula.
Patella and soft tissue are not modelled."""
import os,sys,json
HERE=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,HERE)
ROOT=os.path.join(HERE,'..')
os.environ.setdefault('ANKLE_DATA',os.path.join(ROOT,'data_sym'))
import squat_sym as Q
from squat_sym import *
from symmetric import unique_surface, sgap
from scipy.spatial import cKDTree
VHM=os.path.join(ROOT,'data','vhm')
R=json.load(open(os.path.join(ROOT,'results','squat_sym.json'))); DEP=json.load(open(os.path.join(ROOT,'results','squat_depth.json')))
C,rot0,psi0=setup(); Q.SH0=R['reference']['SH0']; H0v=np.array(R['reference']['H0'])
t=json.load(open(os.path.join(ROOT,'data_sym','axial-track.json'))); keys=[json.loads(k) for k in t['meshKeys']]
idx={(k[2],k[4]):i for i,k in enumerate(keys)}; fr0=t['frames'][0]['matrices']
restFR=M(HP['sides']['r']['meshes']['femur']['restToWorld']); restP=M(HP['sides']['r']['meshes']['pelvis']['restToWorld'])
FR=np.load(os.path.join(VHM,'femur_right_world.npy')).astype(float)
Wp=M(fr0[idx[('pelvis','HIP_RIGHT.stl')]])@np.linalg.inv(restP)
PEL0=tf(Wp,np.load(os.path.join(VHM,'hip_right_world.npy')).astype(float))
TIB=mesh('tibia','r'); FIB=mesh('fibula','r')
def femur_world(s): return tf(s['W']@s['Rf'],FR)
# standing consistency against the archived femur pose
x0=R['reference']['standing_x']; s0=state2(C,21.30,*x0)
femA=tf(M(fr0[idx[('femur_r',None)]]),(FR-restFR[:3,3])@restFR[:3,:3])
stand_err=float(np.abs(femur_world(s0)-femA).max()*1000)
H_st=s0['H']
def Rz(a):
    c,s_=np.cos(a),np.sin(a); T=np.eye(4); T[:2,:2]=[[c,-s_],[s_,c]]; return T
def pelvis_world(H,theta,share):
    T=np.eye(4); T[:3,3]=-H_st; B=np.eye(4); B[:3,3]=H
    return tf(B@Rz(-np.radians(theta*share))@T,PEL0)
def near(A,B,r=0.015):
    k=cKDTree(B[0]).query(A[0],distance_upper_bound=r)[0]<r; return (A[0][k],A[1][k])
def gap(Ap,Bp):
    A=unique_surface(Ap); B=unique_surface(Bp); a=near(A,B); b=near(B,A)
    if len(a[0])==0 or len(b[0])==0: return None
    return float(sgap(a,b)[0])
out=dict(standing_femur_error_mm=stand_err,variants={})
print('standing femur pose error vs archive: %.3f mm'%stand_err)
for name,v in DEP['variants'].items():
    fz=v['frozen_row']; rows=[]
    for r in v['rows'][::2]+[v['rows'][-1]]:
        s=state2(C,fz['rot'],fz['stj'],fz['cj'],-r['knee_flex'],fz['tibrot'])
        Tt=s['Tt']; fem=femur_world(s)
        e=dict(knee_flex=r['knee_flex'],hip_flex=r['hip_flex'],theta=r['theta'],
               femur_tibia=gap(fem,tf(Tt,TIB)),femur_fibula=gap(fem,tf(Tt,FIB)))
        for sh in (1.0,0.5): e[f'femur_pelvis_share{sh}']=gap(fem,pelvis_world(s['H'],r['theta'],sh))
        rows.append(e); print(name,{k:(round(x,2) if isinstance(x,float) else x) for k,x in e.items()},flush=True)
    out['variants'][name]=rows
json.dump(out,open(os.path.join(ROOT,'results','squat_contacts.json'),'w'),indent=1)
# decompose the standing femur mismatch into a rotation about the hip centre
A=femur_world(s0)[::50]; B=femA[::50]; ca,cb=A.mean(0),B.mean(0)
U,S_,Vt=np.linalg.svd((A-ca).T@(B-cb)); Rk=(U@Vt).T
if np.linalg.det(Rk)<0: Vt[-1]*=-1; Rk=(U@Vt).T
ang=float(np.degrees(np.arccos(np.clip((np.trace(Rk)-1)/2,-1,1)))); w=np.array([Rk[2,1]-Rk[1,2],Rk[0,2]-Rk[2,0],Rk[1,0]-Rk[0,1]]); w=w/np.linalg.norm(w)
fa=unit(FR.mean(0)-hc)  # rough femoral long axis in reference
out['standing_femur_mismatch']=dict(rotation_deg=ang,axis=w.tolist(),hip_centre_shift_mm=float(np.linalg.norm(femur_world(s0).mean(0)-femA.mean(0))*1000))
print('standing femur mismatch: rotation %.2f deg about'%ang,np.round(w,3))
json.dump(out,open(os.path.join(ROOT,'results','squat_contacts.json'),'w'),indent=1)
# sensitivity: femoral axial rotation about the hip-knee line (positive = internal for the right leg),
# at the deepest admitted free-trunk pose. The standing mismatch above says the archive femur is internally
# rotated relative to the hinge-reconstructed one.
def rot_line(a,b,deg):
    return rot_about(unit(b-a),a,deg)
sens={}
for name,v in DEP['variants'].items():
    fz=v['frozen_row']; r=v['last']
    s=state2(C,fz['rot'],fz['stj'],fz['cj'],-r['knee_flex'],fz['tibrot']); fem=femur_world(s)
    sgn=1.0 if np.cross(s['K']-s['H'],[1,0,0])@np.array([0,0,1])<0 else -1.0
    p=s['H']+0.5*(s['K']-s['H'])+np.array([0.02,0,0])
    sg=1.0 if (tf(rot_line(s['H'],s['K'],10),p)-p)[2]<0 else -1.0   # +10 deg must turn the anterior shaft medially
    rows=[]
    for d in (-10,-5,0,5,10,15,20,25):
        fx=tf(rot_line(s['H'],s['K'],sg*d),fem); e=dict(internal_rotation_deg=d)
        for sh in (1.0,0.5):
            P=pelvis_world(s['H'],r['theta'],sh); A=unique_surface(fx); B=unique_surface(P); aa=near(A,B); bb=near(B,A)
            g,ga,gb=sgap(aa,bb); i=int(np.argmin(ga)); j=int(np.argmin(gb))
            pt=aa[0][i] if ga[i]<=gb[j] else bb[0][j]
            e[f'femur_pelvis_share{sh}']=float(g); e[f'contact_dist_from_hip_mm_share{sh}']=float(np.linalg.norm(pt-s['H'])*1000)
        rows.append(e); print(name,'deepest',{k:round(x,2) for k,x in e.items()},flush=True)
    sens[name]=dict(pose=r,rows=rows)
out['femoral_rotation_sensitivity']=sens
json.dump(out,open(os.path.join(ROOT,'results','squat_contacts.json'),'w'),indent=1)
