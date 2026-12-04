import sys,os,json;sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from stance import *
from midfoot_gaps import Pair
from scipy.optimize import least_squares, brentq
STJ_CHOICE={'r':[-0.981,-0.174,-0.087],'l':[0.95,0.259,-0.172]}
class Chain:
    def __init__(s_,s):
        s_.s=s; L=Leg(s); s_.L=L; s_.J=L.J; s_.A0=L.A0
        H=json.load(open(f'results/tcn_search_{s}.json')); s_.sc=np.array(H['head_centre']); s_.sax=unit(np.array(STJ_CHOICE[s]))
        s_.tc=Pair('talus',s,'calcaneus',s,Ma0=s_.A0[2],Mb0=s_.A0[3]); s_.tn=Pair('talus',s,'navicular',s,Ma0=s_.A0[2],Mb0=s_.A0[3])
        s_.ctib=Pair('calcaneus',s,'tibia',s,Ma0=s_.A0[3],Mb0=s_.A0[0]); s_.cfib=Pair('calcaneus',s,'fibula',s,Ma0=s_.A0[3],Mb0=s_.A0[1])
        s_.prox=tibia_axis_local(s)[1]
        f,n=foot_frame({k:tf(L.Tcal,v) for k,v in L.lm.items()}); up=np.array([0,1.,0])
        s_.fwd=unit(f-up*(f@up)); s_.up=up; s_.lat=np.cross(s_.fwd,up)
    def rel(s_,rot,phi):
        """reference-frame poses (tibia fixed at A0[0]): talus, calcaneus(+forefoot)"""
        Rn=rot_about(s_.L.ax,s_.L.c,rot); Rs=rot_about(s_.sax,s_.sc,phi)
        return Rn@s_.A0[2], Rn@Rs@s_.A0[3]
    def world(s_,rot,phi):
        tal,cal=s_.rel(rot,phi); W=s_.L.Tcal@np.linalg.inv(cal)   # foot planted exactly as standing
        return W@s_.A0[0], W@tal, s_.L.Tcal, W
    def gaps(s_,rot,phi):
        tal,cal=s_.rel(rot,phi); gt,gf,_=s_.J.gap(tal)
        return dict(tibia=gt,fibula=gf,talus_calc=s_.tc.gap(tal,cal),talus_nav=s_.tn.gap(tal,cal),
                    calc_tibia=s_.ctib.gap(cal,s_.A0[0]),calc_fibula=s_.cfib.gap(cal,s_.A0[1]))
    def standing(s_):
        d_old=tib_dir(s_.s,s_.L.Ttib)
        def res(x): return (tib_dir(s_.s,s_.world(*x)[0])-d_old)*100
        best=min((least_squares(res,x0) for x0 in ([20,0],[20,10],[25,-5],[15,15])),key=lambda r:r.cost)
        return best.x

def shank(C,Ttib):
    d=tib_dir(C.s,Ttib); return float(np.degrees(np.arctan2(d@C.fwd,d@C.up))),float(np.degrees(np.arctan2(d@C.lat,d@C.up)))
def standing_sagittal(C,phi):
    target=shank(C,C.L.Ttib)[0]
    f=lambda r: shank(C,C.world(r,phi)[0])[0]-target
    return brentq(f,0,45)
def coupled_sweep(C,rot0,phi0,kmax=50,step=1.0,couple=True,phi_lim=(-1,40)):
    k0=tf(C.world(rot0,phi0)[0],C.prox)
    rows=[];phi=phi0
    for k in np.arange(0,kmax+0.01,step):
        rot=rot0+k
        if couple and k>0:
            g=lambda p:(tf(C.world(rot,p)[0],C.prox)-k0)@C.lat
            a,b=phi_lim
            try: phi=brentq(g,a,b)
            except ValueError:
                phi=min((a,b),key=lambda p:abs(g(p)))
        Ttib=C.world(rot,phi)[0]; sf,ss=shank(C,Ttib); kn=(tf(Ttib,C.prox)-k0)*1000
        gp=C.gaps(rot,phi)
        rows.append(dict(k=float(k),rot=float(rot),phi=float(phi),clin=float(C.J.clinical(C.rel(rot,phi)[0])),shank_fwd=sf,shank_side=ss,
                         knee_fwd_mm=float(kn@C.fwd),knee_lat_mm=float(kn@C.lat),knee_up_mm=float(kn@C.up),**{k_:float(v) for k_,v in gp.items()}))
    return rows
def limit(rows,tol=0.0,keys=('tibia','fibula','talus_calc','talus_nav','calc_fibula'),base=None):
    base=base or rows[0]
    ok=lambda r: all(r[k]>=min(-tol, base[k]-tol) if base[k]<0 else r[k]>=-tol for k in keys)
    i=0
    while i+1<len(rows) and ok(rows[i+1]): i+=1
    return i
