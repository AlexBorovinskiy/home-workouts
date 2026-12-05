import sys;import os;sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from gaps import *
from scipy.optimize import least_squares
def unit(v): return v/np.linalg.norm(v)
def trochlea_points(s,A0,maxgap=0.005):
    tal=surf('talus',s); tib=surf('tibia',s)
    mt=tib[0][:,1]<-0.33
    g,w,_=signed_gap(tal,A0[2],tib,A0[0],maskB=mt)
    n=tal[1]@A0[2][:3,:3].T
    up=unit(tf(A0[0],np.array([0,0,0.]))-tf(A0[0],np.array([0,-0.4,0.])))  # tibia local +y in world
    sel=(g<maxgap)&(n@up>0.5)
    return w[sel], n[sel], up
def fit_cylinder(P,axis0):
    c0=P.mean(0); a0=unit(axis0)
    # init: radius from projecting
    def params_to(a):
        th,ph=a[:2]; ax=np.array([np.cos(th)*np.cos(ph),np.sin(th)*np.cos(ph),np.sin(ph)])
        return ax,a[2:5],a[5]
    th0=np.arctan2(a0[1],a0[0]); ph0=np.arcsin(a0[2])
    def res(a):
        ax,c,r=params_to(a); d=P-c; dperp=d-np.outer(d@ax,ax)
        return np.linalg.norm(dperp,axis=1)-r
    best=None
    for dy in [-0.01,-0.02,-0.03]:
        x0=np.r_[th0,ph0,c0+np.array([0,dy,0]),0.02]
        r=least_squares(res,x0,loss='soft_l1',f_scale=0.0005)
        if best is None or r.cost<best.cost: best=r
    ax,c,R=params_to(best.x)
    # move c to closest point to centroid along axis
    c=c+ax*((P.mean(0)-c)@ax)
    if ax[2]<0: ax=-ax
    rms=np.sqrt(np.mean(res(best.x)**2))
    return ax,c,R,rms
