"""v4b: how deep can the symmetric model squat at its ankle limit if the trunk is free?
v4 prescribed trunk pitch = shank change (coaching cue), which ties depth to ankle dorsiflexion.
Here the foot/shank configuration of each v4 variant is frozen at its last contact-free row, knee
flexion is increased, the pelvis (hip centre) follows the knee hinge (+ the row's tibial rotation),
and the trunk pitch theta is solved so that the whole-body COM stays over the standing point.
Stops when theta exceeds THETA_MAX or hip flexion (thigh vs trunk) exceeds HIP_MAX."""
import os,sys,json
HERE=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,HERE)
os.environ.setdefault('ANKLE_DATA',os.path.join(HERE,'..','data_sym'))
import squat_sym as Q
from squat_sym import *
from scipy.optimize import brentq
THETA_MAX=60.0; HIP_MAX=120.0
R=json.load(open(os.path.join(HERE,'..','results','squat_sym.json')))
C,rot0,psi0=setup(); Q.SH0=R['reference']['SH0']; cx0=R['reference']['comx0']; H0v=np.array(R['reference']['H0'])
def hip_flex(H,K,th):
    t=np.array([np.sin(np.radians(th)),np.cos(np.radians(th)),0]); d=unit(K-H)
    return 180-np.degrees(np.arccos(np.clip(d@t,-1,1)))
out={}
for name,v in R['variants'].items():
    row=v['rows'][v['limit_index']]; k,phi,psi,u=row['rot'],row['stj'],row['cj'],row['tibrot']
    res=[]
    for f in np.arange(row['knee'],-150,-2.0):
        s=state2(C,k,phi,psi,f,u)
        g=lambda th: com_x(C,s,k,phi,psi,th)-cx0
        try: th=brentq(g,-20,89)
        except ValueError: break
        hf=hip_flex(s['H'],s['K'],th)
        res.append(dict(knee_flex=float(-f),theta=float(th),hip_flex=float(hf),pelvis_drop_mm=float((H0v[1]-s['H'][1])*1000),hip_back_mm=float((H0v[0]-s['H'][0])*1000)))
        if th>THETA_MAX or hf>HIP_MAX: break
    ok=[r for r in res if r['theta']<=THETA_MAX and r['hip_flex']<=HIP_MAX]
    out[name]=dict(frozen_row=dict(rot=k,stj=phi,cj=psi,tibrot=u,shank=row['shank'][0],shank_from_standing=row['shank'][0]-Q.SH0),rows=res,last=ok[-1] if ok else None,
                   stop='trunk' if res and res[-1]['theta']>THETA_MAX else 'hip flexion')
    L=ok[-1]; print(name,'shank from standing %.1f | v4 drop %.0f mm -> free trunk: knee %.0f hip %.0f trunk %.0f drop %.0f mm (stop: %s)'%(row['shank'][0]-Q.SH0,(H0v[1]-row['hip'][1])*1000,L['knee_flex'],L['hip_flex'],L['theta'],L['pelvis_drop_mm'],out[name]['stop']))
json.dump(dict(theta_max=THETA_MAX,hip_max=HIP_MAX,variants=out),open(os.path.join(HERE,'..','results','squat_depth.json'),'w'),indent=1)
