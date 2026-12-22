"""Whole-body squat interface: per-frame lower-limb state of the current mechanism (v5d) for visualisation and for the
spine/upper-body model. Input: results/squat_v5_A-24_knee2.json (+ standing_v5c_knee2.json). Output:
results/squat_frames_v5d.json, schema 'claude-squat-frames/1' (see 'schema' inside the file).
Frame convention: symmetric world frame of data_sym (metres, +X anterior, +Y up, +Z right; pelvic symmetry plane z=0).
Matrices: 4x4 local->world, column-major (16 numbers), applied to the donor-reference local buffers of each bone
(right side). Left side: the same bones mirrored, i.e. local buffers S*p with S=diag(1,1,-1) and reversed winding,
matrix = S*M_right*S (det +1)."""
import os,sys,json
HERE=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,HERE); ROOT=os.path.join(HERE,'..')
os.environ.setdefault('ANKLE_DATA',os.path.join(ROOT,'data_sym'))
import chain as _chain
_chain.STJ_CHOICE['r']=[-0.862,-0.5,0.088]
import squat_sym as Q
from squat_sym import *
from patella import Patella
SRCF=os.environ.get('SRC','squat_v5_A-24_knee2.json'); SRC=json.load(open(os.path.join(ROOT,'results',SRCF)))
OUTF=os.environ.get('OUT','squat_frames_v5d_r3.json'); _pa=[None]
T_DOWN=float(os.environ.get('T_DOWN','2.0')); T_HOLD=float(os.environ.get('T_HOLD','0.5')); T_UP=float(os.environ.get('T_UP','2.0'))
C,_,_=setup(); import grounding; G_GND,GND=grounding.apply(C); PAT=Patella(kc,ka,tf(C.A0[0],mesh('tibia','r').reshape(-1,3))); HEEL=tf(C.L.Tcal,C.heel_local); SV=SRC['standing']
def Ry(t): a=np.radians(-t); c,s_=np.cos(a),np.sin(a); R=np.eye(4); R[:3,:3]=[[c,0,s_],[0,1,0],[-s_,0,c]]; return R
def sh(v): T=np.eye(4); T[:3,3]=v; return T
STANCE=sh(HEEL+np.array([0,0,SV['stance_dz_mm']/1000]))@Ry(SV['extra_toe_out_deg'])@sh(-HEEL)
S=np.diag([1.0,1.0,-1.0,1.0])
cm=lambda A:[float(x) for x in np.asarray(A).T.reshape(-1)]
TAL=mesh('talus','r').reshape(-1,3).mean(0)
def com3(s,rot,phi,psi,th):
    Ta=C.world3(rot,phi,psi)[1]; A=tf(STANCE@Ta,TAL); H=tf(STANCE,s['H']); K=tf(STANCE,s['K']); t=np.radians(th)
    hat=H+HAT_COM*np.array([np.sin(t),np.cos(t),0]); m=MASS
    return ((m['hat']*hat+m['thigh']*(H+0.433*(K-H))+m['shank']*(K+0.433*(A-K)))/(m['hat']+m['thigh']+m['shank'])).tolist()
st1=[r for r in SRC['stage1'] if r['min_gap']>=0 and max(map(abs,r['residual']))<0.5 and -0.02<=r.get('heel_gap_mm',0.0)<=0.251]
HIP_STOP=float(os.environ.get('HIP_STOP_DEG','120'))   # same parameter as squat_v5 (default 120 = previous behaviour)
st2=[r for r in SRC['stage2'] if r['trunk']<=60 and r['hip_flex']<=HIP_STOP and r['residual_mm']<0.5]
st2=[r for r in st2 if abs(r['knee_flex']-st1[-1]['knee_flex'])>1e-6]   # drop the free-trunk frame that repeats the last coupled pose
keys=[('coupled',r,r) for r in st1]+[('free-trunk',r,st1[-1]) for r in st2]
if SRC.get('blend'):   # C1 transition variant (squat_v5 SQ_BLEND_W): coupled up to the blend start, then blend rows (own ankle/foot pose)
    bl=[r for r in SRC['blend'] if r['trunk']<=60 and r['hip_flex']<=HIP_STOP and r['min_gap']>=0 and max(map(abs,r['residual']))<0.5 and -0.02<=r.get('heel_gap_mm',0.0)<=0.251]
    ia=[i for i,r in enumerate(st1) if abs(r['k']-SRC['blend'][0]['k'])<1e-9 and abs(r['knee_flex']-SRC['blend'][0]['knee_flex'])<1e-9]
    keys=[('coupled',r,r) for r in st1[:ia[0]]]+[('blend',r,r) for r in bl]
