import sys,json;import os;sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from final import *
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation as Rot
P=json.load(open(D+'plantar.json'))
def foot_lm_cal(s):
    Tcal=axial_mat(f'CALCANEUS_{S[s]}.stl'); inv=np.linalg.inv(Tcal); out={}
    for r in P['regions']:
        if r['side']!=s: continue
        out[r['region']]=tf(inv,tf(axial_mat(r['meshFile']),np.array(r['centerLocalM'])))
    return out
def foot_frame(lm):
    heel=lm['heel'];fore=(lm['mt1']+lm['mt5'])/2
    n=unit(np.cross(lm['mt5']-heel,lm['mt1']-heel)); n=n if n[1]>0 else -n
    f=unit(fore-heel); f=unit(f-n*(f@n)); return f,n
def twist_deg(Rrel,axis):
    q=Rot.from_matrix(Rrel[:3,:3]).as_quat(); v=q[:3]; w=q[3]
    t=2*np.arctan2(v@unit(axis),w); return np.degrees((t+np.pi)%(2*np.pi)-np.pi)
class Leg:
    def __init__(s_,s):
        s_.s=s; s_.J,s_.ax,s_.c,_,_=build(s); A0=s_.J.A0; s_.A0=A0
        s_.Ttib=axial_mat(f'TIBIA_{S[s]}.stl'); s_.Ttal=axial_mat(f'TALUS_{S[s]}.stl'); s_.Tcal=axial_mat(f'CALCANEUS_{S[s]}.stl')
        s_.W=s_.Ttib@np.linalg.inv(A0[0])      # reference->world for tibia-fixed scene
        sa=atlas['sides'][s]['axes']['subtalar']; s_.sax=unit(np.array(sa['axis'])); s_.spv=np.array(sa['pivotM'])
        s_.lm=foot_lm_cal(s)
        # old standing decomposition in reference coords
        s_.old_tal_ref=np.linalg.inv(s_.W)@s_.Ttal; s_.old_cal_ref=np.linalg.inv(s_.W)@s_.Tcal
        # old subtalar: calc relative to talus vs donor-zero relation
        rel0=np.linalg.inv(A0[2])@A0[3]; rel=np.linalg.inv(s_.old_tal_ref)@s_.old_cal_ref
        Rd=rel@np.linalg.inv(rel0)  # in talus-local... approximate twist about subtalar axis mapped to talus-local
        ax_loc=np.linalg.inv(A0[2])[:3,:3]@s_.sax
        s_.old_subtalar_twist=twist_deg(rel0@np.linalg.inv(rel0)@ (np.linalg.inv(rel0)@rel) if False else (np.linalg.inv(A0[2])@ (A0[2]@rel@np.linalg.inv(rel0)@np.linalg.inv(A0[2])) @A0[2]),ax_loc)
        s_.old_subtalar_total=np.degrees(Rot.from_matrix((rel@np.linalg.inv(rel0))[:3,:3]).magnitude())
    def cal_world(s_,rot,phi):
        Rn=rot_about(s_.ax,s_.c,rot); Rs=rot_about(s_.sax,s_.spv,phi)
        return s_.W@Rn@Rs@s_.A0[3], s_.W@Rn@s_.A0[2]
    def foot(s_,rot,phi):
        C,_=s_.cal_world(rot,phi); lm={k:tf(C,v) for k,v in s_.lm.items()}; return foot_frame(lm),lm

from clinical import tibia_axis_local
def tib_dir(s,T):
    dist,prox,pc=tibia_axis_local(s); return unit(tf(T,prox)-tf(T,dist))
def ml_dir(s,T):  # tibial transverse reference: local +z
    return unit(T[:3,:3]@np.array([0,0,1.]))
def solve_standing(L):
    s=L.s; d_old=tib_dir(s,L.Ttib)
    def tib_new(rot,phi):
        calc_ref=rot_about(L.ax,L.c,rot)@rot_about(L.sax,L.spv,phi)@L.A0[3]
        return L.Tcal@np.linalg.inv(calc_ref)@L.A0[0]
    def res(x): return (tib_dir(s,tib_new(*x))-d_old)*100
    best=None
    for x0 in ([20,0],[20,-10],[25,5],[15,-15]):
        r=least_squares(res,x0); 
        if best is None or r.cost<best.cost: best=r
    rot,phi=best.x; T=tib_new(rot,phi)
    # axial rotation of tibia about its axis vs old
    a=d_old; m_old=ml_dir(s,L.Ttib); m_new=ml_dir(s,T)
    m_old=unit(m_old-a*(m_old@a)); m_new=unit(m_new-a*(m_new@a))
    axial=np.degrees(np.arctan2(np.cross(m_old,m_new)@a,m_old@m_new))
    clin=L.J.clinical(rot_about(L.ax,L.c,rot)@L.A0[2])
    return dict(rot=rot,phi=phi,clin=clin,axial_twist_deg=axial,resid_deg=np.degrees(np.linalg.norm(best.fun)/100),Ttib=T)
