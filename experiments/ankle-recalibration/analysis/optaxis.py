import sys,json;import os;sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from fast import *
from scipy.optimize import minimize
def basis(ax):
    a=unit(ax); t=unit(np.cross(a,[0,1,0])); b=np.cross(a,t); return a,t,b
def make(ax0,c0,x):
    a,t,b=basis(ax0)
    ax=unit(a+np.tan(np.radians(x[0]))*t+np.tan(np.radians(x[1]))*b)
    c=c0+(x[2]*t+x[3]*b)/1000
    return ax,c
def evaluate(J,ax,c,sg,angles):
    rows=[]
    for d in angles:
        M=J.pose(ax,c,sg*d); gt,gf,_=J.gap(M); rows.append((d,J.clinical(M),gt,gf))
    return rows
def optimise(s,clin_target=45,clear=0.25):
    J=Faster(s)
    P,N,up=trochlea_points(s,J.A0)
    ax0,c0,R,rms=fit_cylinder(P,np.array(atlas['sides'][s]['axes']['ankle']['axis']))
    sg=1 if J.clinical(J.pose(ax0,c0,5))>J.clinical(J.pose(ax0,c0,0)) else -1
    off=-J.clinical(J.A0[2])  # degrees from donor zero to clinical 0
    df=np.arange(0,off+clin_target+0.1,5.0); pf=np.arange(-30,0,10.0)
    angles=np.r_[pf,df]
    def f(x):
        if abs(x[0])>25 or abs(x[1])>25 or abs(x[2])>8 or abs(x[3])>8: return 1e6
        ax,c=make(ax0,c0,x); tot=0
        for d in angles:
            gt,gf,_=J.gap(J.pose(ax,c,sg*d)); g=min(gt,gf)
            tot+=max(0,clear-g)**2
        return tot
    best=None
    for x0 in ([0,0,0,0],):
        r=minimize(f,x0,method='Nelder-Mead',options=dict(xatol=0.05,fatol=1e-4,maxiter=400,initial_simplex=None))
        if best is None or r.fun<best.fun: best=r
        print(s,'start',x0,'->',r.x.round(2),round(r.fun,3),flush=True)
    ax,c=make(ax0,c0,best.x)
    return J,dict(cyl_axis=ax0,cyl_centre=c0,radius_mm=R*1000,rms_mm=rms*1000,opt_axis=ax,opt_centre=c,x=best.x,fun=best.fun,sign=sg,offset_deg=off)
if __name__=='__main__':
    res={}
    for s in 'rl':
        J,r=optimise(s)
        rows=evaluate(J,r['opt_axis'],r['opt_centre'],r['sign'],np.arange(-30,81,2.0))
        r['rows']=rows; res[s]={k:(v.tolist() if hasattr(v,'tolist') else v) for k,v in r.items()}
        for d,cl,gt,gf in rows[::3]: print('  %s rot %5.1f clin %7.2f tib %6.2f fib %6.2f'%(s,d,cl,gt,gf))
    json.dump(res,open('results/opt1.json','w'),default=float)
