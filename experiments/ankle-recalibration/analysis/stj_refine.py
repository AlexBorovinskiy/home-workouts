import sys,os,json;sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from subtalar_search import *
from optaxis import basis
from scipy.optimize import minimize
from stj_frame import *
def post_cyl(J):
    from fitaxis import fit_cylinder
    best=None
    for a0 in [np.array([1.,0,0]),np.array([0,0,1.]),np.array([0.7,-0.4,-0.6]),np.array([-0.7,-0.4,-0.6]),np.array([0.7,0.4,0.6])]:
        r=fit_cylinder(J.Pp,a0)
        if best is None or r[3]<best[3]: best=r
    return best
def model(J,cand,x):
    a,t,b=basis(np.array(cand['axis']))
    ax=unit(a+np.tan(np.radians(x[0]))*t+np.tan(np.radians(x[1]))*b)
    c=np.array(cand['centre'])+(x[2]*t+x[3]*b)/1000
    return ax,c,x[4]
def pose(J,ax,c,k,slide_dir,phi):
    M=rot_about(ax,c,phi); M[:3,3]+=slide_dir*(k*phi/1000.0); return M@J.A0[3]
def refine(s,target):
    J=STJ(s); S=json.load(open(f'results/stj_search_{s}.json'))
    cand=sorted(S,key=lambda r:(-r['range'],r['seat_dev_mm'] or 9))[0]
    pax,pc,pR,prms=post_cyl(J)
    g0p=J.facet_gap(J.A0[3],J.Pp); g0a=J.facet_gap(J.A0[3],J.Pa)
    lo,hi=target; angles=[a for a in np.arange(lo,hi+0.1,4.0) if a!=0]
    def cost(x):
        if abs(x[0])>12 or abs(x[1])>12 or abs(x[2])>10 or abs(x[3])>10 or abs(x[4])>0.4: return 1e6
        ax,c,k=model(J,cand,x); tot=0
        for p in angles:
            M=pose(J,ax,c,k,pax,p); g=J.gap(M)
            sd=max(abs(J.facet_gap(M,J.Pp)-g0p),abs(J.facet_gap(M,J.Pa)-g0a))
            tot+=max(0,0.1-g)**2+0.05*max(0,sd-0.5)**2
        return tot
    r=minimize(cost,[0,0,0,0,0],method='Nelder-Mead',options=dict(maxiter=500,xatol=0.05,fatol=1e-5))
    ax,c,k=model(J,cand,r.x)
    rows=[]
    for p in np.arange(-40,40.1,1.0):
        M=pose(J,ax,c,k,pax,p); rows.append(dict(phi=float(p),gap=float(J.gap(M)),seat=float(max(abs(J.facet_gap(M,J.Pp)-g0p),abs(J.facet_gap(M,J.Pa)-g0a)))))
    return J,dict(axis=ax.tolist(),centre=c.tolist(),slide_mm_per_deg=float(k),slide_dir=pax.tolist(),post_facet_R_mm=pR*1000,post_facet_rms_mm=prms*1000,x=r.x.tolist(),cost=float(r.fun),start=cand,rows=rows)
if __name__=='__main__':
    s=sys.argv[1]; target=tuple(map(float,sys.argv[2:4]))
    J,res=refine(s,target)
    json.dump(res,open(f'results/stj_refined_{s}.json','w'),indent=1)
    rows=res['rows']; i0=40
    good=lambda r:r['gap']>=0
    hi=i0
    while hi+1<len(rows) and good(rows[hi+1]): hi+=1
    lo=i0
    while lo-1>=0 and good(rows[lo-1]): lo-=1
    print(s,'axis',np.round(res['axis'],3),'slide %.3f mm/deg'%res['slide_mm_per_deg'],'x',np.round(res['x'],2),'cost %.4f'%res['cost'],'range [%g,%g]'%(rows[lo]['phi'],rows[hi]['phi']),'max seat dev in range %.2f'%max(r['seat'] for r in rows[lo:hi+1]))
