"""v6 (time-boxed heel-roll iteration): v5 + a tarsometatarsal twist tau of the midfoot relative to the planted metatarsals
(analysis/chain_tmt.py). Heel height becomes a real condition; heel roll and tau share the foot twist by minimising
(d psi/ROM_M)^2 + (tau/ROM_T)^2. TMT contact limit is relative to the CT-pose baseline (-0.5 mm allowance).
Original v5 description:
v5: bilateral heels-down squat on the symmetric model with the new foot mechanism and a hip-width stance.
Standing: results/standing_v5c.json (A = A_STAND, stance shift dz and toe-out t solved there; pure hinge knee).
Per talocrural step k (joint solve): subtalar phi, heel roll psi, knee flexion f, tibial rotation u with
  - clinical coupling: tibial IR vs calcaneus = C_COUPLE x calcaneal eversion (since standing),
  - knees-out tolerance: knee lateral drift from standing in [-5, D] mm (soft), heel roll weakly preferred small,
  - hip lateral position fixed (pelvis width), COM over the same support point as standing,
  - trunk pitch = shank change (stage 1); u weakly regularised.
Stage 2: free trunk at the last contact-free step until hip flexion 120 deg / trunk 60 deg. Stage 3: femur contacts.
Env: A_STAND (default -24), C_COUPLE (0.5), KNEE_DRIFT_MM (60). Writes results/squat_v5_A{A}.json."""
import os,sys,json
HERE=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,HERE); ROOT=os.path.join(HERE,'..')
os.environ.setdefault('ANKLE_DATA',os.path.join(ROOT,'data_sym'))
import chain as _chain
_chain.STJ_CHOICE['r']=[-0.862,-0.5,0.088]
import squat_sym as Q
from squat_sym import *
import chain_tmt
ROM_M=float(os.environ.get('ROM_M','15')); ROM_T=float(os.environ.get('ROM_T','10'))
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation as Rot
A_ST=float(os.environ.get('A_STAND','-24')); CC=float(os.environ.get('C_COUPLE','0.5')); DR=float(os.environ.get('KNEE_DRIFT_MM','60'))
SFILE=os.environ.get('STANDING_FILE','standing_v5c.json')
SV=[r for r in json.load(open(os.path.join(ROOT,'results',SFILE)))['rows'] if r['A']==A_ST][0]['x']
R4=json.load(open(os.path.join(ROOT,'results','squat_sym.json'))); cx0=R4['reference']['comx0']
C0_,_,_=setup(); C=chain_tmt.ChainT('r'); C.mortise_mm=0.0; UP=np.array([0,1.0,0]); HEEL=tf(C.L.Tcal,C.heel_local); TAL=mesh('talus','r').reshape(-1,3).mean(0)
dz,tt=SV['stance_dz_mm'],SV['extra_toe_out_deg']
def Ry(t): a=np.radians(-t); c,s_=np.cos(a),np.sin(a); return np.array([[c,0,s_],[0,1,0],[-s_,0,c]])
RY=Ry(tt)
def W_(p): return RY@(p-HEEL)+HEEL+np.array([0,0,dz/1000])
SUP=np.array([cx0,HEEL[1],0.0]); SUP[2]=HEEL[2]+(cx0-HEEL[0])*C.fwd[2]/C.fwd[0]; SUPw=W_(SUP)
def com(s,rot,phi,psi,th):
    A=W_(tf(s['Ta'],TAL)); H=W_(s['H']); K=W_(s['K']); t=np.radians(th)
    hat=H+HAT_COM*np.array([np.sin(t),np.cos(t),0]); m=MASS
    return (m['hat']*hat+m['thigh']*(H+0.433*(K-H))+m['shank']*(K+0.433*(A-K)))/(m['hat']+m['thigh']+m['shank'])
rot0,phi0,psi0,f0=SV['rot'],SV['stj'],SV['heel_roll'],SV['knee_f']
TAXr=unit(tib_dir(C.s,np.eye(4)))
def state4(rot,phi,psi,tau,f,u):
    Tt,Ta,Tc,Tm,W=C.world4(rot,phi,psi,tau); K=tf(W,kc); Rf=rot_about(TAXr,kc,u)@rot_about(ka,kc,f)
    return dict(Tt=Tt,Ta=Ta,Tc=Tc,W=W,K=K,H=tf(W@Rf,hc),Rf=Rf)
