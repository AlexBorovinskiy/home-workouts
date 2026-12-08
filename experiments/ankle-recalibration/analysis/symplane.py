import numpy as np,json
from scipy.spatial import cKDTree
S=np.diag([1.,1.,-1.])
def icp(P,Q,iters=60,trim=0.9):
    T=cKDTree(Q); R=np.eye(3); t=np.zeros(3)
    for i in range(iters):
        X=P@R.T+t; d,j=T.query(X); keep=d<=np.quantile(d,trim)
        A=X[keep]; B=Q[j[keep]]; ca,cb=A.mean(0),B.mean(0); H=(A-ca).T@(B-cb); U,_,Vt=np.linalg.svd(H)
        D=np.diag([1,1,np.sign(np.linalg.det(Vt.T@U.T))]); dR=Vt.T@D@U.T; R=dR@R; t=dR@(t-ca)+cb
    d,_=T.query(P@R.T+t); return R,t,d
def plane_from(R,t):
    """p -> R S p + t is an improper isometry; if a reflection, R S has eigenvalue -1 with eigenvector n."""
    M=R@S; w,v=np.linalg.eig(M); i=np.argmin(np.abs(w+1)); n=np.real(v[:,i]); n/=np.linalg.norm(n)
    if n[2]<0: n=-n
    d=0.5*n@t     # reflection p'=p-2(n.p-d)n -> translation 2 d n
    resid_rot=np.degrees(np.arccos(np.clip((np.trace(M@ (np.eye(3)-2*np.outer(n,n)))-1)/2,-1,1)))
    return n,d,resid_rot
if __name__=='__main__':
    import os,sys; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__))); from common import D
    rng=np.random.default_rng(0)
    HR=np.load(D+'vhm/hip_right_world.npy').astype(float); HL=np.load(D+'vhm/hip_left_world.npy').astype(float)
    a=HR[rng.choice(len(HR),40000,replace=False)]; b=HL[rng.choice(len(HL),40000,replace=False)]
    R,t,d=icp(a@S.T,b)
    n,dd,rr=plane_from(R,t)
    print('pelvis: mirror(R)->L residual median %.2f p95 %.2f mm; plane normal %s offset %.2f mm; non-reflection residual %.2f deg; tilt from z %.2f deg'%(np.median(d)*1000,np.quantile(d,.95)*1000,np.round(n,4),dd*1000,rr,np.degrees(np.arccos(n[2]))))
    SA=np.load(D+'vhm/sacrum_world.npy').astype(float); s=SA[rng.choice(len(SA),40000,replace=False)]
    R2,t2,d2=icp(s@S.T,s)
    n2,dd2,rr2=plane_from(R2,t2)
    print('sacrum self-mirror residual median %.2f p95 %.2f mm; plane normal %s offset %.2f mm; tilt %.2f deg'%(np.median(d2)*1000,np.quantile(d2,.95)*1000,np.round(n2,4),dd2*1000,np.degrees(np.arccos(n2[2]))))
    h=json.load(open(D+'ct-hip.json')); cR=np.array(h['sides']['r']['centerM']); cL=np.array(h['sides']['l']['centerM'])
    for nm,(nn,de) in {'rig z=0':(np.array([0,0,1.]),0.0),'pelvis':(n,dd),'sacrum':(n2,dd2)}.items():
        refl=cR-2*(nn@cR-de)*nn
        print('  plane %-8s: mirrored right hip centre vs donor left: %.2f mm'%(nm,np.linalg.norm(refl-cL)*1000))
    json.dump(dict(pelvis=dict(normal=n.tolist(),offset=dd,residual_median_mm=float(np.median(d)*1000)),sacrum=dict(normal=n2.tolist(),offset=dd2)),open('results/symplane.json','w'),indent=1)
