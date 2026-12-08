from common import *
from scipy.spatial import cKDTree
_cache={}
def surf(name,s):
    k=(name,s)
    if k in _cache: return _cache[k]
    p=mesh(name,s); tri=p.reshape(-1,3,3)
    q=np.round(p*1e6).astype(np.int64)
    u,inv=np.unique(q,axis=0,return_inverse=True); inv=inv.ravel()
    V=u/1e6
    fn=np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0])  # area-weighted
    N=np.zeros_like(V); 
    for j in range(3): np.add.at(N,inv[j::3],fn)
    N/=np.linalg.norm(N,axis=1,keepdims=True)+1e-15
    F=inv.reshape(-1,3)
    _cache[k]=(V,N,F); return V,N,F
def signed_gap(A,Ma,B,Mb,maskA=None,maskB=None):
    """signed distance of A's vertices to B's surface (nearest-vertex normal sign). negative=inside B."""
    Va,Na,_=A; Vb,Nb,_=B
    if maskA is not None: Va=Va[maskA]
    if maskB is not None: Vb,Nb=Vb[maskB],Nb[maskB]
    wa=tf(Ma,Va); wb=tf(Mb,Vb); nb=Nb@Mb[:3,:3].T
    t=cKDTree(wb); d,i=t.query(wa)
    sd=np.einsum('ij,ij->i',wa-wb[i],nb[i])
    sgn=np.where(sd<0,-1,1)
    return sgn*d, wa, i