rot0=SV['rot']; H_st=None; frames=[]; FACT=[]   # FACTORS_OUT: optional per-key producer factors (default off, output unchanged)
for phase,r,fr in keys:
    rot=rot0+fr['k']; s=state2(C,rot,fr['stj'],fr['heel_roll'],-r['knee_flex'],r['tibrot'])
    Tt,Ta,Tc,W=C.world3(rot,fr['stj'],fr['heel_roll'])
    Mp,alpha,dl=PAT.rel(-r['knee_flex'],s['Rf'],_pa[0]); _pa[0]=alpha
    bones=dict(tibia=STANCE@Tt,fibula=STANCE@W@C.fib_ref(rot),talus=STANCE@Ta,calcaneus=STANCE@Tc,forefoot=STANCE@C.L.Tcal,femur=STANCE@W@s['Rf'],patella=STANCE@W@s['Rf']@Mp)
    Hw=tf(STANCE,s['H']); Kw=tf(STANCE,s['K'])
    if H_st is None: H_st=Hw.copy()
    g=C.gaps3(rot,fr['stj'],fr['heel_roll'])
    FACT.append(dict(W=np.asarray(W).tolist(),Rf=np.asarray(s['Rf']).tolist()))
    frames.append(dict(phase=phase,pelvis_drop_mm=float((H_st[1]-Hw[1])*1000),
        pelvis=dict(hip_centre_right=Hw.tolist(),hip_centre_left=(S[:3,:3]@Hw).tolist(),trunk_pitch_deg=float(r['trunk']),
                    pelvis_pitch_deg_bounds=[float(0.5*r['trunk']),float(r['trunk'])],note='pelvis pitch = lumbar-dependent share of trunk pitch; 50-100% bounds tested for contacts'),
        joints=dict(talocrural_rot_deg=float(rot),talocrural_clinical_deg=float(C.J.clinical(C.rel3(rot,fr['stj'],fr['heel_roll'])[0])),
                    subtalar_deg=float(fr['stj']),heel_roll_deg=float(fr['heel_roll']),knee_flex_deg=float(r['knee_flex']),tibial_rotation_deg=float(r['tibrot']),
                    hip_flex_deg=float(r['hip_flex']),patellar_flexion_deg=float(alpha),shank_inclination_deg=float(fr['shank']),calcaneal_eversion_deg=float(fr['eversion']),tibial_IR_vs_calcaneus_deg=float(fr['tibial_IR'])),
        knee_centre_right=Kw.tolist(),com=[com3(s,rot,fr['stj'],fr['heel_roll'],r['trunk'])[0],com3(s,rot,fr['stj'],fr['heel_roll'],r['trunk'])[1],0.0],
        foot_min_gap_mm=float(min(g[q] for q in KEYS)),
        bones_right={k:cm(v) for k,v in bones.items()},bones_left={k:cm(S@v@S) for k,v in bones.items()}))
# time profile: cosine ease in pelvis drop for descent, hold, mirrored ascent
D=[f['pelvis_drop_mm'] for f in frames]; Dmax=max(D)
def t_of(d): return float(T_DOWN*np.arccos(np.clip(1-2*d/Dmax,-1,1))/np.pi)
seq=[]
if os.environ.get('TIMING','drop')=='path':
    from retime_frames import path_times
    keep,tt=path_times(frames,T_DOWN)
    if len(keep)<len(frames): print('TIMING=path: dropped %d repeated keyframes'%(len(frames)-len(keep)))
    frames=[frames[i] for i in keep]; FACT=[FACT[i] for i in keep]
else:
    tt=np.maximum.accumulate([t_of(f['pelvis_drop_mm']) for f in frames]); tt=tt+np.arange(len(tt))*1e-6   # strictly increasing
