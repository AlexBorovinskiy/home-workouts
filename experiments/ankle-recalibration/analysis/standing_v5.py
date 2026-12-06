"""v5 standing on the symmetric model with subtalar axis B and the full leg: unknowns talocrural rot, subtalar,
heel roll, knee flexion f, tibial rotation u; conditions: rig sagittal shank, transverse foot/ankle-axis angle A,
hip lateral position (pelvis width), COM over the standing point (u weakly regularised). Writes results/standing_v5.json."""
import os,sys,json
HERE=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,HERE); ROOT=os.path.join(HERE,'..'); os.environ.setdefault('ANKLE_DATA',os.path.join(ROOT,'data_sym'))
import chain as _chain
_chain.STJ_CHOICE['r']=[-0.862,-0.5,0.088]
import squat_sym as Q
from squat_sym import *
from scipy.optimize import least_squares
R4=json.load(open(os.path.join(ROOT,'results','squat_sym.json'))); cx0=R4['reference']['comx0']
C,_,_=setup(); UP=np.array([0,1.0,0])
def ang_tr(a,b):
    p=lambda v:(v-(v@UP)*UP)/np.linalg.norm(v-(v@UP)*UP); a,b=p(a),p(b)
    d=float(np.degrees(np.arctan2(np.cross(a,b)@UP,a@b))); return d-180 if d>90 else d+180 if d<-90 else d
sh_t=shank(C,C.L.Ttib)[0]; HEEL=tf(C.L.Tcal,C.heel_local)
OUT=[]
for A in (-27,-24,-22,-19):
    def res(v):
        rot,phi,psi,f,u=v; s=state2(C,rot,phi,psi,f,u); W=s['W']
        return [shank(C,s['Tt'])[0]-sh_t, ang_tr(C.lat,W[:3,:3]@C.L.ax)-A, (s['H'][2]-H0[2])*1000/10, (com_x(C,s,rot,phi,psi,0.0)-cx0)*1000/10, 0.05*u]
    best=None
    for x0 in ([12,27,11.6,-1,0],[20,6,0,-1,0],[15,15,5,-1,0]):
        r=least_squares(res,x0,bounds=([0,-10,-40,-60,-20],[45,40,40,10,20]))
        if best is None or r.cost<best.cost: best=r
    v=best.x; s=state2(C,*v); g=C.gaps3(*v[:3]); kl=(s['K']-HEEL)@C.lat*1000
    OUT.append(dict(A=A,x=dict(zip(['rot','stj','heel_roll','knee_f','tibrot_u'],map(float,v))),residual=[float(q) for q in best.fun[:4]],knee_lateral_of_foot_line_mm=float(kl),min_gap=float(min(g.values())),limiter=min(g,key=g.get),shank_side=float(shank(C,s['Tt'])[1])))
    print('A %d | rot %.1f stj %.1f roll %.1f knee %.1f u %.1f | res %s | knee lat of foot line %.0f mm | min gap %.2f %s | shank side %.1f'%(A,*v,np.round(best.fun[:4],2),kl,min(g.values()),min(g,key=g.get),shank(C,s['Tt'])[1]))
json.dump(dict(note='residuals: [shank deg, A deg, hip z cm, COM cm]; positive knee_f = hyperextension',rows=OUT),open(os.path.join(ROOT,'results','standing_v5.json'),'w'),indent=1)
