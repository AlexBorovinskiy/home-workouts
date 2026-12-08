import sys,os,json;sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from midfoot_gaps import *
from subtalar_search import hemisphere
from scipy.optimize import least_squares
def sphere_fit(P):
    def r(x): return np.linalg.norm(P-x[:3],axis=1)-x[3]
    c0=P.mean(0); x=least_squares(r,np.r_[c0+np.array([-0.02,0,0]),0.02]).x; res=r(x); return x[:3],x[3],np.sqrt(np.mean(res**2))
class TCN:
    def __init__(s_,s):
        s_.s=s; A0=atlas_frame(s,'ankle',0); s_.A0=A0; s_.T=A0[2]; s_.C=A0[3]
        s_.tc=Pair('talus',s,'calcaneus',s,Ma0=s_.T,Mb0=s_.C); s_.tn=Pair('talus',s,'navicular',s,Ma0=s_.T,Mb0=s_.C)
        # talar head articular points: talus verts within 3 mm of navicular
        tal=surf('talus',s); nav=surf('navicular',s); tw=tf(s_.T,tal[0]); nw=tf(s_.C,nav[0])
        d=cKDTree(nw).query(tw)[0]; s_.head=tw[d<0.003]
        s_.hc,s_.hR,s_.hrms=sphere_fit(s_.head)
        s_.S=STJ(s)
    def gaps(s_,Mdelta):
        Mc=Mdelta@s_.C
        return s_.tc.gap(s_.T,Mc), s_.tn.gap(s_.T,Mc)
    def seat(s_,Mdelta):
        Mc=Mdelta@s_.C; S=s_.S
        return S.facet_gap(Mc,S.Pp)-S.facet_gap(s_.C,S.Pp), S.facet_gap(Mc,S.Pa)-S.facet_gap(s_.C,S.Pa)
def rng(J,ax,c,lim=36,step=3,tol=0.0):
    out={}
    for sg in (1,-1):
        last=0
        for a in np.arange(step,lim+0.1,step):
            gc,gn=J.gaps(rot_about(ax,c,sg*a))
            if min(gc,gn)<-tol: break
            last=a
        out[sg]=last
    return -out[-1],out[1]
if __name__=='__main__':
    s=sys.argv[1]; J=TCN(s)
    print(s,'talar head sphere R %.1f mm rms %.2f'%(J.hR*1000,J.hrms*1000),flush=True)
    rig=unit(np.array(atlas['sides'][s]['axes']['subtalar']['axis'])); rp=np.array(atlas['sides'][s]['axes']['subtalar']['pivotM'])
    print('rig axis+pivot range',rng(J,rig,rp),'rig axis through head centre',rng(J,rig,J.hc),flush=True)
    res=[]
    for ax in hemisphere(5):
        lo,hi=rng(J,ax,J.hc)
        res.append(dict(axis=ax.tolist(),lo=float(lo),hi=float(hi),range=float(hi-lo)))
    json.dump(dict(head_centre=J.hc.tolist(),head_R_mm=J.hR*1000,head_rms_mm=J.hrms*1000,results=res),open(f'results/tcn_search_{s}.json','w'))
    for r in sorted(res,key=lambda r:-r['range'])[:8]: print(np.round(r['axis'],3),r['lo'],r['hi'])