for f,t in zip(frames,tt): g=dict(f); g['t']=float(t); g['direction']='descent'; seq.append(g)
for f,t in zip(reversed(frames[:-1]),reversed(tt[:-1])): g=dict(f); g['t']=float(T_DOWN+T_HOLD+T_UP-t*T_UP/T_DOWN); g['direction']='ascent'; seq.append(g)
seq[len(frames)-1]['hold_until']=T_DOWN+T_HOLD
schema=dict(name='claude-squat-frames/1',revision=int(os.environ.get('REVISION','3')),changes_r5=['hip lateral position enforced tightly in the solver (HIPZ_W=10): hip z variation 0.238 mm -> <1e-4 mm, bilateral pelvis closure exact (ENGINEER MVP-05)'],changes_r4=['dense keyframes (talocrural 0.25 deg, knee 0.5 deg steps) so that per-bone interpolation errors at joints fall below ~0.01 mm (QA interpolation finding)'],changes_r2=['patella added','strictly increasing t (repeated transition frame removed)'],changes_r3=['com is the bilateral whole-body COM (z=0); r2 reported a right-side proxy with z = right hip z'],frame='symmetric world (data_sym): metres, +X anterior, +Y up, +Z right, pelvic plane z=0',
    matrices='4x4 local->world, column-major; right: donor-reference local buffers; left: buffers S*p (S=diag(1,1,-1), reversed winding), matrix S*M*S',
    bones=dict(tibia='TIBIA_RIGHT',fibula='FIBULA_RIGHT',talus='TALUS_RIGHT',calcaneus='CALCANEUS_RIGHT',forefoot='NAVICULAR, CUBOID, CUNEIFORMS, METATARSALS, PHALANGES (rigid block, planted)',femur='FEMUR (VHM, reference frame)',patella='PATELLA (VHM): rotation about the knee axis + radial seating, constant patellar-tendon length (analysis/patella.py)'),
    not_modelled=['soft tissue','spine/upper body (trunk is a pitch target only)'],
    time='seconds; cosine ease of pelvis drop (TIMING=drop) or of the combined drop/trunk/knee path (TIMING=path: COM height + trunk, analysis/retime_frames.py): descent T_DOWN, hold T_HOLD, ascent T_UP',timing_mode=os.environ.get('TIMING','drop'),
    com='whole-body COM of the bilateral symmetric model (Winter-type HAT/thigh/shank masses; feet and arms not included; HAT on the pelvic mid-plane). z=0 by symmetry; x is kept over the standing support point')
out=dict(schema=schema,mechanism=dict(version='v5d',commit_source='results/'+SRCF,subtalar_axis=_chain.STJ_CHOICE['r'],standing=SV,coupling=SRC['coupling'],knee_drift_mm=SRC['knee_drift_mm'],
    open_issues=['heel roll +22 deg from standing (midtarsal) exceeds ~15 deg','mortise is the depth limiter','pelvis/lumbar share not yet from a spine model']),
    timing=dict(T_DOWN=T_DOWN,T_HOLD=T_HOLD,T_UP=T_UP),frames=seq)
if GND: out['grounding']=GND; out['floor']=dict(GND['floor'],plane='y = floor.y_m (horizontal, +Y up), explicit, fixed for all frames')
json.dump(out,open(os.path.join(ROOT,'results',OUTF),'w'))
if os.environ.get('FACTORS_OUT'):   # local only (donor frame): STANCE constant, W(t) and Rf(t) per keyframe, sequence index map descent+mirrored ascent
    idx=list(range(len(frames)))+list(range(len(frames)-2,-1,-1))
    json.dump(dict(schema='claude-producer-factors/1',femur_world='STANCE @ W[k] @ Rf[k] (4x4, row-major here)',STANCE=STANCE.tolist(),keys=FACT,frame_to_key=idx),open(os.environ['FACTORS_OUT'],'w'))
print('frames',len(seq),'keyframes',len(frames),'bottom drop %.1f mm at t=%.2f s; size %.1f MB'%(Dmax,T_DOWN,os.path.getsize(os.path.join(ROOT,'results',OUTF))/1e6))
