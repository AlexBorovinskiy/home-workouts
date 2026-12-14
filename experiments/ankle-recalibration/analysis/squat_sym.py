"""couple=c imposes tibial internal rotation of c deg per deg of knee flexion (u = -c*(flex-flex0); u>0 is tibial EXTERNAL rotation relative to the femur).
Bilateral heels-down squat on the symmetric model (v4, experimental).
Right leg solved; the left leg is its exact mirror (data_sym), so one solve gives both sides.
Joints: hip = ball at the rig hip centre; knee = rig ct-knee hinge plus a bounded tibial axial
rotation u (|u|<=20 deg, weakly regularised); ankle-foot = claude v2 chain (talocrural, subtalar,
midtarsal; forefoot planted, heel height fixed). Pelvis rigid and symmetric: hip lateral position fixed.
Sagittal balance: whole-body COM x (Winter-type HAT/thigh/shank masses) kept at its standing value,
trunk pitched parallel to the shank change (coaching cue). Knee-over-foot and neutral subtalar are
soft targets whose weights define the three reported variants."""
import os,sys,json
HERE=os.path.dirname(os.path.abspath(__file__))
os.environ.setdefault('ANKLE_DATA',os.path.join(HERE,'..','data_sym'))
sys.path.insert(0,HERE)
import numpy as np
import chain3
from chain4 import *
from stance import Leg
from scipy.optimize import least_squares
KN=json.load(open(D+'ct-knee.json')); HP=json.load(open(D+'ct-hip.json'))
def setup():
    L=Leg('r'); C0=chain3.Chain3('r'); heel=tf(C0.A0[3],L.lm['heel']); chain3.CJ_CHOICE['r']=unit(C0.sc-heel).tolist()
    C=chain3.Chain3('r'); rot0,psi0=standing_with(C,6.0); return C,rot0,psi0
kc=np.array(KN['sides']['r']['centerM']); ka=unit(np.array(KN['sides']['r']['axis'])); hc=np.array(HP['sides']['r']['centerM'])
TRK=json.load(open(D+'axial-track.json')); GS=M(TRK['symmetricFrame']['transform'])
H0=tf(GS,hc)
def hip(C,x):
    rot,phi,psi,f=x; Tt,Ta,Tc,W=C.world3(rot,phi,psi); return tf(W@rot_about(ka,kc,f),hc),W,Tc
def solve_leg(C,Htarget,x0,h0):
    def res(x):
        H,W,Tc=hip(C,x); return np.r_[(H-Htarget)*1000,(tf(Tc,C.heel_local)[1]-h0)*1000]
    r=least_squares(res,x0,bounds=([-10,-6,-25,-40],[80,40,25,140]))
    return r.x,np.abs(r.fun).max()

MASS=dict(hat=0.678,thigh=0.100,shank=0.0465)
if os.environ.get('SQ_BILATERAL'):   # PHYSICS-05: both thighs/shanks move with the HAT (feet static, excluded)
    MASS=dict(hat=0.678,thigh=0.200,shank=0.093)
HAT_COM=0.34   # m above hip along trunk (Winter-type HAT incl. head/arms)

TAX=None
def state2(C,rot,phi,psi,f,u):
    global TAX
    if TAX is None: TAX=unit(tib_dir(C.s,np.eye(4)))
    Tt,Ta,Tc,W=C.world3(rot,phi,psi)
    K=tf(W,kc); Rf=rot_about(TAX,kc,u)@rot_about(ka,kc,f); H=tf(W@Rf,hc)
    return dict(Tt=Tt,Tc=Tc,W=W,K=K,H=H,Rf=Rf)
TAL_REF=None
def com_x(C,s,rot,phi,psi,theta_deg):
    global TAL_REF
    if TAL_REF is None: TAL_REF=mesh('talus','r').reshape(-1,3).mean(0)
    Ta=C.world3(rot,phi,psi)[1]; A=tf(Ta,TAL_REF)
    th=np.radians(theta_deg); hat=s['H']+HAT_COM*np.array([np.sin(th),np.cos(th),0])
    th_c=s['H']+0.433*(s['K']-s['H']); sh_c=s['K']+0.433*(A-s['K'])
    m=MASS; return (m['hat']*hat[0]+m['thigh']*th_c[0]+m['shank']*sh_c[0])/(m['hat']+m['thigh']+m['shank'])
def sweep_squat3(C,k_list,heel0,lat0,Hz,x0,comx0,trunk=lambda sh:sh,wu=0.02,wlat=1.0,wphi=0.0,phi0=6.0,couple=None,flex0=0.95):
    rows=[];x=np.array(x0,float)
    for k in k_list:
        def res(v):
            s=state2(C,k,*v); hl=tf(s['Tc'],C.heel_local); sh=shank(C,s['Tt'])[0]-SH0
            return np.r_[(hl[1]-heel0)*1000,(s['H'][2]-Hz)*1000,wlat*((s['K']-hl)@C.lat-lat0)*1000,(com_x(C,s,k,v[0],v[1],trunk(sh))-comx0)*1000,(wu*v[3] if couple is None else 10.0*(v[3]+couple*(-v[2]-flex0))),wphi*(v[0]-phi0)]
        r=least_squares(res,x,bounds=([-6,-25,-150,-20],[40,25,10,20])); x=r.x
        s=state2(C,k,*x); g=C.gaps3(k,x[0],x[1]); sh=shank(C,s['Tt'])
        rows.append(dict(rot=float(k),clin=float(C.J.clinical(C.rel3(k,x[0],x[1])[0])),stj=x[0],cj=x[1],knee=x[2],tibrot=x[3],res=float(np.abs(r.fun[[0,1,3]]).max()),kneelat=float(((s['K']-tf(s['Tc'],C.heel_local))@C.lat-lat0)*1000),
            shank=sh,trunk=trunk(sh[0]-SH0),hip=s['H'].tolist(),knee_c=s['K'].tolist(),gaps={a:float(b) for a,b in g.items()}))
    return rows