G0=C.gaps4(rot0,phi0,psi0,0.0); TMT0=G0['tmt']
KEYS4=tuple(KEYS)+('tmt_rel',)
def gaps_rel(rot,phi,psi,tau):
    g=C.gaps4(rot,phi,psi,tau); g['tmt_rel']=g['tmt']-TMT0+0.5; return g
s0=state4(rot0,phi0,psi0,0.0,f0,0.0); HEEL0=tf(s0['Tc'],C.heel_local); SH0=shank(C,s0['Tt'])[0]; K0=s0['K']; Hw0=W_(s0['H'])
R0=np.linalg.inv(s0['Tt'][:3,:3])@s0['Tc'][:3,:3]
def rear(s):  # calcaneus vs tibia since standing, about standing foot axes; returns (eversion+, tibial IR+)
    D=(np.linalg.inv(s['Tt'][:3,:3])@s['Tc'][:3,:3])@R0.T; rw=s0['Tt'][:3,:3]@(Rot.from_matrix(D).as_rotvec()*180/np.pi)
    return -float(rw@C.fwd), -float(rw@UP)
def hipflex(H,K,th):
    t=np.array([np.sin(np.radians(th)),np.cos(np.radians(th)),0]); return float(180-np.degrees(np.arccos(np.clip(unit(K-H)@t,-1,1))))
print('standing: rot %.1f stj %.1f roll %.1f f %.1f | dz %.0f toe-out +%.1f | hip z err %.2f mm'%(rot0,phi0,psi0,f0,dz,tt,(Hw0[2]-H0[2])*1000))
stage1=[]; x=np.array([phi0,psi0,0.0,f0,0.0])
for k in range(0,45):
    rot=rot0+k
    def res(v):
        phi,psi,tau,f,u=v; s=state4(rot,phi,psi,tau,f,u); ev,ir=rear(s); lat=(s['K']-K0)@C.lat*1000
        th=shank(C,s['Tt'])[0]-SH0; cm=com(s,rot,phi,psi,th); Hw=W_(s['H']); hd=(tf(s['Tc'],C.heel_local)-HEEL0)[1]*1000
        return [(lat-np.clip(lat,-5,DR))/10, ir-CC*ev, (Hw[2]-H0[2])*1000/10, (cm[0]-SUPw[0])*1000/10, hd, 0.5*(psi-psi0)/ROM_M, 0.5*tau/ROM_T, 0.05*u]
    if k>0: x=least_squares(res,x,bounds=([-10,-40,-25,-150,-20],[40,40,25,10,20])).x
    s=state4(rot,*x); g=gaps_rel(rot,x[0],x[1],x[2]); ev,ir=rear(s); th=shank(C,s['Tt'])[0]-SH0; Hw=W_(s['H']); Kw=W_(s['K'])
    rr=res(x); rr=rr[:5]
    stage1.append(dict(k=k,tau=float(x[2]),shank=shank(C,s['Tt'])[0],shank_from_standing=th,stj=float(x[0]),heel_roll=float(x[1]),knee_flex=float(-x[3]),tibrot=float(x[4]),
        eversion=ev,tibial_IR=ir,knee_lat_mm=float((s['K']-K0)@C.lat*1000),pelvis_drop_mm=float((Hw0[1]-Hw[1])*1000),trunk=th,hip_flex=hipflex(Hw,Kw,th),
        residual=[float(q) for q in rr],min_gap=float(min(g[q] for q in KEYS4)),limiter=min(KEYS4,key=lambda q:g[q])))
    if stage1[-1]['min_gap']<0 and k>0: break
ok1=[r for r in stage1 if r['min_gap']>=0 and max(map(abs,r['residual']))<0.5]
for r in ok1[::6]+[ok1[-1]]:
    print('k %2d tau %5.1f shank %5.1f (%5.1f) | stj %5.1f roll %5.1f ev %4.1f IR %4.1f lat %4.0f | knee %5.1f u %5.1f drop %4.0f hip %5.1f | gap %.2f %s'%(r['k'],r['tau'],r['shank'],r['shank_from_standing'],r['stj'],r['heel_roll'],r['eversion'],r['tibial_IR'],r['knee_lat_mm'],r['knee_flex'],r['tibrot'],r['pelvis_drop_mm'],r['hip_flex'],r['min_gap'],r['limiter']))
