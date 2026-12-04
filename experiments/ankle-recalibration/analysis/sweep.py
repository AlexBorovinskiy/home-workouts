import sys;import os;sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from fitaxis import *
from clinical import landmarks_world, S
def rot_about(ax,c,deg):
    th=np.radians(deg); a=unit(ax); K=np.array([[0,-a[2],a[1]],[a[2],0,-a[0]],[-a[1],a[0],0]])
    R=np.eye(3)+np.sin(th)*K+(1-np.cos(th))*K@K
    M=np.eye(4); M[:3,:3]=R; M[:3,3]=c-R@c; return M
class Joint:
    def __init__(s_,s):
        s_.s=s; s_.A0=atlas_frame(s,'ankle',0)
        # foot landmarks in talus-local from standing track
        Ttal=axial_mat(f'TALUS_{S[s]}.stl'); lm=landmarks_world(s)
        inv=np.linalg.inv(Ttal); s_.lm_tal={k:tf(inv,v) for k,v in lm.items()}
        from clinical import tibia_axis_local
        s_.tax=tibia_axis_local(s)
        tib=surf('tibia',s); fib=surf('fibula',s)
        s_.mt=tib[0][:,1]<-0.33; s_.mf=fib[0][:,1]<-0.33
    def clinical(s_,Mtal):
        Mt=s_.A0[0]; dist,prox,pc=s_.tax
        t=unit(tf(Mt,prox)-tf(Mt,dist))
        lm={k:tf(Mtal,v) for k,v in s_.lm_tal.items()}
        heel=lm['heel'];fore=(lm['mt1']+lm['mt5'])/2;f=unit(fore-heel)
        n=unit(np.cross(lm['mt5']-heel,lm['mt1']-heel)); n= n if n@t>0 else -n
        f=unit(f-n*(f@n)); return np.degrees(np.arctan2(t@f,t@n))
    def gap(s_,Mtal):
        s=s_.s; tib=surf('tibia',s); fib=surf('fibula',s); tal=surf('talus',s)
        A=s_.A0
        g1,_,_=signed_gap(tal,Mtal,tib,A[0],maskB=s_.mt); g2,w2,_=signed_gap(tib,A[0],tal,Mtal,maskA=s_.mt)
        g3,_,_=signed_gap(tal,Mtal,fib,A[1],maskB=s_.mf); g4,w4,_=signed_gap(fib,A[1],tal,Mtal,maskA=s_.mf)
        return min(g1.min(),g2.min())*1e3, min(g3.min(),g4.min())*1e3, w2[g2.argmin()]
    def pose(s_,ax,c,deg): return rot_about(ax,c,deg)@s_.A0[2]
