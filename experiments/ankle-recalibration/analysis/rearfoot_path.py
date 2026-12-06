"""v4i: decompose the strict closed-chain path into clinically readable rearfoot motion.
For a given subtalar axis and neutral standing (results/neutral_foot_r{TAG}.json, A target), re-runs the strict
knee-over-foot sweep and reports the calcaneus rotation relative to the tibia since standing, about the standing
foot axes (fwd = eversion(+)/inversion, vertical = abduction/adduction, lateral = DF/PF), together with
subtalar (talus-calcaneus) and heel-roll parameters. Usage: TAG=_stjB STJ_AXIS='[...]' python3 analysis/rearfoot_path.py r -22"""
import sys,os,json; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import chain as _c
if os.environ.get('STJ_AXIS'): _c.STJ_CHOICE[sys.argv[1]]=json.loads(os.environ['STJ_AXIS'])
import numpy as np, chain3
from chain4 import *
from stance import Leg
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation as Rot
s=sys.argv[1]; A=float(sys.argv[2]); TAG=os.environ.get('TAG','')
# sharing rule: minimise normalised excursions (Delta/ROM)^2 of subtalar and midtarsal(heel roll) beside the knee condition
ROM_S=float(os.environ.get('ROM_S','30')); ROM_M=float(os.environ.get('ROM_M','15')); WREG=float(os.environ.get('WREG','0.5'))
OUT=os.environ.get('OUT','')
# optional clinical coupling rule: tibial internal rotation vs calcaneus = COUPLE_C * calcaneal eversion vs tibia (both since standing)
COUPLE=os.environ.get('COUPLE_C')
# optional knees-out tolerance: knee may drift laterally from its standing offset by up to DRIFT mm (medial drift limited to 5 mm)
DRIFT=os.environ.get('KNEE_DRIFT_MM')
L=Leg(s); C0=chain3.Chain3(s); chain3.CJ_CHOICE[s]=unit(C0.sc-tf(C0.A0[3],L.lm['heel'])).tolist(); C=chain3.Chain3(s)
st=[r for r in json.load(open(f'results/neutral_foot_{s}{TAG}.json'))['rows'] if r['A_target']==A][0]['standing']
rot0,phi0,psi0=st['rot'],st['phi'],st['psi']
Tt0,Ta0,Tc0,_=C.world3(rot0,phi0,psi0); k0=tf(Tt0,C.prox)
R0=np.linalg.inv(Tt0[:3,:3])@Tc0[:3,:3]; ev_sign=1.0 if s=='r' else -1.0
def rear(rot,phi,psi):
    Tt,Ta,Tc,_=C.world3(rot,phi,psi); D=(np.linalg.inv(Tt[:3,:3])@Tc[:3,:3])@R0.T
    rw=Tt0[:3,:3]@(Rot.from_matrix(D).as_rotvec()*180/np.pi)
    return float(rw@C.fwd*ev_sign), float(rw@np.array([0,1.0,0])), float(rw@C.lat)
rows=[]; x=np.array([phi0,psi0])
for k in range(0,41):
    rot=rot0+k
    if COUPLE is None:
        res=lambda v:[(tf(C.world3(rot,v[0],v[1])[0],C.prox)-k0)@C.lat*1000/10,WREG*(v[0]-phi0)/ROM_S,WREG*(v[1]-psi0)/ROM_M]
    else:
        def res(v):
            fw,vt,_=rear(rot,v[0],v[1]); lat=(tf(C.world3(rot,v[0],v[1])[0],C.prox)-k0)@C.lat*1000
            if DRIFT is None: kr=lat/10
            else: kr=(lat-np.clip(lat,-5.0,float(DRIFT)))/10
            out=[kr,(-vt)-float(COUPLE)*(-fw)]
            if DRIFT is not None: out.append(WREG*(v[1]-psi0)/ROM_M)   # inside the tolerance prefer less heel roll
            return out
    if k>0: x=least_squares(res,x,bounds=([-10,-40],[40,40])).x
    g=C.gaps3(rot,*x); ev,ab,df=rear(rot,*x); Tt=C.world3(rot,*x)[0]
    rows.append(dict(knee_res_mm=float(res(x)[0]*10),knee_lat_mm=float((tf(C.world3(rot,*x)[0],C.prox)-k0)@C.lat*1000),k=k,phi=float(x[0]),psi=float(x[1]),shank=shank(C,Tt)[0],calc_vs_tibia=dict(about_fwd=ev,about_vertical=ab,about_lateral=df),min_gap=float(min(g[q] for q in KEYS)),limiter=min(KEYS,key=lambda q:g[q])))
    if rows[-1]['min_gap']<0 and k>0: break
for r in rows[::4]+[rows[-1]]:
    c=r['calc_vs_tibia']; print('knee res %4.1f lat %5.1f mm | '%(r['knee_res_mm'],r['knee_lat_mm']),end=''); print('k %2d shank %5.1f | subtalar %5.1f heel roll %5.1f | calcaneus vs tibia since standing: fwd %5.1f vert %5.1f lat %5.1f | min gap %.2f %s'%(r['k'],r['shank'],r['phi'],r['psi'],c['about_fwd'],c['about_vertical'],c['about_lateral'],r['min_gap'],r['limiter']))
json.dump(dict(side=s,A=A,tag=TAG,rom_subtalar=ROM_S,rom_midtarsal=ROM_M,wreg=WREG,couple=COUPLE,knee_drift_mm=DRIFT,standing=st,rows=rows),open(f'results/rearfoot_path_{s}{TAG}{OUT}.json','w'),indent=1)