L1=ok1[-1]; rot=rot0+L1['k']; stage2=[]; u=L1['tibrot']; th=L1['trunk']
for fl in np.arange(L1['knee_flex'],150,2.0):
    def res2(v):
        s=state4(rot,L1['stj'],L1['heel_roll'],L1['tau'],-fl,v[0]); cm=com(s,rot,L1['stj'],L1['heel_roll'],v[1]); Hw=W_(s['H'])
        return [(Hw[2]-H0[2])*1000,(cm[0]-SUPw[0])*1000]
    sol=least_squares(res2,[u,th],bounds=([-20,-20],[20,89])); u,th=sol.x
    s=state4(rot,L1['stj'],L1['heel_roll'],L1['tau'],-fl,u); Hw=W_(s['H']); Kw=W_(s['K']); hf=hipflex(Hw,Kw,th)
    stage2.append(dict(knee_flex=float(fl),tibrot=float(u),trunk=float(th),hip_flex=hf,pelvis_drop_mm=float((Hw0[1]-Hw[1])*1000),residual_mm=float(np.abs(sol.fun).max())))
    if th>60 or hf>120: break
ok2=[q for q in stage2 if q['trunk']<=60 and q['hip_flex']<=120 and q['residual_mm']<0.5]
D2=ok2[-1] if ok2 else None
print('stage2 deepest:',{k:round(v,1) for k,v in D2.items()} if D2 else None)
# stage 3 contacts (femur-tibia; femur-pelvis with pelvis following the hip and pitching with the trunk)
from symmetric import unique_surface, sgap
from scipy.spatial import cKDTree
t=json.load(open(os.path.join(ROOT,'data_sym','axial-track.json'))); keys=[json.loads(k) for k in t['meshKeys']]
idx={(k[2],k[4]):i for i,k in enumerate(keys)}; fr0=t['frames'][0]['matrices']
restP=M(HP['sides']['r']['meshes']['pelvis']['restToWorld'])
FR=np.load(os.path.join(ROOT,'data','vhm','femur_right_world.npy')).astype(float)
Wp=M(fr0[idx[('pelvis','HIP_RIGHT.stl')]])@np.linalg.inv(restP); PEL0=tf(Wp,np.load(os.path.join(ROOT,'data','vhm','hip_right_world.npy')).astype(float))
def near(A,B,rr=0.015):
    k=cKDTree(B[0]).query(A[0],distance_upper_bound=rr)[0]<rr; return (A[0][k],A[1][k])
def gap(Ap,Bp):
    A=unique_surface(Ap); B=unique_surface(Bp); a=near(A,B); b=near(B,A)
    if len(a[0])==0 or len(b[0])==0: return None
    return float(sgap(a,b)[0])
contacts=None
if D2:
    s=state4(rot,L1['stj'],L1['heel_roll'],L1['tau'],-D2['knee_flex'],D2['tibrot']); femw=np.array([W_(p) for p in tf(s['W']@s['Rf'],FR)]) if False else (tf(s['W']@s['Rf'],FR)-HEEL)@RY.T+HEEL+np.array([0,0,dz/1000])
    tibw=(tf(s['Tt'],mesh('tibia','r'))-HEEL)@RY.T+HEEL+np.array([0,0,dz/1000]); Hw=W_(s['H'])
    def Rz(a): c,s_=np.cos(a),np.sin(a); T=np.eye(4); T[:2,:2]=[[c,-s_],[s_,c]]; return T
    def pel(share):
        T=np.eye(4); T[:3,3]=-H0; B=np.eye(4); B[:3,3]=Hw; return tf(B@Rz(-np.radians(D2['trunk']*share))@T,PEL0)
    contacts=dict(femur_tibia=gap(femw,tibw),femur_pelvis_share1=gap(femw,pel(1.0)),femur_pelvis_share05=gap(femw,pel(0.5)),pelvis_hip_offset_mm=float(np.linalg.norm(Hw0-H0)*1000))
    print('stage3 contacts mm',contacts)
json.dump(dict(rom_midtarsal=ROM_M,rom_tmt=ROM_T,tmt_baseline_mm=float(TMT0),standing_file=SFILE,A_stand=A_ST,coupling=CC,knee_drift_mm=DR,standing=SV,stage1=stage1,stage2=stage2,deepest=D2,contacts=contacts),open(os.path.join(ROOT,'results',f'squat_v6_A{int(A_ST)}'+os.environ.get('TAG','')+'.json'),'w'),indent=1)
