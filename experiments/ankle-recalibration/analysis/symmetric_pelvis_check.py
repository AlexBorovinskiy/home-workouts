"""Pelvic connection checks for the symmetric model (standing, symmetric frame). Writes results/symmetric-pelvis.json."""
import os,sys,json;sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from symmetric import *
from scipy.optimize import least_squares
ROOT=os.path.join(os.path.dirname(os.path.abspath(__file__)),'..')
t=json.load(open(os.path.join(ROOT,'data_sym','axial-track.json'))); keys=[json.loads(k) for k in t['meshKeys']]
idx={(k[2],k[4]):i for i,k in enumerate(keys)}; G=M(t['symmetricFrame']['transform']); fr0=t['frames'][0]['matrices']
restFR=M(HIP['sides']['r']['meshes']['femur']['restToWorld']); restP=M(HIP['sides']['r']['meshes']['pelvis']['restToWorld'])
FR=np.load(D+'vhm/femur_right_world.npy').astype(float); locF=(FR-restFR[:3,3])@restFR[:3,:3]
Wr=M(fr0[idx[('femur_r',None)]]); Wl=M(fr0[idx[('femur_l',None)]])
femR=tf(Wr,locF); femL=tf(Wl,flip_winding(locF*[1,1,-1]))
Wp=M(fr0[idx[('pelvis','HIP_RIGHT.stl')]])@np.linalg.inv(restP)
pelR=tf(Wp,np.load(D+'vhm/hip_right_world.npy').astype(float)); pelL=tf(Wp,np.load(D+'vhm/hip_left_world.npy').astype(float)); sac=tf(Wp,np.load(D+'vhm/sacrum_world.npy').astype(float))
sFR,sFL,sPR,sPL,sS=map(unique_surface,(femR,femL,pelR,pelL,sac))
def near(A,B,r=0.02):
    k=cKDTree(B[0]).query(A[0])[0]<r; return (A[0][k],A[1][k])
out={'femurPoseDet':[float(np.linalg.det(Wr[:3,:3])),float(np.linalg.det(Wl[:3,:3]))],
     'femurMirrorResidualM':float(np.abs(femL.reshape(-1,3,3)[:,[0,2,1]].reshape(-1,3)-femR*[1,1,-1]).max()),
     'outwardNormalFraction':{'femur_r':outward_fraction(*sFR),'femur_l_mirrored':outward_fraction(*sFL)}}
for nm,F,P in (('femur_r-pelvis_r',sFR,sPR),('femur_l-pelvis_l',sFL,sPL),('femur_l-pelvis_r',sFL,sPR),('femur_l-sacrum',sFL,sS)):
    a=near(F,P); b=near(P,F)
    if len(a[0])==0 or len(b[0])==0: out[nm]=None; continue
    g,ga,gb=sgap(a,b); out[nm]=dict(minGapMm=g,penetratingVerts=int((ga<0).sum()+(gb<0).sum()))
def sphere(P):
    r=lambda x: np.linalg.norm(P-x[:3],axis=1)-x[3]; x=least_squares(r,np.r_[P.mean(0),0.025]).x; return x[:3],x[3]
for s,F,P in (('r',femR,pelR),('l',femL,pelL)):
    c0=tf(G,cR)*([1,1,1] if s=='r' else [1,1,-1])
    h=F[np.linalg.norm(F-c0,axis=1)<0.03]; hc,hr=sphere(h); h=F[np.abs(np.linalg.norm(F-hc,axis=1)-hr)<0.003]; hc,hr=sphere(h)
    a=P[np.abs(np.linalg.norm(P-hc,axis=1)-hr-0.002)<0.004]; ac,ar=sphere(a)
    out[f'head_{s}']=dict(headCentre=hc.tolist(),headRadiusMm=hr*1000,acetabulumCentre=ac.tolist(),acetabulumRadiusMm=ar*1000,offsetMm=float(np.linalg.norm(hc-ac)*1000))
out['interFemoralMinDistanceMm']=float(cKDTree(femR[::20]).query(femL[::20])[0].min()*1000)
print(json.dumps(out,indent=1))
json.dump(out,open(os.path.join(ROOT,'results','symmetric-pelvis.json'),'w'),indent=1)
