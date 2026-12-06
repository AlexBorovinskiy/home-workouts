"""v5c: full-leg standing with subtalar axis B where the stance itself (foot placement on the floor) is free:
stance half-width change dz and extra toe-out t (rotation about the vertical through the heel landmark).
Knee = pure rig hinge (u = w = 0). Unknowns: talocrural rot, subtalar, heel roll, knee f, dz, t.
Conditions: rig sagittal shank, foot/ankle transverse angle A, hip lateral position (pelvis width), COM over the
foot support point (heel-MT midpoint line, same relative point as the v4 standing), knee centre over the foot line;
t weakly regularised. Writes results/standing_v5c.json."""
import os,sys,json
HERE=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,HERE); ROOT=os.path.join(HERE,'..')
os.environ.setdefault('ANKLE_DATA',os.path.join(ROOT,'data_sym'))
import chain as _chain
_chain.STJ_CHOICE['r']=[-0.862,-0.5,0.088]
import squat_sym as Q
from squat_sym import *
from scipy.optimize import least_squares
R4=json.load(open(os.path.join(ROOT,'results','squat_sym.json'))); cx0=R4['reference']['comx0']
C,_,_=setup(); UP=np.array([0,1.0,0]); HEEL=tf(C.L.Tcal,C.heel_local)
TAL=mesh('talus','r').reshape(-1,3).mean(0)
def Ry(t):  # extra toe-out t deg for the right foot (forward vector turns toward +Z)
    a=np.radians(-t); c,s_=np.cos(a),np.sin(a); return np.array([[c,0,s_],[0,1,0],[-s_,0,c]])
def to_world(p,dz,t): return Ry(t)@(p-HEEL)+HEEL+np.array([0,0,dz/1000])
# support point in the foot frame: where the v4 standing COM fell (same relative position under the foot)
s4=state2(C,21.30,5.99,9.38,-0.95,0); SUP=np.array([cx0,HEEL[1],0.0]); SUP[2]=HEEL[2]+(cx0-HEEL[0])*C.fwd[2]/C.fwd[0]
def com3(s,rot,phi,psi,dz,t):
    Ta=C.world3(rot,phi,psi)[1]; A=to_world(tf(Ta,TAL),dz,t); H=to_world(s['H'],dz,t); K=to_world(s['K'],dz,t)
    hat=H+HAT_COM*UP; th=H+0.433*(K-H); sh=K+0.433*(A-K); m=MASS
    return (m['hat']*hat+m['thigh']*th+m['shank']*sh)/(m['hat']+m['thigh']+m['shank']),H
def ang_tr(a,b):
    p=lambda v:(v-(v@UP)*UP)/np.linalg.norm(v-(v@UP)*UP); a,b=p(a),p(b)
    d=float(np.degrees(np.arctan2(np.cross(a,b)@UP,a@b))); return d-180 if d>90 else d+180 if d<-90 else d
sh_t=shank(C,C.L.Ttib)[0]
KST=os.environ.get('KNEE_STAND')   # if set: standing knee flexion (deg) replaces the rig sagittal-shank condition
AS=[float(a) for a in os.environ.get('A_LIST','-27,-24,-22,-19,-17,-14').split(',')]
OUT=[]
for A in AS:
    def res(v):
        rot,phi,psi,f,dz,t=v; s=state2(C,rot,phi,psi,f,0.0); cm,Hw=com3(s,rot,phi,psi,dz,t); supw=to_world(SUP,dz,t)
        return [(shank(C,s['Tt'])[0]-sh_t) if KST is None else (f+float(KST)), ang_tr(C.lat,s['W'][:3,:3]@C.L.ax)-A, (Hw[2]-H0[2])*1000/10,
                (cm[0]-supw[0])*1000/10, ((s['K']-HEEL)@C.lat)*1000/10, 0.02*t, 0.05*max(0.0,f)]
    best=None
    for x0 in ([12,27,11.6,-1,0,0],[20,6,0,-1,0,0],[10,30,15,-3,-30,10]):
        r=least_squares(res,x0,bounds=([0,-10,-40,-60,-150,-30],[45,40,40,10,150,40]))
        if best is None or r.cost<best.cost: best=r
    v=best.x; s=state2(C,*v[:4],0.0); g=C.gaps3(*v[:3])
    toe=float(np.degrees(np.arctan2((Ry(v[5])@C.fwd)[2],(Ry(v[5])@C.fwd)[0])))
    rec=dict(A=A,x=dict(zip(['rot','stj','heel_roll','knee_f','stance_dz_mm','extra_toe_out_deg'],map(float,v))),residual=[float(q) for q in best.fun[:5]],
             toe_out_deg=toe,shank_sagittal=float(shank(C,s['Tt'])[0]),heel_z_mm=float((HEEL[2]*1000+v[4])),min_gap=float(min(g.values())),limiter=min(g,key=g.get))
    OUT.append(rec)
    print('A %d | rot %.1f stj %.1f roll %.1f f %.1f | stance dz %.0f mm toe-out %.1f deg (heel z %.0f mm) | res %s | min gap %.2f %s'%(A,*v[:4],v[4],toe,rec['heel_z_mm'],np.round(best.fun[:5],2),rec['min_gap'],rec['limiter']),flush=True)
json.dump(dict(note='residuals: [shank deg, A deg, hip z cm, COM-support cm, knee-over-foot cm]; f>0 = hyperextension',rows=OUT),open(os.path.join(ROOT,'results','standing_v5c%s.json'%('' if KST is None else '_knee'+KST)),'w'),indent=1)
