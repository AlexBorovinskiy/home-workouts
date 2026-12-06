"""Foot chain with an extra tarsometatarsal (TMT) twist: the metatarsal-phalangeal block is planted, the midfoot
(navicular, cuboid, cuneiforms) twists relative to it about a TMT axis through the 2nd metatarsal base along the
2nd metatarsal long axis (angle tau). Talus/calcaneus/midfoot as in Chain3 (talocrural rot, subtalar phi, heel roll psi).
With tau != 0 the heel landmark is no longer on a single rotation axis, so heel height becomes a real condition."""
import sys,os,json; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import numpy as np, chain3
from chain4 import *
from midfoot_gaps import Pair
TMT_PAIRS=(('medial_cuneiform','metatarsal_1'),('intermediate_cuneiform','metatarsal_2'),('lateral_cuneiform','metatarsal_3'),('cuboid','metatarsal_4'),('cuboid','metatarsal_5'))
class ChainT(chain3.Chain3):
    def __init__(s_,s):
        super().__init__(s)
        A0=s_.A0; V=tf(A0[3],mesh('metatarsal_2',s).reshape(-1,3))
        c=V.mean(0); U,S,Vt=np.linalg.svd(V-c,full_matrices=False); ax=Vt[0]
        fwd=tf(A0[3],s_.L.lm['mt1'])-tf(A0[3],s_.heel_local); ax=ax if ax@fwd>0 else -ax
        proj=(V-c)@ax; base=V[proj<proj.min()+0.015].mean(0)
        s_.tax_tmt=unit(ax); s_.tcen=base
        s_.tmt=[Pair(a,s,b,s,Ma0=A0[3],Mb0=A0[3]) for a,b in TMT_PAIRS]
    def rel4(s_,rot,phi,psi,tau):
        tal,cal,mid=s_.rel3(rot,phi,psi); Rn=s_.shift(rot)@rot_about(s_.L.ax,s_.L.c,rot); Rs=rot_about(s_.sax,s_.sc,phi); D=rot_about(s_.cax,s_.ccen,psi)
        mt=Rn@Rs@D@rot_about(s_.tax_tmt,s_.tcen,tau)@s_.A0[3]
        return tal,cal,mid,mt
    def world4(s_,rot,phi,psi,tau):
        tal,cal,mid,mt=s_.rel4(rot,phi,psi,tau); W=s_.L.Tcal@np.linalg.inv(mt)
        return W@s_.A0[0],W@tal,W@cal,W@mid,W
    def gaps4(s_,rot,phi,psi,tau):
        tal,cal,mid,mt=s_.rel4(rot,phi,psi,tau); Mf=s_.fib_ref(rot)
        gt,gf,_=s_.J.gap(tal)
        g=dict(tibia=gt,fibula=gf,talus_calc=s_.tc.gap(tal,cal),talus_nav=s_.tn.gap(tal,mid),calc_cuboid=s_.cc.gap(cal,mid),calc_nav=s_.cn.gap(cal,mid),calc_fibula=s_.cfib.gap(cal,Mf))
        g['tmt']=min(p.gap(mid,mt) for p in s_.tmt); return g
if __name__=='__main__':
    import chain as _c
    _c.STJ_CHOICE['r']=[-0.862,-0.5,0.088]
    s='r'; L=Leg(s); C0=chain3.Chain3(s); chain3.CJ_CHOICE[s]=unit(C0.sc-tf(C0.A0[3],L.lm['heel'])).tolist(); C=ChainT(s)
    rot,phi,psi=14.0,32.1,18.2
    h0=tf(C.world4(rot,phi,psi,0)[2],C.heel_local)
    for tau in (-10,-5,0,5,10):
        Tt,Ta,Tc,Tm,W=C.world4(rot,phi,psi,tau); g=C.gaps4(rot,phi,psi,tau); h=tf(Tc,C.heel_local)
        print('tau %3d | heel dy %.2f mm dlat %.2f | shank %s | gaps'%(tau,(h-h0)[1]*1000,(h-h0)@C.lat*1000,np.round(shank(C,Tt),2)),{k:round(v,2) for k,v in g.items()})
    print('TMT axis',np.round(C.tax_tmt,3))
