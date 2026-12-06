"""v5b: full-leg standing with subtalar axis B plus a knee varus/valgus compliance w (|w| <= WMAX deg, rotation about the
tibial anteroposterior axis through the knee centre). Unknowns: talocrural rot, subtalar, heel roll, knee flexion f,
tibial rotation u, varus/valgus w. Conditions: rig sagittal shank, foot/ankle transverse angle A, hip lateral position,
COM over the standing point, knee centre over the foot line (lateral offset KLAT); u and w weakly regularised.
Writes results/standing_v5b.json."""
import os,sys,json
HERE=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,HERE); ROOT=os.path.join(HERE,'..')
os.environ.setdefault('ANKLE_DATA',os.path.join(ROOT,'data_sym'))
import chain as _chain
_chain.STJ_CHOICE['r']=[-0.862,-0.5,0.088]
import squat_sym as Q
from squat_sym import *
from scipy.optimize import least_squares
WMAX=float(os.environ.get('WMAX','5')); KLAT=float(os.environ.get('KLAT_MM','0'))/1000
R4=json.load(open(os.path.join(ROOT,'results','squat_sym.json'))); cx0=R4['reference']['comx0']
C,_,_=setup(); UP=np.array([0,1.0,0])
TAXr=unit(tib_dir(C.s,np.eye(4))); VV=unit(np.cross(TAXr,ka))
def state3(rot,phi,psi,f,u,w):
    Tt,Ta,Tc,W=C.world3(rot,phi,psi); K=tf(W,kc); Rf=rot_about(TAXr,kc,u)@rot_about(VV,kc,w)@rot_about(ka,kc,f)
    return dict(Tt=Tt,Tc=Tc,W=W,K=K,H=tf(W@Rf,hc),Rf=Rf)
def ang_tr(a,b):
    p=lambda v:(v-(v@UP)*UP)/np.linalg.norm(v-(v@UP)*UP); a,b=p(a),p(b)
    d=float(np.degrees(np.arctan2(np.cross(a,b)@UP,a@b))); return d-180 if d>90 else d+180 if d<-90 else d
sh_t=shank(C,C.L.Ttib)[0]; HEEL=tf(C.L.Tcal,C.heel_local)
OUT=[]
for A in (-27,-24,-22,-19,-17):
    def res(v):
        rot,phi,psi,f,u,w=v; s=state3(*v)
        return [shank(C,s['Tt'])[0]-sh_t, ang_tr(C.lat,s['W'][:3,:3]@C.L.ax)-A, (s['H'][2]-H0[2])*1000/10,
                (com_x(C,s,rot,phi,psi,0.0)-cx0)*1000/10, ((s['K']-HEEL)@C.lat-KLAT)*1000/10, 0.05*u, 0.05*w, 0.05*max(0.0,f)]
    best=None
    for x0 in ([12,27,11.6,-1,0,0],[20,6,0,-1,0,0],[15,15,5,-1,0,0],[8,32,20,-1,10,3]):
        r=least_squares(res,x0,bounds=([0,-10,-40,-60,-20,-WMAX],[45,40,40,10,20,WMAX]))
        if best is None or r.cost<best.cost: best=r
    v=best.x; s=state3(*v); g=C.gaps3(*v[:3])
    rec=dict(A=A,x=dict(zip(['rot','stj','heel_roll','knee_f','tibrot_u','varus_valgus_w'],map(float,v))),residual=[float(q) for q in best.fun[:5]],
             min_gap=float(min(g.values())),limiter=min(g,key=g.get),shank_side=float(shank(C,s['Tt'])[1]),knee_lat_mm=float((s['K']-HEEL)@C.lat*1000))
    OUT.append(rec)
    print('A %d | rot %.1f stj %.1f roll %.1f f %.1f u %.1f w %.1f | res %s | min gap %.2f %s | shank side %.1f'%(A,*v,np.round(best.fun[:5],2),rec['min_gap'],rec['limiter'],rec['shank_side']),flush=True)
json.dump(dict(wmax=WMAX,klat_mm=KLAT*1000,note='residuals: [shank deg, A deg, hip z cm, COM cm, knee-over-foot cm]; f>0 = hyperextension; w sign along cross(tibial axis, knee axis)',rows=OUT),open(os.path.join(ROOT,'results',f'standing_v5b_w{int(WMAX)}.json'),'w'),indent=1)
