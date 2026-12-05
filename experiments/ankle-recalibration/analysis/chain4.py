import sys,os,json;sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import chain3
from chain3 import *
from stance import Leg
def standing_with(C,phi_st):
    """standing: given subtalar phi_st, find rot (sagittal shank as old) and psi (heel on floor)."""
    target=shank(C,C.L.Ttib)[0]
    Tc0=C.world3(0,0,0)[2]; h0=tf(C.L.Tcal,C.heel_local)   # heel world in old standing (forefoot planted same)
    def res(v):
        Tt,Ta,Tc,_=C.world3(v[0],phi_st,v[1])
        return [shank(C,Tt)[0]-target,(tf(Tc,C.heel_local)-h0)[1]*1000]
    r=least_squares(res,[20,0],bounds=([0,-25],[45,25])); return r.x
def sweep4(C,rot0,phi0,psi0,kmax=45,step=1.0):
    Tt0,Ta0,Tc0,_=C.world3(rot0,phi0,psi0); k0=tf(Tt0,C.prox); h0=tf(Tc0,C.heel_local)
    rows=[]; x=np.array([phi0,psi0])
    for k in np.arange(0,kmax+0.01,step):
        rot=rot0+k
        def res(v):
            Tt,Ta,Tc,_=C.world3(rot,v[0],v[1])
            return [(tf(Tt,C.prox)-k0)@C.lat*1000/10,(tf(Tc,C.heel_local)-h0)[1]*1000]
        if k>0: x=least_squares(res,x,bounds=([-6,-25],[40,25])).x
        Tt,Ta,Tc,_=C.world3(rot,*x); sf,ss=shank(C,Tt); kn=(tf(Tt,C.prox)-k0)*1000; g=C.gaps3(rot,*x)
        rows.append(dict(k=float(k),rot=float(rot),phi=float(x[0]),psi=float(x[1]),clin=float(C.J.clinical(C.rel3(rot,*x)[0])),shank_fwd=sf,shank_side=ss,
                         knee_fwd_mm=float(kn@C.fwd),knee_lat_mm=float(kn@C.lat),heel_dy_mm=float(res(x)[1]),**{a:float(b) for a,b in g.items()}))
    return rows
if __name__=='__main__':
    s=sys.argv[1]
    L=Leg(s); C0=Chain3(s); heel=tf(C0.A0[3],L.lm['heel']); chain3.CJ_CHOICE[s]=unit(C0.sc-heel).tolist()
    C=Chain3(s); out={}
    mort=float(os.environ.get('MORTISE_MM','0'))
    for phi_st in [float(x) for x in sys.argv[2:]]:
        C.mortise_mm=0.0; rot0,psi0=standing_with(C,phi_st); C.mortise_mm=mort; C.rot_standing=rot0; g=C.gaps3(rot0,phi_st,psi0)
        Tt=C.world3(rot0,phi_st,psi0)[0]
        print(s,'standing STJ %.0f: rot %.2f psi %.2f shank %s'%(phi_st,rot0,psi0,np.round(shank(C,Tt),2)),{k:round(g[k],2) for k in KEYS},flush=True)
        rows=sweep4(C,rot0,phi_st,psi0); out[str(phi_st)]=dict(rot0=rot0,psi0=psi0,rows=rows)
        for tol in (0,0.5):
            i=limit(rows,tol,KEYS); r=rows[i]
            print('   tol %.1f: +%2.0f° shank fwd %5.1f side %5.1f | STJ %5.1f Chopart %5.1f | knee lat %4.0f heel dy %.1f'%(tol,r['k'],r['shank_fwd'],r['shank_side'],r['phi'],r['psi'],r['knee_lat_mm'],r['heel_dy_mm']),flush=True)
            if i+1<len(rows): q=rows[i+1]; print('     next',{k:round(q[k],2) for k in KEYS},'phi %.1f psi %.1f'%(q['phi'],q['psi']),flush=True)
    json.dump(out,open(f'results/chain4_{s}'+('_mortise' if mort else '')+'.json','w'))
