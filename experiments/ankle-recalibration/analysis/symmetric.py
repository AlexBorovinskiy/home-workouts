import sys,os,json;sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from common import *
from scipy.spatial import cKDTree
SP=json.load(open(os.environ.get('SYMPLANE',os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','results','symplane.json'))))
n=np.array(SP['pelvis']['normal']); dpl=SP['pelvis']['offset']
REF=np.eye(4); REF[:3,:3]=np.eye(3)-2*np.outer(n,n); REF[:3,3]=2*dpl*n      # reflection about pelvic plane (reference coords)
def reflect_pts(P): return P@REF[:3,:3].T+REF[:3,3]
def mirror_pose(M):       # pose of mirrored bone whose local verts are S*p
    S=np.diag([1.,1.,-1.,1.]); return REF@M@S
def unique_surface(P):
    tri=P.reshape(-1,3,3); q=np.round(P*1e6).astype(np.int64); u,inv=np.unique(q,axis=0,return_inverse=True); inv=inv.ravel(); V=u/1e6
    fn=np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0]); N=np.zeros_like(V)
    for j in range(3): np.add.at(N,inv[j::3],fn)
    N/=np.linalg.norm(N,axis=1,keepdims=True)+1e-15; return V,N
def flip_winding(P):
    t=P.reshape(-1,3,3).copy(); t[:,[1,2]]=t[:,[2,1]]; return t.reshape(-1,3)
def sgap(A,B):
    """signed min gap mm between two world surfaces (V,N)"""
    VA,NA=A; VB,NB=B
    def one(X,V,N):
        T=cKDTree(V); d,i=T.query(X); sd=np.einsum('ij,ij->i',X-V[i],N[i]); return np.where(sd<0,-d,d)
    ga=one(VA,VB,NB); gb=one(VB,VA,NA); return min(ga.min(),gb.min())*1000, ga, gb
def outward_fraction(V,N): 
    c=V.mean(0); return float((((V-c)*N).sum(1)>0).mean())

HIP=json.load(open(D+'ct-hip.json'))
cR=np.array(HIP['sides']['r']['centerM']); cL=np.array(HIP['sides']['l']['centerM'])
REFL=REF.copy(); REFL[:3,3]+=cL-(REF@np.r_[cR,1])[:3]     # reflection + placement at the donor left hip centre
def mirror_pose_L(M):
    S=np.diag([1.,1.,-1.,1.]); return REFL@M@S

def align_to_z(nv,d):
    z=np.array([0,0,1.]); v=np.cross(nv,z); s_=np.linalg.norm(v); c_=nv@z
    K=np.array([[0,-v[2],v[1]],[v[2],0,-v[0]],[-v[1],v[0],0]])
    R=np.eye(3)+K+K@K*((1-c_)/(s_**2)) if s_>1e-12 else np.eye(3)
    T=np.eye(4); T[:3,:3]=R; T[2,3]=-d      # plane n.x=d maps to z=0 (R n = z, so z-coordinate of R x = n.x)
    return T
TSYM=align_to_z(n,dpl)
S4=np.diag([1.,1.,-1.,1.])
