"""v4g: explicit neutral standing foot.
Standing is re-solved with three unknowns (talocrural rot, subtalar phi, midtarsal/heel-roll psi) and three
conditions: sagittal shank inclination = rig standing value, knee centre over the foot line (lateral offset KLAT_MM, default 0; the rig standing knee is 52 mm medial, the v2 standing knee +1.7 mm),
and a prescribed transverse angle A between the foot transverse axis and the talocrural axis
(A = -27 deg is the current standing; physiological alignment needs |A| smaller).
For each A: standing gaps (congruence), then the knee path with the foot held at that standing and the v2 strict limit.
Usage: python3 analysis/neutral_foot.py r [A ...]"""
import sys,os,json; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import numpy as np, chain3
from chain4 import *
from stance import Leg
from scipy.optimize import least_squares
def sweep_wide(C,rot0,phi0,psi0,kmax=40):
    Tt0,_,_,_=C.world3(rot0,phi0,psi0); k0=tf(Tt0,C.prox); rows=[]; x=np.array([phi0,psi0])
    for k in np.arange(0,kmax+0.01,1.0):
        rot=rot0+k
        res=lambda v:[(tf(C.world3(rot,v[0],v[1])[0],C.prox)-k0)@C.lat*1000/10, 0.02*(v[0]-phi0)]
        if k>0: x=least_squares(res,x,bounds=([-10,-30],[40,30])).x
        Tt=C.world3(rot,*x)[0]; g=C.gaps3(rot,*x)
        rows.append(dict(k=float(k),phi=float(x[0]),psi=float(x[1]),shank_fwd=shank(C,Tt)[0],knee_res_mm=float(res(x)[0]*10),**{a:float(b) for a,b in g.items()}))
    return rows
import chain as _chain
if os.environ.get('STJ_AXIS'): _chain.STJ_CHOICE[sys.argv[1]]=json.loads(os.environ['STJ_AXIS'])
s=sys.argv[1]; TARGETS=[float(a) for a in sys.argv[2:]] or [-27,-22,-17,-12,-7]
L=Leg(s); C0=chain3.Chain3(s); chain3.CJ_CHOICE[s]=unit(C0.sc-tf(C0.A0[3],L.lm['heel'])).tolist(); C=chain3.Chain3(s)
UP=np.array([0,1.0,0])
def ang_tr(a,b):
    p=lambda v:(v-(v@UP)*UP)/np.linalg.norm(v-(v@UP)*UP); a,b=p(a),p(b)
    d=float(np.degrees(np.arctan2(np.cross(a,b)@UP,a@b))); return d-180 if d>90 else d+180 if d<-90 else d
sh_t=shank(C,C.L.Ttib)[0]; HEEL=tf(C.L.Tcal,C.heel_local); KLAT=float(os.environ.get('KLAT_MM','0'))/1000
def align(rot,phi,psi): W=C.world3(rot,phi,psi)[3]; return ang_tr(C.lat,W[:3,:3]@C.L.ax)
rot6,psi6=standing_with(C,6.0)
out=dict(side=s,current=dict(rot=float(rot6),phi=6.0,psi=float(psi6),A=align(rot6,6.0,psi6)),rows=[])
print('current standing A = %.1f'%out['current']['A'])
x=np.array([rot6,6.0,psi6])
for A in TARGETS:
    def res(v):
        Tt=C.world3(*v)[0]
        return [shank(C,Tt)[0]-sh_t,((tf(Tt,C.prox)-HEEL)@C.lat-KLAT)*1000/10,(align(*v)-A)]
    r=least_squares(res,x,bounds=([0,-10,-30],[45,40,30])); x=r.x; rot0,phi0,psi0=x
    g=C.gaps3(*x); Tt0=C.world3(*x)[0]; k0=tf(Tt0,C.prox)
    neutral=[]
    for k in range(0,31,2):
        Tt=C.world3(rot0+k,phi0,psi0)[0]; gg=C.gaps3(rot0+k,phi0,psi0)
        neutral.append(dict(k=k,shank=shank(C,Tt)[0],knee_lat_mm=float((tf(Tt,C.prox)-k0)@C.lat*1000),min_gap=float(min(gg[q] for q in KEYS))))
    rows=sweep_wide(C,rot0,phi0,psi0); i=limit(rows,0,KEYS); lr=rows[i]; nxt=rows[min(i+1,len(rows)-1)]
    rec=dict(A_target=A,residual=[float(q) for q in r.fun],standing=dict(rot=float(rot0),phi=float(phi0),psi=float(psi0),gaps={q:float(v) for q,v in g.items()}),
             neutral_foot=neutral,strict=dict(limit_k=lr['k'],shank=lr['shank_fwd'],stj=lr['phi'],cj=lr['psi'],limiter=min(KEYS,key=lambda q:nxt[q])))
    out['rows'].append(rec); n20=[n for n in neutral if n['k']==20][0]
    print('A %5.1f | res %s | standing rot %.1f STJ %.1f heel-roll %.1f min gap %.2f | neutral @+20 knee lat %.0f mm | strict +%d shank %.1f (from standing %.1f) STJ %.1f limiter %s'%(
        A,np.round(r.fun,3),rot0,phi0,psi0,min(g[q] for q in KEYS),n20['knee_lat_mm'],lr['k'],lr['shank_fwd'],lr['shank_fwd']-sh_t,lr['phi'],rec['strict']['limiter']),flush=True)
out['stj_axis']=list(map(float,C.sax)); json.dump(out,open(f'results/neutral_foot_{s}{os.environ.get("TAG","")}.json','w'),indent=1)
