import sys,os,json;sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from midfoot_gaps import *
from subtalar_search import hemisphere
from sweep import rot_about
FORE_BLOCK=['navicular','cuboid','medial_cuneiform','intermediate_cuneiform','lateral_cuneiform','metatarsal_1','metatarsal_2','metatarsal_3','metatarsal_4','metatarsal_5']
class CJ:
    """forefoot block (calc-local meshes) rotates relative to rearfoot (talus+calcaneus at donor zero)."""
    def __init__(s_,s):
        s_.s=s; A0=atlas_frame(s,'ankle',0); s_.T=A0[2]; s_.C=A0[3]
        s_.cc=Pair('calcaneus',s,'cuboid',s,Ma0=s_.C,Mb0=s_.C); s_.tn=Pair('talus',s,'navicular',s,Ma0=s_.T,Mb0=s_.C)
        s_.cn=Pair('calcaneus',s,'navicular',s,Ma0=s_.C,Mb0=s_.C)
        H=json.load(open(f'results/tcn_search_{s}.json')); s_.hc=np.array(H['head_centre'])
        # CC articular points on calcaneus
        cal=surf('calcaneus',s); cub=surf('cuboid',s); cw=tf(s_.C,cal[0]); uw=tf(s_.C,cub[0])
        d=cKDTree(uw).query(cw)[0]; s_.ccP=cw[d<0.0035]
        s_.cub_tree=cKDTree(uw)
    def gaps(s_,D):   # D: delta applied to forefoot block in reference frame
        Mf=D@s_.C
        return s_.cc.gap(s_.C,Mf), s_.tn.gap(s_.T,Mf), s_.cn.gap(s_.C,Mf)
    def cc_seat(s_,D):
        q=tf(np.linalg.inv(D),s_.ccP); return np.median(s_.cub_tree.query(q)[0])*1000
def rng(J,ax,c,lim=30,step=3,tol=0.0):
    out={}
    for sg in (1,-1):
        last=0
        for a in np.arange(step,lim+0.1,step):
            g=J.gaps(rot_about(ax,c,sg*a))
            if min(g)<-tol: break
            last=a
        out[sg]=last
    return -out[-1],out[1]
if __name__=='__main__':
    s=sys.argv[1]; J=CJ(s)
    g0=J.gaps(np.eye(4)); s0=J.cc_seat(np.eye(4)); print(s,'donor zero CC/TN/CN gaps',np.round(g0,2),'CC seat median %.2f'%s0,'CC pts',len(J.ccP),flush=True)
    res=[]
    for ax in hemisphere(6):
        lo,hi=rng(J,ax,J.hc)
        if hi-lo<6: continue
        seat=max(abs(J.cc_seat(rot_about(ax,J.hc,a))-s0) for a in (lo,hi) if a!=0)
        res.append(dict(axis=ax.tolist(),lo=float(lo),hi=float(hi),range=float(hi-lo),cc_seat_dev=float(seat)))
    json.dump(dict(head_centre=J.hc.tolist(),results=res),open(f'results/chopart_search_{s}.json','w'))
    for r in sorted(res,key=lambda r:(-r['range'],r['cc_seat_dev']))[:10]: print(np.round(r['axis'],3),r['lo'],r['hi'],'seat %.2f'%r['cc_seat_dev'])
