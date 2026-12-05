import sys,json;import os;sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from fast import *
from optaxis import basis
def circle_centre(P,ax):
    a,t,b=basis(ax); u=P@t; v=P@b
    A=np.c_[2*u,2*v,np.ones_like(u)]; y=u*u+v*v
    sol,*_=np.linalg.lstsq(A,y,rcond=None); uc,vc,k=sol; R=np.sqrt(k+uc*uc+vc*vc)
    c=uc*t+vc*b+a*(P@a).mean(); res=np.sqrt((u-uc)**2+(v-vc)**2)-R
    return c,R,np.sqrt(np.mean(res**2))
def rom(J,ax,c,sg,off,tol_mm,step=1.0,lim=60):
    """contiguous clinical range around donor zero with min gap >= -tol"""
    def ok(d):
        gt,gf,_=J.gap(J.pose(ax,c,sg*d)); return min(gt,gf)>=-tol_mm
    hi=0
    d=0
    while d<lim+off and ok(d+step): d+=step
    hi=d
    d=0
    while d>-60 and ok(d-step): d-=step
    lo=d
    return J.clinical(J.pose(ax,c,sg*lo)),J.clinical(J.pose(ax,c,sg*hi))
if __name__=='__main__':
    s=sys.argv[1]; J=Faster(s)
    P,N,up=trochlea_points(s,J.A0)
    ax0,c0,R0,rms0=fit_cylinder(P,np.array(atlas['sides'][s]['axes']['ankle']['axis']))
    off=-J.clinical(J.A0[2]); out=[]
    a,t,b=basis(ax0)
    for yaw in range(-12,13,3):
        for tilt in range(-12,13,3):
            ax=unit(a+np.tan(np.radians(yaw))*t+np.tan(np.radians(tilt))*b)
            c,R,rms=circle_centre(P,ax)
            sg=1 if J.clinical(J.pose(ax,c,5))>J.clinical(J.pose(ax,c,0)) else -1
            r={'yaw':yaw,'tilt':tilt,'R_mm':R*1000,'fit_rms_mm':rms*1000,'axis':ax.tolist(),'centre':c.tolist(),'sign':sg}
            for tol in (0.0,0.5,1.0):
                lo,hi=rom(J,ax,c,sg,off,tol,step=2.0); r[f'rom_{tol}']=[lo,hi]
            out.append(r); print(yaw,tilt,'rms %.2f'%r['fit_rms_mm'],' '.join('%s:[%.0f,%.0f]'%(k[4:],*r[k]) for k in r if k.startswith('rom_')),flush=True)
    json.dump(out,open(f'results/family_{s}.json','w'))
