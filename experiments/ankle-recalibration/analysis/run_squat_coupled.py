"""v4d: knee flexion -> tibial internal rotation coupling.
In v4 the free tibial axial rotation u converged to +10..+14 deg, i.e. tibial EXTERNAL rotation relative to the femur
with flexion, opposite to in-vivo weight-bearing kinematics (tibia rotates internally with flexion). Here u is tied to
flexion: u = -c*(flex - flex_standing), c in COUPLINGS (deg/deg), and the two v4 variants are re-solved."""
import sys,os;sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault('ANKLE_DATA',os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','data_sym'))
import squat_sym as Q
from squat_sym import *
COUPLINGS=[0.0,0.10,0.15,0.20]
R=json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','results','squat_sym.json')))
C,rot0,psi0=setup()
heel0=tf(C.L.Tcal,C.heel_local)[1]; x0=[5.99,9.38,-0.95,0]
s0=state2(C,21.30,*x0); lat0=(s0['K']-tf(s0['Tc'],C.heel_local))@C.lat
Q.SH0=shank(C,s0['Tt'])[0]; cx0=com_x(C,s0,21.30,5.99,9.38,0.0)
out={}
for c in COUPLINGS:
  for name,kw in [('foot_neutral',dict(wlat=0.05,wphi=1.0)),('knee_tracking',dict(wlat=0.2,wphi=0.3)),('knee_strict',dict(wlat=1.0,wphi=0.05))]:
    rows=Q.sweep_squat3(C,np.arange(21.3,56,1.0),heel0,lat0,H0[2],x0,cx0,couple=c,**kw)
    lim=limit([r['gaps'] for r in rows]); r=rows[lim]
    out[f'{name}@{c}']=dict(coupling=c,weights=kw,rows=rows,limit_index=lim)
    print('c=%.2f %-13s LIMIT shank %.1f (from standing %.1f) knee %.0f tibIR %.1f stj %.1f cj %.1f kneelat %.1f mm res %.2f | stj@mid %.1f'%(c,name,r['shank'][0],r['shank'][0]-Q.SH0,-r['knee'],-r['tibrot'],r['stj'],r['cj'],r['kneelat'],r['res'],rows[lim//2]['stj']),flush=True)
json.dump(dict(SH0=Q.SH0,couplings=COUPLINGS,runs=out),open('results/squat_coupled.json','w'),indent=1)
