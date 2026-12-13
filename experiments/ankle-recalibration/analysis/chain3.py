import json
import sys,os,json;sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from chain import *
CJ_CHOICE={'r':[0.75,0.588,-0.304],'l':[0.636,0.743,0.207]}
class Chain3(Chain):
    def __init__(s_,s):
        super().__init__(s)
        s_.cax=unit(np.array(CJ_CHOICE[s])); s_.ccen=s_.sc   # through talar head centre
        A0=s_.A0
        s_.cc=Pair('calcaneus',s,'cuboid',s,Ma0=A0[3],Mb0=A0[3]); s_.cn=Pair('calcaneus',s,'navicular',s,Ma0=A0[3],Mb0=A0[3])
        s_.tn=Pair('talus',s,'navicular',s,Ma0=A0[2],Mb0=A0[3])
        s_.heel_local=s_.L.lm['heel']
    mortise_mm=0.0; rot_standing=None
    def shift(s_,rot):
        if not s_.mortise_mm or s_.rot_standing is None: return np.eye(4)
        ax=s_.L.ax; lat=ax if (ax[2]>0)==(s_.s=='r') else -ax
        sh=min(s_.mortise_mm,s_.mortise_mm*max(0.0,rot-s_.rot_standing)/25.0)/1000
        M=np.eye(4); M[:3,3]=lat*sh; return M
    def tc_arthro(s_,rot):
        # BALANCE-SUPPORT-02 (experimental, env): talocrural joint space (absent cartilage, ~1.1 + 1.16 mm in vivo) and
        # posterior talar glide coupled to dorsiflexion. TC_SPACE_MM: talus offset distally along the tibial shaft axis;
        # TC_GLIDE_MM: posterior glide reached at TC_GLIDE_R0 + 35 deg talocrural rotation (linear, clipped).
        sp=float(os.environ.get('TC_SPACE_MM','0'))/1000; gl=float(os.environ.get('TC_GLIDE_MM','0'))/1000
        if sp==0 and gl==0: return np.eye(4)
        if not hasattr(s_,'_tc_axes'):
            TW=mesh('tibia',s_.s).reshape(-1,3); c=TW.mean(0); ax=np.linalg.svd(TW-c,full_matrices=False)[2][0]; ax=ax if ax[1]>0 else -ax
            ap=np.cross(s_.L.ax,ax); ap/=np.linalg.norm(ap); s_._tc_axes=(ax,ap)
        ax,ap=s_._tc_axes; r0=float(os.environ.get('TC_GLIDE_R0','14.0')); g=gl*min(1.0,max(0.0,(rot-r0)/35.0))
        M=np.eye(4); M[:3,3]=-ax*sp+float(os.environ.get('TC_GLIDE_SIGN','-1'))*ap*g; return M
    def tc_axis_fit(s_):
        # ANKLE-FITAXIS-01 (ANATOMY 2.0 #3 7578214105): family yaw=tilt=0 cylinder-fit direction, sign aligned to the
        # selected (dorsiflexion-positive) axis; centre stays the SELECTED centre L.c.
        if not hasattr(s_,'_ax_fit'):
            import final as _f
            P,N,up=_f.trochlea_points(s_.s,s_.L.J.A0); ax0,c0,R0,rms0=_f.fit_cylinder(P,np.array(_f.atlas['sides'][s_.s]['axes']['ankle']['axis']))
            a,t,b=_f.basis(ax0); af=unit(a); af=af if af@s_.L.ax>0 else -af; s_._ax_fit=af
        return s_._ax_fit
    def tc_rot(s_,rot):
        if os.environ.get('TC_AXIS','selected')!='fit': return rot_about(s_.L.ax,s_.L.c,rot)
        r0=float(os.environ['TC_AXIS_R0'])      # bind: identical to the selected chain at rot = r0 (control stance)
        return rot_about(s_.tc_axis_fit(),s_.L.c,rot-r0)@rot_about(s_.L.ax,s_.L.c,r0)
    def tc_dglide(s_,rot):
        # ANKLE-GLIDE B (#3 7674412274), experimental, off unless TC_DGLIDE_FILE is set: talus translation d(k) relative to the tibia
        # (tibia reference frame, from results/ankle_glide_B.json d_world_mm), k = rot - TC_DGLIDE_ROT0; d = 0 for k <= K_START - 0.25,
        # linear ramp to the first table value, linear interpolation inside the table, held constant beyond TC_DGLIDE_KMAX (no distraction part).
        f=os.environ.get('TC_DGLIDE_FILE')
        if not f: return np.eye(4)
        if not hasattr(s_,'_dg'):
            R=[r for r in json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','results',f)))['rows'] if r.get('d_world_mm')]
            km=float(os.environ.get('TC_DGLIDE_KMAX','33.25')); R=[r for r in R if r['k']<=km+1e-9]
            ks=[R[0]['k']-0.25]+[r['k'] for r in R]; ds=[[0.0,0.0,0.0]]+[r['d_world_mm'] for r in R]
            s_._dg=(np.array(ks),np.array(ds)/1000.0)
        ks,ds=s_._dg; k=rot-float(os.environ['TC_DGLIDE_ROT0'])
        M=np.eye(4); M[:3,3]=[np.interp(k,ks,ds[:,j]) for j in range(3)]; return M
    def rel3(s_,rot,phi,psi):
        Rn=s_.tc_dglide(rot)@s_.tc_arthro(rot)@s_.shift(rot)@s_.tc_rot(rot); Rs=rot_about(s_.sax,s_.sc,phi); D=rot_about(s_.cax,s_.ccen,psi)
        return Rn@s_.A0[2], Rn@Rs@s_.A0[3], Rn@Rs@D@s_.A0[3]
    def tib_ml(s_):
        # tibial anatomical medio-lateral direction, OUTWARD (toward the fibula): perpendicular to the tibial shaft (PCA of the
        # whole tibia), from the principal in-plane direction of the proximal plateau (top 25 mm), signed toward the fibula.
        if not hasattr(s_,'_tib_ml'):
            T=mesh('tibia',s_.s).reshape(-1,3); c=T.mean(0); sh=np.linalg.svd(T-c,full_matrices=False)[2][0]; sh=sh if sh[1]>0 else -sh
            top=T[(T-c)@sh>((T-c)@sh).max()-0.025]; Q=top-top.mean(0); Q=Q-np.outer(Q@sh,sh); ml=np.linalg.svd(Q,full_matrices=False)[2][0]
            ml=ml-(ml@sh)*sh; ml/=np.linalg.norm(ml); F=mesh('fibula',s_.s).reshape(-1,3).mean(0)
            ml=ml if (F-c)@ml>0 else -ml; s_._tib_ml=(ml,sh)
        return s_._tib_ml
    def fib_exc(s_,rot):
        # ANATOMY-ANKLE-01B (ANATOMY 2.0 #3 7579510946): experimental rigid lateral fibular excursion along tibial anatomical ML,
        # zero at stance FIB_EXC_R0, smooth ramp s=3u^2-2u^3, u=clamp((rot-R0)/FIB_EXC_RAMP_DEG,0,1). Moves the FIBULA ONLY.
        # extended (ANATOMY 2.0 #3 7580916397): x' = p + R(a, s*ER)(x - p) + s*(-POST*AP + ML*ml), p = proximal tibiofibular
        # facet centroid of the fibula at stance, a = fibular shaft PCA axis, ER positive = anterior surface turns outward.
        a=float(os.environ.get('FIB_EXC_MM','0'))/1000; po=float(os.environ.get('FIB_POST_MM','0'))/1000; er=float(os.environ.get('FIB_ER_DEG','0'))
        if a==0 and po==0 and er==0: return np.eye(4)
        u=min(1.0,max(0.0,(rot-float(os.environ['FIB_EXC_R0']))/float(os.environ.get('FIB_EXC_RAMP_DEG','30')))); sm=3*u*u-2*u**3
        ml,sh=s_.tib_ml(); ap,fa,p=s_.fib_frame()
        M=rot_about(fa,p,er*sm) if er else np.eye(4)
        M=M.copy(); M[:3,3]+=sm*(a*ml-po*ap); return M
    def fib_frame(s_):
        if not hasattr(s_,'_fib_frame'):
            ml,sh=s_.tib_ml(); ap=np.cross(sh,ml); ap/=np.linalg.norm(ap)
            ap=ap if ap@s_.fwd>0 else -ap
            F=mesh('fibula',s_.s).reshape(-1,3); c=F.mean(0); fa=np.linalg.svd(F-c,full_matrices=False)[2][0]
            T=mesh('tibia',s_.s).reshape(-1,3); from scipy.spatial import cKDTree as _K
            Fw=tf(s_.A0[1],F); Tw=tf(s_.A0[0],T); y=(Fw-Fw.mean(0))@sh; prox=Fw[y>y.max()-0.06]
            d,_=_K(Tw).query(prox); p=prox[d<0.003].mean(0)
            faw=s_.A0[1][:3,:3]@fa
            # sign: positive rotation turns the anterior direction toward the outward ML
            faw=faw if np.cross(faw,ap)@ml>0 else -faw
            s_._fib_frame=(ap,faw,p)
        return s_._fib_frame
    def fib_ref(s_,rot): return s_.fib_exc(rot)@s_.shift(rot)@s_.A0[1]
    def world3(s_,rot,phi,psi):
        tal,cal,fore=s_.rel3(rot,phi,psi); W=s_.L.Tcal@np.linalg.inv(fore)
        return W@s_.A0[0], W@tal, W@cal, W
    def gaps3(s_,rot,phi,psi):
        tal,cal,fore=s_.rel3(rot,phi,psi); Mf=s_.fib_ref(rot)
        if s_.mortise_mm:
            tal_=s_.J
            g1,g2,g3,g4,_=tal_.gaps_detail(tal)
            gt=min(g1.min(),g2.min())*1e3
            fib=surf('fibula',s_.s); talm=surf('talus',s_.s)
            a,_,_=signed_gap(talm,tal,fib,Mf,maskB=s_.J.mf); b,_,_=signed_gap(fib,Mf,talm,tal,maskA=s_.J.mf); gf=min(a.min(),b.min())*1e3
        else:
            gt,gf,_=s_.J.gap(tal)
            E=Mf@np.linalg.inv(s_.A0[1])
            if np.abs(E-np.eye(4)).max()>1e-15:      # experimental fibular motion (fib_exc): talus-fibula gap in the moved-fibula frame
                _,gf,_=s_.J.gap(np.linalg.inv(E)@tal)
        return dict(tibia=gt,fibula=gf,talus_calc=s_.tc.gap(tal,cal),talus_nav=s_.tn.gap(tal,fore),
                    calc_cuboid=s_.cc.gap(cal,fore),calc_nav=s_.cn.gap(cal,fore),calc_fibula=s_.cfib.gap(cal,Mf))
def sweep3(C,rot0,kmax=45,step=1.0,heel_tol_mm=0.0):
    Tt0,Ta0,Tc0,_=C.world3(rot0,0,0); k0=tf(Tt0,C.prox); h0=tf(Tc0,C.heel_local)
    rows=[]; x=np.zeros(2)
    for k in np.arange(0,kmax+0.01,step):
        rot=rot0+k
        def res(v):
            Tt,Ta,Tc,_=C.world3(rot,v[0],v[1])
            return [ (tf(Tt,C.prox)-k0)@C.lat*1000/10, (tf(Tc,C.heel_local)-h0)[1]*1000 ]
        if k>0: x=least_squares(res,x,bounds=([-6,-25],[40,25])).x
        Tt,Ta,Tc,_=C.world3(rot,*x); sf,ss=shank(C,Tt); kn=(tf(Tt,C.prox)-k0)*1000
        g=C.gaps3(rot,*x); r=res(x)
        rows.append(dict(k=float(k),rot=float(rot),phi=float(x[0]),psi=float(x[1]),clin=float(C.J.clinical(C.rel3(rot,*x)[0])),
                         shank_fwd=sf,shank_side=ss,knee_fwd_mm=float(kn@C.fwd),knee_lat_mm=float(kn@C.lat),heel_dy_mm=float(r[1]),
                         **{a:float(b) for a,b in g.items()}))
    return rows
KEYS=('tibia','fibula','talus_calc','talus_nav','calc_cuboid','calc_nav','calc_fibula')
if __name__=='__main__':
    out={}
    for s in 'rl':
        C=Chain3(s); rot0=standing_sagittal(C,0.0)
        rows=sweep3(C,rot0); out[s]=dict(rot0=rot0,rows=rows)
        for tol in (0,0.5):
            i=limit(rows,tol,KEYS); r=rows[i]
            print(s,'tol %.1f: +%2.0f° shank fwd %5.1f side %5.1f | STJ %5.1f Chopart %5.1f | knee fwd %4.0f lat %4.0f heel dy %.1f'%(tol,r['k'],r['shank_fwd'],r['shank_side'],r['phi'],r['psi'],r['knee_fwd_mm'],r['knee_lat_mm'],r['heel_dy_mm']),{k:round(r[k],2) for k in KEYS})
            if i+1<len(rows): q=rows[i+1]; print('     next',{k:round(q[k],2) for k in KEYS},'phi %.1f psi %.1f'%(q['phi'],q['psi']))
    json.dump(out,open('results/chain3_rows.json','w'))
