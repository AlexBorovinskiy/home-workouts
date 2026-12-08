import sys,os,json;sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from subtalar import *
from family import circle_centre
from sweep import rot_about
class STJ:
    def __init__(s_,s):
        s_.s=s; A0=atlas_frame(s,'ankle',0); s_.A0=A0
        tal=surf('talus',s); cal=surf('calcaneus',s)
        tw=tf(A0[2],tal[0]); s_.tw=tw; s_.tn=tal[1]@A0[2][:3,:3].T; s_.tT=cKDTree(tw)
        cw=tf(A0[3],cal[0]); cn=cal[1]@A0[3][:3,:3].T
        near_c=s_.tT.query(cw)[0]<0.012; s_.cV=cal[0][near_c]; s_.cN=cal[1][near_c]   # calcaneus local, near talus
        s_.calV,s_.calN=cal[0],cal[1]; s_.calT=cKDTree(cal[0])
        near_t=cKDTree(cw).query(tw)[0]<0.012; s_.tw2,s_.tn2=tw[near_t],s_.tn[near_t]
        (s_.Pp,_),(s_.Pa,_)=split_facets(s,A0)
    def gap(s_,Mcal):
        cw=tf(Mcal,s_.cV); d,i=s_.tT.query(cw); sd=np.einsum('ij,ij->i',cw-s_.tw[i],s_.tn[i]); g1=np.where(sd<0,-d,d)
        inv=np.linalg.inv(Mcal); q=tf(inv,s_.tw2); d,i=s_.calT.query(q); sd=np.einsum('ij,ij->i',q-s_.calV[i],s_.calN[i]); g2=np.where(sd<0,-d,d)
        return min(g1.min(),g2.min())*1000
    def facet_gap(s_,Mcal,P):
        # P are calcaneus facet points in world at donor zero -> move with calcaneus delta
        q=tf(Mcal@np.linalg.inv(s_.A0[3]),P); d,i=s_.tT.query(q); return np.median(d)*1000
def hemisphere(step_deg):
    out=[]
    for el in np.arange(-90,90.1,step_deg):
        n=max(1,int(round(360*np.cos(np.radians(el))/step_deg)))
        for az in np.linspace(0,360,n,endpoint=False):
            e,a=np.radians(el),np.radians(az); v=np.array([np.cos(e)*np.cos(a),np.sin(e),np.cos(e)*np.sin(a)])
            if v[0]>=0: out.append(v)   # anterior hemisphere (axis sign convention)
    return out
def evaluate_axis(J,ax,angles=(-30,-24,-18,-12,-6,6,12,18,24),tol=0.0):
    c,R,rms=circle_centre(J.Pp,ax)
    if not (0.008<R<0.08): return None
    g0p=J.facet_gap(J.A0[3],J.Pp); g0a=J.facet_gap(J.A0[3],J.Pa)
    lo=hi=0; seated=[]
    for sgn in (1,-1):
        for a in sorted([x for x in angles if x*sgn>0],key=abs):
            M=rot_about(ax,c,a)@J.A0[3]; g=J.gap(M)
            if g< -tol: break
            seated.append(max(abs(J.facet_gap(M,J.Pp)-g0p),abs(J.facet_gap(M,J.Pa)-g0a)))
            if sgn>0: hi=a
            else: lo=a
    return dict(axis=ax.tolist(),centre=c.tolist(),R_mm=R*1000,rms_mm=rms*1000,lo=lo,hi=hi,range=hi-lo,seat_dev_mm=max(seated) if seated else None)
if __name__=='__main__':
    s=sys.argv[1]; step=float(sys.argv[2]) if len(sys.argv)>2 else 8
    J=STJ(s); res=[]
    H=hemisphere(step); print(s,'directions',len(H),flush=True)
    for k,ax in enumerate(H):
        r=evaluate_axis(J,ax)
        if r: res.append(r)
        if k%50==0: print(k,flush=True)
    json.dump(res,open(f'results/stj_search_{s}.json','w'))
    top=sorted(res,key=lambda r:(-r['range'],r['seat_dev_mm'] or 9))[:10]
    for r in top: print(np.round(r['axis'],3),'R %.1f rms %.2f range [%d,%d] seat %.2f'%(r['R_mm'],r['rms_mm'],r['lo'],r['hi'],r['seat_dev_mm'] or -1))
