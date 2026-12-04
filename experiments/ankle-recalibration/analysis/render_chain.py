import sys,os,json;sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import chain3
from chain4 import *
from render2 import render, COL
import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
from PIL import Image
COL.update({'navicular':(0.80,0.78,0.62),'cuboid':(0.80,0.78,0.62),'cune':(0.80,0.78,0.62),'mt':(0.84,0.80,0.66),'ph':(0.84,0.80,0.66)})
FOREB=['navicular','cuboid','medial_cuneiform','intermediate_cuneiform','lateral_cuneiform']+[f'metatarsal_{i}' for i in range(1,6)]+[f'phalange_foot_{i}' for i in range(1,6)]
def items(C,rot,phi,psi):
    s=C.s; Tt,Ta,Tc,W=C.world3(rot,phi,psi); tal,cal,fore=C.rel3(rot,phi,psi); F=W@fore
    out=[('tibia',tf(Tt,surf('tibia',s)[0]),surf('tibia',s)[2],None),('fibula',tf(W@C.A0[1],surf('fibula',s)[0]),surf('fibula',s)[2],None),
         ('talus',tf(Ta,surf('talus',s)[0]),surf('talus',s)[2],None),('calcaneus',tf(Tc,surf('calcaneus',s)[0]),surf('calcaneus',s)[2],None)]
    for b in FOREB:
        key='mt' if b.startswith('meta') else 'ph' if b.startswith('phal') else 'cune' if 'cune' in b else b
        V,N,Fc=surf(b,s); out.append((key,tf(F,V),Fc,None))
    return out
def views(C):
    side=np.vstack([C.fwd,C.up,(C.lat if C.s=='r' else -C.lat)])
    front=np.vstack([(-C.lat if C.s=='r' else C.lat)*-1 if False else np.cross(C.up,-C.fwd)*-1, C.up, -C.fwd*-1])
    front=np.vstack([np.cross(C.fwd,C.up)*-1,C.up,C.fwd])   # look from anterior: viewer along +fwd toward -fwd
    return side,front
if __name__=='__main__':
    s=sys.argv[1]; phi_st=float(sys.argv[2])
    D=json.load(open(f'results/chain4_{s}.json'))[str(phi_st)]
    L=Leg(s); C0=Chain3(s); heel=tf(C0.A0[3],L.lm['heel']); chain3.CJ_CHOICE[s]=unit(C0.sc-heel).tolist(); C=Chain3(s)
    rows=D['rows']; i=limit(rows,0.0,KEYS); r0,ri=rows[0],rows[i]
    side,front=views(C)
    h=tf(L.Tcal,L.lm['heel'])
    def lim_for(V):
        p=h@V.T*1000
        return ((p[0]-170,p[0]+300),(p[1]-60,p[1]+470))
    fig,axs=plt.subplots(1,4,figsize=(18,6.5),dpi=100)
    for a_,(r,V,ttl) in zip(axs,[(r0,side,'Стойка, сбоку'),(ri,side,'Максимум, сбоку'),(r0,front,'Стойка, спереди'),(ri,front,'Максимум, спереди')]):
        lim=lim_for(V)
        if V is front:
            p=h@V.T*1000; lim=((p[0]-180,p[0]+180),(p[1]-60,p[1]+470))
        render(a_,items(C,r['rot'],r['phi'],r['psi']),V,lim,'%s\nголень %+.1f° вперёд, %+.1f° вбок\nподтаранный %+.1f°, шопаров %+.1f°'%(ttl,r['shank_fwd'],r['shank_side'],r['phi'],r['psi']))
    fig.suptitle({'r':'Правая','l':'Левая'}[s]+' нога: голеностоп + подтаранный + шопаров, пятка и передний отдел на полу, колено над стопой',fontsize=12)
    plt.tight_layout(rect=[0,0,1,0.93]); plt.savefig(f'figures/chain-{s}.png',facecolor='white'); plt.close()
    frames=[]; idx=list(range(0,i+1,2))+[i]; idx=idx+idx[-2:0:-1]
    for j in idx:
        r=rows[j]; fig,axx=plt.subplots(1,2,figsize=(8.4,5.6),dpi=80)
        render(axx[0],items(C,r['rot'],r['phi'],r['psi']),side,lim_for(side),'сбоку · голень %+.1f°'%r['shank_fwd'])
        p=h@front.T*1000; render(axx[1],items(C,r['rot'],r['phi'],r['psi']),front,((p[0]-180,p[0]+180),(p[1]-60,p[1]+470)),'спереди · колено над стопой')
        fig.canvas.draw(); frames.append(Image.fromarray(np.asarray(fig.canvas.buffer_rgba())[:,:,:3])); plt.close()
    frames[0].save(f'figures/chain-{s}.gif',save_all=True,append_images=frames[1:],duration=150,loop=0)
    print('ok',s,i)
