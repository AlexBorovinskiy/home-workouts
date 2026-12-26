"""v5: bilateral heels-down squat on the symmetric model with the new foot mechanism and a hip-width stance.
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
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation as Rot
def latres(lat):   # knee lateral drift bound [-5, DR] mm; PHYSICS-10: SQ_SOFT_LAT=w (mm) -> smooth one-sided softplus barrier instead of clip (C1 activation)
    w=float(os.environ.get('SQ_SOFT_LAT','0'))
    if w<=0: return lat-np.clip(lat,-5,DR)
    sp=lambda x: np.logaddexp(0.0,x)
    return -w*sp((-5-lat)/w)+w*sp((lat-DR)/w)
LAT_W=float(os.environ.get('SQ_LAT_W','1'))   # knee-drift band weight; default 1 keeps B exactly (x*1.0 == x)
A_ST=float(os.environ.get('A_STAND','-24')); CC=float(os.environ.get('C_COUPLE','0.5')); DR=float(os.environ.get('KNEE_DRIFT_MM','60'))
SFILE=os.environ.get('STANDING_FILE','standing_v5c.json')
SV=[r for r in json.load(open(os.path.join(ROOT,'results',SFILE)))['rows'] if r['A']==A_ST][0]['x']
R4=json.load(open(os.path.join(ROOT,'results','squat_sym.json'))); cx0=R4['reference']['comx0']
C,_,_=setup(); UP=np.array([0,1.0,0]); HEEL=tf(C.L.Tcal,C.heel_local); TAL=mesh('talus','r').reshape(-1,3).mean(0)
dz,tt=SV['stance_dz_mm'],SV['extra_toe_out_deg']
def Ry(t): a=np.radians(-t); c,s_=np.cos(a),np.sin(a); return np.array([[c,0,s_],[0,1,0],[-s_,0,c]])
RY=Ry(tt)
def W_(p): return RY@(p-HEEL)+HEEL+np.array([0,0,dz/1000])
from support_point import support_point
SUP,SUP_INFO=support_point(C,HEEL,cx0,tf,mesh)
import grounding; G_GND,GND=grounding.apply(C)   # STANCE-TRIPOD-01: grounded planted forefoot (GROUND_FILE); identity if unset
if GND: HEEL=tf(C.L.Tcal,C.heel_local); SUP=tf(G_GND,SUP)   # heel landmark moves vertically only -> the STANCE yaw/shift is unchanged
SUPw=W_(SUP); print('support point',SUP_INFO,'grounding',GND)
# STANCE-TRIPOD-01 / NORD 7587580612: carry the stance support criterion onto the trajectory (SQ_SUPPORT=1): heel / MT1 / MT5 nominal
# skin within [0, SQ_SUPPORT_MAX_MM] (existing activePatchThresholdMm 0.25) of the explicit floor GND['floor']['y_m'] (penalty band).
# MT1/MT5 ride on the planted forefoot (constant); the heel depends on psi only (calcaneus->forefoot), so the band limits heel roll.
SQS=bool(os.environ.get('SQ_SUPPORT')) and GND is not None
if SQS:
    _P=json.load(open(os.path.join(ROOT,'data_sym','plantar.json'))); _N=_P['calibration']['morphologiesMm']['nominal']
    HEEL_SKIN=[np.array(r['vertices'])+_N['heel']/1000*np.array(r['normal']) for r in _P['regions'] if r['id']=='r-heel'][0]
    FLOOR_Y=GND['floor']['y_m']; SMAX=float(os.environ.get('SQ_SUPPORT_MAX_MM','0.25'))
def supres(hg):   # ENGINE-01 §08 counterfactual (#7900595577): SQ_SUPPORT_SOFT=w (mm) -> softplus band instead of the hinge (default: hinge, unchanged)
    w=float(os.environ.get('SQ_SUPPORT_SOFT','0'))
    if w<=0: return 50*max(0.0,-hg)+50*max(0.0,hg-SMAX)
    if os.environ.get('SQ_SUPPORT_SOFT_KIND','softplus')=='c2':   # one-sided compact C2 hinge: 0 inside the band, exact hinge beyond w
        def h(x):
            if x<=0: return 0.0
            if x>=w: return x
            t=x/w; return w*(6*t**3-8*t**4+3*t**5)
        return 50*h(-hg)+50*h(hg-SMAX)
    sp=lambda x: float(np.logaddexp(0.0,x))
    return 50*w*sp(-hg/w)+50*w*sp((hg-SMAX)/w)
def heel_gap(s): return (float(tf(s['Tc'],HEEL_SKIN)[:,1].min())-FLOOR_Y)*1000 if SQS else 0.0
def com(s,rot,phi,psi,th):
    Ta=C.world3(rot,phi,psi)[1]; A=W_(tf(Ta,TAL)); H=W_(s['H']); K=W_(s['K']); t=np.radians(th)
    hat=H+HAT_COM*np.array([np.sin(t),np.cos(t),0]); m=MASS
    return (m['hat']*hat+m['thigh']*(H+0.433*(K-H))+m['shank']*(K+0.433*(A-K)))/(m['hat']+m['thigh']+m['shank'])
rot0,phi0,psi0,f0=SV['rot'],SV['stj'],SV['heel_roll'],SV['knee_f']
s0=state2(C,rot0,phi0,psi0,f0,0.0); SH0=shank(C,s0['Tt'])[0]; K0=s0['K']; Hw0=W_(s0['H'])
R0=np.linalg.inv(s0['Tt'][:3,:3])@s0['Tc'][:3,:3]
def rear(s):  # calcaneus vs tibia since standing, about standing foot axes; returns (eversion+, tibial IR+)
    D=(np.linalg.inv(s['Tt'][:3,:3])@s['Tc'][:3,:3])@R0.T; rw=s0['Tt'][:3,:3]@(Rot.from_matrix(D).as_rotvec()*180/np.pi)
    return -float(rw@C.fwd), -float(rw@UP)
def hipflex(H,K,th):
    t=np.array([np.sin(np.radians(th)),np.cos(np.radians(th)),0]); return float(180-np.degrees(np.arccos(np.clip(unit(K-H)@t,-1,1))))
print('standing: rot %.1f stj %.1f roll %.1f f %.1f | dz %.0f toe-out +%.1f | hip z err %.2f mm'%(rot0,phi0,psi0,f0,dz,tt,(Hw0[2]-H0[2])*1000))
stage1=[]; x=np.array([phi0,psi0,f0,0.0])
K_STEP=float(os.environ.get('K_STEP','1')); F_STEP=float(os.environ.get('F_STEP','2'))
# MOTION-01 depth (#7821700408): hip-flexion stop is a parameter (default 120 deg = previous behaviour, byte-identical);
# SQ_STOP_THIGH_HORIZONTAL=1 ends the blend at the first key where the hip centre is at/below the knee centre (thigh parallel).
HIP_STOP=float(os.environ.get('HIP_STOP_DEG','120')); THIGH_STOP=bool(os.environ.get('SQ_STOP_THIGH_HORIZONTAL'))
for k in np.arange(0,45+1e-9,K_STEP):
    rot=rot0+k
    def res(v):
        phi,psi,f,u=v; s=state2(C,rot,phi,psi,f,u); ev,ir=rear(s); lat=(s['K']-K0)@C.lat*1000
        th=shank(C,s['Tt'])[0]-SH0; cm=com(s,rot,phi,psi,th); Hw=W_(s['H'])
        hg=heel_gap(s)
        return [latres(lat)*LAT_W/10, ir-CC*ev, (Hw[2]-H0[2])*1000*float(os.environ.get('HIPZ_W','0.1')), (cm[0]-SUPw[0])*1000/10, 0.5*(psi-psi0)/15, 0.05*u, supres(hg) if SQS else 0.0]
    if k>0: x=least_squares(res,x,bounds=([-10,-float(os.environ.get('SQ_PSI_MAX','40')),-150,-float(os.environ.get('SQ_U_MAX','20'))],[float(os.environ.get('SQ_PHI_MAX','40')),float(os.environ.get('SQ_PSI_MAX','40')),10,float(os.environ.get('SQ_U_MAX','20'))])).x
    s=state2(C,rot,*x); g=C.gaps3(rot,x[0],x[1]); ev,ir=rear(s); th=shank(C,s['Tt'])[0]-SH0; Hw=W_(s['H']); Kw=W_(s['K'])
    rr=res(x)
    stage1.append(dict(k=float(k),shank=shank(C,s['Tt'])[0],shank_from_standing=th,stj=float(x[0]),heel_roll=float(x[1]),knee_flex=float(-x[2]),tibrot=float(x[3]),
        eversion=ev,tibial_IR=ir,knee_lat_mm=float((s['K']-K0)@C.lat*1000),pelvis_drop_mm=float((Hw0[1]-Hw[1])*1000),trunk=th,hip_flex=hipflex(Hw,Kw,th),
        residual=[float(q) for q in rr[:4]],heel_gap_mm=heel_gap(s),support_band_residual=float(rr[6]),min_gap=float(min(g[q] for q in KEYS)),limiter=min(KEYS,key=lambda q:g[q])))
    if stage1[-1]['min_gap']<0 and k>0: break
ok1=[r for r in stage1 if r['min_gap']>=0 and max(map(abs,r['residual']))<0.5 and (not SQS or -0.02<=r['heel_gap_mm']<=SMAX+0.001)]   # support band: existing penetrationMm 0.02
for r in ok1[::6]+[ok1[-1]]:
    print('k %2d shank %5.1f (%5.1f) | stj %5.1f roll %5.1f ev %4.1f IR %4.1f lat %4.0f | knee %5.1f u %5.1f drop %4.0f hip %5.1f | gap %.2f %s'%(r['k'],r['shank'],r['shank_from_standing'],r['stj'],r['heel_roll'],r['eversion'],r['tibial_IR'],r['knee_lat_mm'],r['knee_flex'],r['tibrot'],r['pelvis_drop_mm'],r['hip_flex'],r['min_gap'],r['limiter']))
L1=ok1[-1]; rot=rot0+L1['k']; stage2=[]; u=L1['tibrot']; th=L1['trunk']
for fl in np.arange(L1['knee_flex'],150,F_STEP):
    def res2(v):
        s=state2(C,rot,L1['stj'],L1['heel_roll'],-fl,v[0]); cm=com(s,rot,L1['stj'],L1['heel_roll'],v[1]); Hw=W_(s['H'])
        return [(Hw[2]-H0[2])*1000,(cm[0]-SUPw[0])*1000]
    sol=least_squares(res2,[u,th],bounds=([-20,-20],[20,89])); u,th=sol.x
    s=state2(C,rot,L1['stj'],L1['heel_roll'],-fl,u); Hw=W_(s['H']); Kw=W_(s['K']); hf=hipflex(Hw,Kw,th)
    stage2.append(dict(knee_flex=float(fl),tibrot=float(u),trunk=float(th),hip_flex=hf,pelvis_drop_mm=float((Hw0[1]-Hw[1])*1000),residual_mm=float(np.abs(sol.fun).max())))
    if th>60 or hf>HIP_STOP: break
ok2=[q for q in stage2 if q['trunk']<=60 and q['hip_flex']<=HIP_STOP and q['residual_mm']<0.5]
D2=ok2[-1] if ok2 else None
print('stage2 deepest:',{k:round(v,1) for k,v in D2.items()} if D2 else None)
# ---- BLEND (C1 transition; PHYSICS-01 #3 7688527986): replaces the corner coupled -> free-trunk. Parameter = knee flexion f.
# From the stage-1 pose where k >= kmax - W (kmax = last accepted k), k(f) follows a cubic Hermite from (f_a, k_a, slope s_a) to
# (f_a + 2W/s_a, kmax, 0), then stays at kmax. At each f the free unknowns are subtalar, heel roll, tibial rotation and trunk pitch,
# with the stage-1 residuals (knee drift band, IR-coupling, hip z, COM over support, heel-roll and u regularisers, support band) but
# the trunk is FREE (balance decides it) instead of tied to the shank. Stage-1 poses satisfy these equations, so the curve is
# continued with matching slope (C1). Off unless SQ_BLEND_W (deg) is set. Same stop rules as stage 2 (trunk 60 / hip flexion 120).
blend=[]
if os.environ.get('SQ_BLEND_W'):
    Wb=float(os.environ['SQ_BLEND_W']); kmax=ok1[-1]['k']; ia=next(i for i,r in enumerate(ok1) if r['k']>=kmax-Wb)
    ra,rp=ok1[ia],ok1[ia-1]; sa=(ra['k']-rp['k'])/(ra['knee_flex']-rp['knee_flex']); fa=ra['knee_flex']; Dl=2*(kmax-ra['k'])/sa
    def k_of(fl):
        if fl>=fa+Dl: return kmax
        x=(fl-fa)/Dl
        if os.environ.get('SQ_BLEND_QUINTIC'):   # quintic Hermite: value+slope matched at both ends, zero curvature at both ends (C2 saturation)
            h00=1-10*x**3+15*x**4-6*x**5; h10=x-6*x**3+8*x**4-3*x**5; h01=10*x**3-15*x**4+6*x**5; return h00*ra['k']+h10*Dl*sa+h01*kmax
        h00,h10,h01=2*x**3-3*x**2+1,x**3-2*x**2+x,-2*x**3+3*x**2; return h00*ra['k']+h10*Dl*sa+h01*kmax
    hist=[(r['knee_flex'],np.array([r['stj'],r['heel_roll'],r['tibrot'],r['trunk']])) for r in (ok1[ia-2],ok1[ia-1])]   # C1 continuation: deviation from the step-scaled linear extrapolation
    WS=float(os.environ.get('SQ_BLEND_SMOOTH','0.2')); TW=float(os.environ.get('SQ_BLEND_TIE','10'))
    def tie(fl):   # stage-1 coaching cue (trunk parallel to shank change) released smoothly over the blend window -> C1 hand-over
        x=min(1.0,max(0.0,(fl-fa)/float(os.environ.get('SQ_BLEND_TIE_LEN','6')))); return 1-(6*x**5-15*x**4+10*x**3)   # quintic release (C2)
    xb=np.array([ra['stj'],ra['heel_roll'],ra['tibrot'],ra['trunk']]); fl=fa
    print('blend: from k %.2f (knee %.1f, slope %.3f deg/deg) to kmax %.2f at knee %.1f'%(ra['k'],fa,sa,kmax,fa+Dl))
    while True:
        k=k_of(fl); rot=rot0+k
        def resb(v):
            phi,psi,u,thb=v; s=state2(C,rot,phi,psi,-fl,u); ev,ir=rear(s); lat=(s['K']-K0)@C.lat*1000
            cm=com(s,rot,phi,psi,thb); Hw=W_(s['H']); hg=heel_gap(s)
            return [latres(lat)*LAT_W/10, ir-CC*ev, (Hw[2]-H0[2])*1000*float(os.environ.get('HIPZ_W','0.1')), (cm[0]-SUPw[0])*1000/10, 0.5*(psi-psi0)/15, 0.05*u, supres(hg) if SQS else 0.0]+list(np.array([WS,WS,WS,WS*float(os.environ.get('SQ_BLEND_SMOOTH_TRUNK_X','1'))])*(np.array(v)-(hist[-1][1]+(hist[-1][1]-hist[-2][1])*(fl-hist[-1][0])/(hist[-1][0]-hist[-2][0]))))+[TW*tie(fl)*(thb-(shank(C,s['Tt'])[0]-SH0))]
        xb=least_squares(resb,xb,bounds=([-10,-float(os.environ.get('SQ_PSI_MAX','40')),-float(os.environ.get('SQ_U_MAX','20')),-20],[float(os.environ.get('SQ_PHI_MAX','40')),float(os.environ.get('SQ_PSI_MAX','40')),float(os.environ.get('SQ_U_MAX','20')),89])).x
        phi,psi,u,thb=xb; s=state2(C,rot,phi,psi,-fl,u); g=C.gaps3(rot,phi,psi); ev,ir=rear(s); Hw=W_(s['H']); Kw=W_(s['K']); rr=resb(xb); hf=hipflex(Hw,Kw,thb)
        blend.append(dict(k=float(k),shank=shank(C,s['Tt'])[0],shank_from_standing=shank(C,s['Tt'])[0]-SH0,stj=float(phi),heel_roll=float(psi),knee_flex=float(fl),tibrot=float(u),
            eversion=ev,tibial_IR=ir,knee_lat_mm=float((s['K']-K0)@C.lat*1000),pelvis_drop_mm=float((Hw0[1]-Hw[1])*1000),trunk=float(thb),hip_flex=hf,
            residual=[float(q) for q in rr[:4]],heel_gap_mm=heel_gap(s),support_band_residual=float(rr[6]),min_gap=float(min(g[q] for q in KEYS)),limiter=min(KEYS,key=lambda q:g[q])))
        hist=[hist[-1],(fl,xb.copy())]
        if THIGH_STOP: blend[-1]['hip_minus_knee_mm'] = float((Hw[1] - Kw[1]) * 1000)
        if (THIGH_STOP and Hw[1] <= Kw[1]) or thb>60 or hf>HIP_STOP or blend[-1]['min_gap']<0 or max(map(abs,blend[-1]['residual']))>=0.5: break
        fl+=(float(os.environ['SQ_BLEND_FINE_STEP']) if os.environ.get('SQ_BLEND_FINE_FROM') and fl>=float(os.environ['SQ_BLEND_FINE_FROM'])-1e-9 else float(os.environ.get('SQ_BLEND_STEP',F_STEP)))   # PHYSICS-06: denser keys near the bottom
    blend_start_index=ia; print('blend rows %d, last: knee %.1f trunk %.1f hip %.1f drop %.1f gap %.3f res %s'%(len(blend),blend[-1]['knee_flex'],blend[-1]['trunk'],blend[-1]['hip_flex'],blend[-1]['pelvis_drop_mm'],blend[-1]['min_gap'],np.round(blend[-1]['residual'],3)))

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
    s=state2(C,rot,L1['stj'],L1['heel_roll'],-D2['knee_flex'],D2['tibrot']); femw=np.array([W_(p) for p in tf(s['W']@s['Rf'],FR)]) if False else (tf(s['W']@s['Rf'],FR)-HEEL)@RY.T+HEEL+np.array([0,0,dz/1000])
    tibw=(tf(s['Tt'],mesh('tibia','r'))-HEEL)@RY.T+HEEL+np.array([0,0,dz/1000]); Hw=W_(s['H'])
    def Rz(a): c,s_=np.cos(a),np.sin(a); T=np.eye(4); T[:2,:2]=[[c,-s_],[s_,c]]; return T
    def pel(share):
        T=np.eye(4); T[:3,3]=-H0; B=np.eye(4); B[:3,3]=Hw; return tf(B@Rz(-np.radians(D2['trunk']*share))@T,PEL0)
    contacts=dict(femur_tibia=gap(femw,tibw),femur_pelvis_share1=gap(femw,pel(1.0)),femur_pelvis_share05=gap(femw,pel(0.5)),pelvis_hip_offset_mm=float(np.linalg.norm(Hw0-H0)*1000))
    print('stage3 contacts mm',contacts)
json.dump(dict(grounding=GND,support=SUP_INFO,standing_file=SFILE,A_stand=A_ST,coupling=CC,knee_drift_mm=DR,standing=SV,stage1=stage1,stage2=stage2,deepest=D2,contacts=contacts,blend=blend,blend_from_stage1_ok_index=(blend_start_index if blend else None),blend_W_deg=os.environ.get('SQ_BLEND_W')),open(os.path.join(ROOT,'results',f'squat_v5_A{int(A_ST)}'+os.environ.get('TAG','')+'.json'),'w'),indent=1)
