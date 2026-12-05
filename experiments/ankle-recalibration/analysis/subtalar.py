import sys,os,json;sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from fast import *
from scipy.sparse.csgraph import connected_components
from scipy.sparse import coo_matrix
def facets(s,A0,maxgap=0.004):
    tal=surf('talus',s); cal=surf('calcaneus',s)
    g,w,_=signed_gap(cal,A0[3],tal,A0[2])          # calcaneus verts to talus surface
    n=cal[1]@A0[3][:3,:3].T
    # normal pointing toward talus: compare with vector to nearest talus point
    tw=tf(A0[2],tal[0]); T=cKDTree(tw); d,i=T.query(w); v=tw[i]-w; v/=np.linalg.norm(v,axis=1,keepdims=True)+1e-12
    sel=(g<maxgap)&(g>-0.002)&((n*v).sum(1)>0.5)
    P=w[sel]; N=n[sel]
    pairs=cKDTree(P).query_pairs(0.0015,output_type='ndarray')
    m=coo_matrix((np.ones(len(pairs)),(pairs[:,0],pairs[:,1])),shape=(len(P),len(P)))
    k,lab=connected_components(m,directed=False)
    sizes=np.bincount(lab); order=np.argsort(-sizes)
    comps=[(P[lab==c],N[lab==c],np.where(sel)[0][lab==c]) for c in order[:4] if sizes[c]>30]
    return comps,g
if __name__=='__main__':
    for s in 'rl':
        A0=atlas_frame(s,'ankle',0)
        comps,g=facets(s,A0)
        print(s,'components',[len(c[0]) for c in comps])
        for P,N,idx in comps:
            print('   centroid (mm)',(P.mean(0)*1000).round(1),'mean normal',N.mean(0).round(2),'area-ish pts',len(P))

XCUT={'r':(0.016,0.023),'l':(0.017,0.024)}
def split_facets(s,A0):
    comps,g=facets(s,A0,maxgap=0.0035)
    P,N,idx=comps[0]
    a,b=XCUT[s]
    post=P[:,0]<a; ant=P[:,0]>b
    return (P[post],N[post]),(P[ant],N[ant])
def fit_cyl_free(P,ax0):
    from fitaxis import fit_cylinder
    return fit_cylinder(P,ax0)
