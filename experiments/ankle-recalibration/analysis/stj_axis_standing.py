"""v4g: subtalar and midtarsal axis orientation in the v2 standing pose (world frame, floor horizontal). Writes results/stj_axis_standing.json."""
import sys,os,json; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import numpy as np, chain3
from chain4 import *
from stance import Leg
out={}
for s in 'rl':
    L=Leg(s); C0=chain3.Chain3(s); chain3.CJ_CHOICE[s]=unit(C0.sc-tf(C0.A0[3],L.lm['heel'])).tolist(); C=chain3.Chain3(s)
    rot0,psi0=standing_with(C,6.0); Tt,Ta,Tc,W=C.world3(rot0,6.0,psi0)
    a=W[:3,:3]@C.sax; a=a if a[1]>0 else -a; h=np.array([a[0],0,a[2]]); h/=np.linalg.norm(h)
    ca=W[:3,:3]@C.cax; ca=ca if ca[1]>0 else -ca
    V=tf(Tc,mesh('calcaneus',s).reshape(-1,3)); f=(V-V.mean(0))@C.fwd
    ant=V[f>np.percentile(f,85)]; p=ant[np.argmin(ant[:,1])]; post=V[f<np.percentile(f,10)]; q=post[np.argmin(post[:,1])]; d=p-q
    out[s]=dict(stj_inclination_deg=float(np.degrees(np.arcsin(a[1]))),stj_deviation_from_foot_line_deg=float(np.degrees(np.arccos(np.clip(h@C.fwd,-1,1)))),
                midtarsal_inclination_deg=float(np.degrees(np.arcsin(ca[1]))),calcaneal_pitch_deg=float(np.degrees(np.arctan2(d[1],d@C.fwd))))
    print(s,out[s])
json.dump(out,open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','results','stj_axis_standing.json'),'w'),indent=1)
