"""v4e: sensitivity of the closed chain to the transverse orientation (yaw) of the talocrural axis.
The v1 CT axis is rotated by delta about the tibial mechanical axis (positive delta = toward the knee axis,
i.e. internal rotation of the ankle axis); the axis centre is refitted to the trochlea for each delta
(circle fit), and the trochlear fit rms is reported as a congruence proxy.
For each delta: (a) knee lateral path with the foot held neutral (subtalar = standing value, midtarsal fixed),
(b) the v2 strict closed-chain limit (knee kept in the foot plane), with the required subtalar angle.
Usage: python3 analysis/yaw_sensitivity.py r [deltas...]  (default 0 5 10 15 20 25)"""
import sys,os,json
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import final, stance
from family import circle_centre
from fitaxis import trochlea_points
s=sys.argv[1]; DELTAS=[float(x) for x in sys.argv[2:]] or [0,5,10,15,20,25]
_orig=final.build
KN=json.load(open(os.path.join(final.D,'ct-knee.json')))['sides'][s]; ka=np.array(KN['axis']); ka/=np.linalg.norm(ka)
def rot(axis,deg):
    a=axis/np.linalg.norm(axis); t=np.radians(deg); K=np.array([[0,-a[2],a[1]],[a[2],0,-a[0]],[-a[1],a[0],0]])
    return np.eye(3)+np.sin(t)*K+(1-np.cos(t))*K@K
STATE={}
def build_delta(side):
    J,ax,c,R,rms=_orig(side)
    if side!=s or STATE.get('delta',0)==0: STATE['fit']=(R,rms); return J,ax,c,R,rms
    P,N,up=trochlea_points(side,J.A0)
    tvec=np.array(up) if np.ndim(up)==1 and len(up)==3 else np.array([0,1.0,0])
    tvec=tvec/np.linalg.norm(tvec)
    def proj_angle(a):
        p=lambda v:(v-(v@tvec)*tvec)/np.linalg.norm(v-(v@tvec)*tvec)
        return np.degrees(np.arccos(abs(p(a)@p(ka))))
    best=None
    for sg in (1,-1):
        a2=rot(tvec,sg*STATE['delta'])@ax
        if best is None or proj_angle(a2)<best[1]: best=(a2,proj_angle(a2))
    a2=best[0]; c2,R2,rms2=circle_centre(P,a2); STATE['fit']=(R2,rms2)
    return J,a2,c2,R2,rms2
final.build=build_delta; stance.build=build_delta
import chain3
from chain4 import *
from stance import Leg
MORT=float(os.environ.get('MORTISE_MM','0'))
out=dict(side=s,mortise_mm=MORT,rows=[])
for d in DELTAS:
    STATE['delta']=d
    L=Leg(s); C0=chain3.Chain3(s); chain3.CJ_CHOICE[s]=unit(C0.sc-tf(C0.A0[3],L.lm['heel'])).tolist(); C=chain3.Chain3(s)
    C.mortise_mm=0.0; rot0,psi0=standing_with(C,6.0); Tt0,_,Tc0,W=C.world3(rot0,6.0,psi0); C.mortise_mm=MORT; C.rot_standing=rot0
    ax_w=W[:3,:3]@C.L.ax; kw=W[:3,:3]@ka
    def yaw(v): v=np.array(v,float); v[1]=0; v=v*np.sign(v[2]); return float(np.degrees(np.arctan2(v[0],v[2])))
    k0=tf(Tt0,C.prox)
    neutral=[]
    for k in range(0,31,2):
        Tt=C.world3(rot0+k,6.0,psi0)[0]; g=C.gaps3(rot0+k,6.0,psi0)
        neutral.append(dict(k=k,shank=shank(C,Tt)[0],knee_lat_mm=float((tf(Tt,C.prox)-k0)@C.lat*1000),min_gap=float(min(g[x] for x in KEYS))))
    rows=sweep4(C,rot0,6.0,psi0,kmax=40); i=limit(rows,0,KEYS); r=rows[i]
    rec=dict(delta=d,talocrural_yaw=yaw(ax_w),knee_yaw=yaw(kw),talocrural_minus_knee=yaw(ax_w)-yaw(kw),trochlea_radius_mm=STATE['fit'][0]*1000,trochlea_rms_mm=STATE['fit'][1]*1000,
             standing=dict(rot=float(rot0),psi=float(psi0),gaps={a:float(b) for a,b in C.gaps3(rot0,6.0,psi0).items()}),
             neutral_foot=neutral,strict=dict(limit_k=r['k'],shank=r['shank_fwd'],stj=r['phi'],cj=r['psi'],limiter=min(KEYS,key=lambda x:rows[min(i+1,len(rows)-1)][x])))
    out['rows'].append(rec)
    nk=[n for n in neutral if n['k']==20]
    print('delta %4.1f | ankle-knee %.1f deg | trochlea rms %.2f mm | neutral foot @+20: shank %.1f knee lat %.0f mm | strict limit +%d shank %.1f STJ %.1f limiter %s'%(
        d,rec['talocrural_minus_knee'],rec['trochlea_rms_mm'],nk[0]['shank'],nk[0]['knee_lat_mm'],r['k'],r['shank_fwd'],r['phi'],rec['strict']['limiter']),flush=True)
tag=os.environ.get('TAG','')
json.dump(out,open(f'results/yaw_sensitivity_{s}{tag}.json','w'),indent=1)
