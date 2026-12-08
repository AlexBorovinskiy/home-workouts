"""Patella kinematics for the visual squat. Reference (donor) femur/patella/tibia surfaces. Relative to the femur the patella
rotates about the knee hinge axis (through the rig knee centre) by alpha and translates radially (from the axis, toward the
patella centroid) by delta, so that (1) the patellar-tendon length (patella inferior pole -> tibial tuberosity) stays at
its reference value and (2) the patellofemoral clearance (minimum patella-to-femur vertex distance) stays at its
reference value (patella seated on the trochlea/condyles). Gives the patella pose for any knee
flexion f (rig hinge convention, f<0 = flexion) and tibial rotation u. Self-test prints alpha/flex and the patellofemoral gap."""
import os,sys,json
HERE=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,HERE); ROOT=os.path.join(HERE,'..')
import numpy as np
from scipy.spatial import cKDTree
from scipy.optimize import brentq
VHM=os.path.join(ROOT,'data','vhm')
def _u(v): return v/np.linalg.norm(v)
def tf_(M,P): return P@M[:3,:3].T+M[:3,3]
def rot_about(ax,c,deg):
    a=_u(np.asarray(ax,float)); t=np.radians(deg); K=np.array([[0,-a[2],a[1]],[a[2],0,-a[0]],[-a[1],a[0],0]])
    R=np.eye(3)+np.sin(t)*K+(1-np.cos(t))*K@K; M=np.eye(4); M[:3,:3]=R; M[:3,3]=c-R@c; return M
class Patella:
    def __init__(s_,kc,ka,TIB_REF):
        s_.P=np.load(os.path.join(VHM,'patella_right_world.npy')).astype(float); F=np.load(os.path.join(VHM,'femur_right_world.npy')).astype(float)
        s_.PV=np.unique(np.round(s_.P*1e6).astype(np.int64),axis=0)/1e6; FV=np.unique(np.round(F*1e6).astype(np.int64),axis=0)/1e6
        s_.ka=_u(np.asarray(ka)); kc=np.asarray(kc)
        d=cKDTree(s_.PV).query(FV)[0]; troch=FV[d<0.006]
        # circle fit of the trochlear contact in the plane perpendicular to the knee axis
        e1=_u(np.cross(s_.ka,[1,0,0])); e2=np.cross(s_.ka,e1); q=np.c_[(troch-kc)@e1,(troch-kc)@e2]
        A=np.c_[2*q,np.ones(len(q))]; b=(q**2).sum(1); x=np.linalg.lstsq(A,b,rcond=None)[0]
        s_.tc=kc+x[0]*e1+x[1]*e2; s_.tr=float(np.sqrt(x[2]+x[0]**2+x[1]**2))
        s_.pole=s_.PV[np.argmin(s_.PV[:,1])]            # inferior pole (reference, knee extended, +Y up)
        T=TIB_REF; top=T[:,1].max(); band=T[(T[:,1]<top-0.02)&(T[:,1]>top-0.07)]
        s_.tub=band[np.argmax(band[:,0])]               # tibial tuberosity: most anterior point 20-70 mm below the plateau
        s_.L0=float(np.linalg.norm(s_.pole-s_.tub)); s_.FV=FV
        s_.kc=kc; s_.FT=cKDTree(FV); s_.sub=s_.PV[::4]; s_.g0=float(s_.FT.query(s_.sub)[0].min())
        pc=s_.PV.mean(0)-kc; s_.rad=_u(pc-(pc@s_.ka)*s_.ka)
    def pose(s_,a,dl):
        R=rot_about(s_.ka,s_.kc,a); M=R.copy(); M[:3,3]+=R[:3,:3]@(s_.rad*dl); return M
    def seat(s_,a):
        h=lambda dl: s_.FT.query(tf_(s_.pose(a,dl),s_.sub))[0].min()-s_.g0
        try: return brentq(h,-0.045,0.03)
        except ValueError: return 0.0
    def rel(s_,f,Rf_tib_to_fem,a0=None):
        """patella pose relative to the femur reference frame. Rf_tib_to_fem: femur pose relative to the tibia (4x4, reference coords)."""
        tub_f=(np.linalg.inv(Rf_tib_to_fem)@np.r_[s_.tub,1])[:3]   # tuberosity expressed in femur-reference coords
        def g(a):
            M=s_.pose(a,s_.seat(a)); return np.linalg.norm((M@np.r_[s_.pole,1])[:3]-tub_f)-s_.L0
        if a0 is not None:
            grid=np.linspace(a0-6,a0+6,13); vals=[g(a) for a in grid]
            if all(np.sign(vals[i])==np.sign(vals[i+1]) for i in range(len(grid)-1)): grid=np.linspace(-10,140,76); vals=[g(a) for a in grid]
        else:
            grid=np.linspace(-10,140,76); vals=[g(a) for a in grid]
        a=None
        for i in range(len(grid)-1):
            if np.sign(vals[i])!=np.sign(vals[i+1]): a=brentq(g,grid[i],grid[i+1]); break
        if a is None: a=grid[int(np.argmin(np.abs(vals)))]
        dl=s_.seat(a); return s_.pose(a,dl),float(a),float(dl)
if __name__=='__main__':
    os.environ.setdefault('ANKLE_DATA',os.path.join(ROOT,'data_sym'))
    import squat_sym as Q
    from squat_sym import kc,ka,hc,mesh,tf
    TIB=tf(Q.setup()[0].A0[0],mesh('tibia','r').reshape(-1,3))
    P=Patella(kc,ka,TIB); print('tendon L0 %.1f mm; reference patellofemoral clearance %.2f mm'%(P.L0*1000,P.g0*1000))
    PF=cKDTree(P.FV)
    for f in (0,-30,-60,-90,-110):
        Rf=rot_about(ka,kc,f); Mrel,a,dl=P.rel(f,Rf)
        pw=tf(Mrel,P.PV); d,i=PF.query(pw); L=np.linalg.norm(tf(Mrel,P.pole[None])[0]-tf(np.linalg.inv(Rf),P.tub[None])[0])
        print('knee flex %4d | patella rotation %6.1f (ratio %.2f) radial %+.1f mm | patella-femur %.2f mm | tendon %.1f mm'%(-f,-a,(a/f) if f else 0,dl*1000,d.min()*1000,L*1000))
