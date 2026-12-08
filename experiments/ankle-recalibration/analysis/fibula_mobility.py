"""v4f: fibular (syndesmotic) mobility coupled to talocrural rotation, combined with the talocrural yaw change.
The fibula moves rigidly relative to the tibia in proportion to talocrural rotation from donor zero
(s = rot/50 deg, clamped to [0, 1.2]): external rotation ER (deg at s=1) about an axis parallel to the tibial
long axis through the lateral malleolus centre, lateral translation LAT (mm) and posterior translation POST (mm).
Literature envelope (in vivo, weight-bearing/dynamic): total fibular IR/ER range about 9 deg, AP about 3 mm,
lateral widening about 2 mm; dorsiflexion moves the distal fibula externally, laterally and posteriorly.
Usage: python3 analysis/fibula_mobility.py r DELTA   -> results/fibula_mobility_r_d{DELTA}.json"""
import sys,os,json
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import final, stance
from family import circle_centre
from fitaxis import trochlea_points
s=sys.argv[1]; DELTA=float(sys.argv[2])
CONFIGS={'static':(0,0,0),'mid':(4.0,1.0,1.5),'high':(7.0,1.7,3.0)}
_orig=final.build
KN=json.load(open(os.path.join(final.D,'ct-knee.json')))['sides'][s]; ka=np.array(KN['axis']); ka/=np.linalg.norm(ka)
def rotm(axis,deg):
    a=axis/np.linalg.norm(axis); t=np.radians(deg); K=np.array([[0,-a[2],a[1]],[a[2],0,-a[0]],[-a[1],a[0],0]])
    return np.eye(3)+np.sin(t)*K+(1-np.cos(t))*K@K
FIT={}
def build_delta(side):
    J,ax,c,R,rms=_orig(side)
    P,N,up=trochlea_points(side,J.A0); FIT['up']=up
    if side!=s or DELTA==0: FIT['fit']=(R,rms); return J,ax,c,R,rms
    p=lambda v:(v-(v@up)*up)/np.linalg.norm(v-(v@up)*up)
    cands=[rotm(up,sg*DELTA)@ax for sg in (1,-1)]
    a2=min(cands,key=lambda a:np.arccos(abs(p(a)@p(ka)))); c2,R2,rms2=circle_centre(P,a2); FIT['fit']=(R2,rms2)
    return J,a2,c2,R2,rms2
final.build=build_delta; stance.build=build_delta
import chain3
from chain4 import *
from stance import Leg
class ChainF(chain3.Chain3):
    fibcfg=(0,0,0)
    def fib_motion(s_,rot):
        er,lat,post=s_.fibcfg
        if not (er or lat or post): return np.eye(4)
        k=min(1.2,max(0.0,rot/50.0)); up=FIT['up']
        latdir=np.array([0,0,1.0 if s_.s=='r' else -1.0]); postdir=np.array([-1.0,0,0])
        # external rotation: anterior end of the malleolus turns laterally
        R=None
        for sg in (1,-1):
            Rc=rotm(up,sg*er*k)
            if (Rc@np.array([1.0,0,0]))@latdir>0 or er==0: R=Rc; break
        M=np.eye(4); M[:3,:3]=R; M[:3,3]=s_.mal-R@s_.mal+(latdir*lat+postdir*post)*k/1000
        return M
    def fib_ref(s_,rot): return s_.fib_motion(rot)@s_.shift(rot)@s_.A0[1]
    def gaps3(s_,rot,phi,psi):
        if s_.fibcfg==(0,0,0): return super().gaps3(rot,phi,psi)
        tal,cal,fore=s_.rel3(rot,phi,psi); Mf=s_.fib_ref(rot)
        g1,g2,g3,g4,_=s_.J.gaps_detail(tal); gt=min(g1.min(),g2.min())*1e3
        fib=surf('fibula',s_.s); talm=surf('talus',s_.s)
        a,_,_=signed_gap(talm,tal,fib,Mf,maskB=s_.J.mf); b,_,_=signed_gap(fib,Mf,talm,tal,maskA=s_.J.mf); gf=min(a.min(),b.min())*1e3
        return dict(tibia=gt,fibula=gf,talus_calc=s_.tc.gap(tal,cal),talus_nav=s_.tn.gap(tal,fore),
                    calc_cuboid=s_.cc.gap(cal,fore),calc_nav=s_.cn.gap(cal,fore),calc_fibula=s_.cfib.gap(cal,Mf))
L=Leg(s); C0=chain3.Chain3(s); chain3.CJ_CHOICE[s]=unit(C0.sc-tf(C0.A0[3],L.lm['heel'])).tolist()
out=dict(side=s,delta=DELTA,configs={},trochlea_rms_mm=None)
for name,cfg in CONFIGS.items():
    C=ChainF(s); fibw=tf(C.A0[1],surf('fibula',s)[0]); low=fibw[fibw[:,1]<fibw[:,1].min()+0.04]; C.mal=low.mean(0)
    C.fibcfg=cfg; rot0,psi0=standing_with(C,6.0); Tt0=C.world3(rot0,6.0,psi0)[0]; k0=tf(Tt0,C.prox)
    g0=C.gaps3(rot0,6.0,psi0)
    neutral=[]
    for k in range(0,31,2):
        Tt=C.world3(rot0+k,6.0,psi0)[0]; g=C.gaps3(rot0+k,6.0,psi0)
        neutral.append(dict(k=k,shank=shank(C,Tt)[0],knee_lat_mm=float((tf(Tt,C.prox)-k0)@C.lat*1000),min_gap=float(min(g[x] for x in KEYS)),fibula=float(g['fibula'])))
    rows=sweep4(C,rot0,6.0,psi0,kmax=40); i=limit(rows,0,KEYS); r=rows[i]; nxt=rows[min(i+1,len(rows)-1)]
    rec=dict(er_deg=cfg[0],lat_mm=cfg[1],post_mm=cfg[2],standing_rot=float(rot0),standing_gaps={a:float(b) for a,b in g0.items()},
             neutral_foot=neutral,strict=dict(limit_k=r['k'],shank=r['shank_fwd'],stj=r['phi'],cj=r['psi'],knee_lat_mm=r['knee_lat_mm'],limiter=min(KEYS,key=lambda x:nxt[x])))
    out['configs'][name]=rec
    n20=[n for n in neutral if n['k']==20][0]
    print('delta %4.1f %-6s | standing fibula gap %.2f | neutral @+20 knee lat %.0f mm min gap %.2f | strict +%d shank %.1f STJ %.1f limiter %s'%(DELTA,name,g0['fibula'],n20['knee_lat_mm'],n20['min_gap'],r['k'],r['shank_fwd'],r['phi'],rec['strict']['limiter']),flush=True)
out['trochlea_rms_mm']=FIT['fit'][1]*1000
json.dump(out,open(f'results/fibula_mobility_{s}_d{int(DELTA)}.json','w'),indent=1)
