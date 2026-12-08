import sys,json;import os;sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from stance import *
from render2 import render, COL
import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
from PIL import Image
PL=json.load(open('results/planted.json'))
def scene_old(L,a):
    A=atlas_frame(L.s,'ankle',a); rel=np.linalg.inv(A[0])  # tibia ref->? build with foot fixed at old standing
    # old path: talus relative tibia from atlas, subtalar as old standing (calc rel talus from axial)
    tal_tib=np.linalg.inv(A[0])@A[2]; talcal=np.linalg.inv(L.Ttal)@L.Tcal
    Ttal=L.Ttal; Ttib=Ttal@np.linalg.inv(tal_tib); Tfib=Ttib@np.linalg.inv(A[0])@A[1]
    return Ttib,Tfib,Ttal,L.Tcal
def scene_new(L,st,k):
    Rn=rot_about(L.ax,L.c,st['rot']+k); Rs=rot_about(L.sax,L.spv,st['phi'])
    Wn=L.Tcal@np.linalg.inv(Rn@Rs@L.A0[3])
    return Wn@L.A0[0],Wn@L.A0[1],Wn@Rn@L.A0[2],L.Tcal
def items(s,T):
    return [('tibia',tf(T[0],surf('tibia',s)[0]),surf('tibia',s)[2],None),('fibula',tf(T[1],surf('fibula',s)[0]),surf('fibula',s)[2],None),
            ('talus',tf(T[2],surf('talus',s)[0]),surf('talus',s)[2],None),('calcaneus',tf(T[3],surf('calcaneus',s)[0]),surf('calcaneus',s)[2],None)]
def shank(L,Ttib):
    f=foot_frame({k:tf(L.Tcal,v) for k,v in L.lm.items()})[0]; up=np.array([0,1.,0]); fwd=unit(f-up*(f@up))
    d=tib_dir(L.s,Ttib); return float(np.degrees(np.arctan2(d@fwd,d@up)))
def side_view(L):
    f=foot_frame({k:tf(L.Tcal,v) for k,v in L.lm.items()})[0]; up=np.array([0,1.,0]); fwd=unit(f-up*(f@up)); lat=np.cross(fwd,up)
    lat = lat if L.s=='r' else -lat
    return np.vstack([fwd,up,lat])   # look from lateral, foot forward to the right
if __name__=='__main__':
    for s in 'rl':
        L=Leg(s); st=solve_standing(L); V=side_view(L)
        heel=tf(L.Tcal,L.lm['heel'])@V.T*1000
        lim=((heel[0]-120,heel[0]+330),(heel[1]-40,heel[1]+470))
        hi=atlas['sides'][s]['motions']['ankle']['range'][1]; ast=atlas['standing']['ankleDeg'][s]
        kl=PL[s]['limit_tol_0']['k']; k1=PL[s]['limit_tol_1.0']['k']
        rows={r['k']:r for r in PL[s]['rows']}
        fig,axs=plt.subplots(1,3,figsize=(13,6.2),dpi=110)
        cases=[(scene_old(L,ast),'Риг: стойка\nголень %.1f° к вертикали'%shank(L,scene_old(L,ast)[0])),
               (scene_old(L,hi),'Риг: максимум (+%d°)\nголень %.1f° к вертикали'%(hi,shank(L,scene_old(L,hi)[0]))),
               (scene_new(L,st,kl),'Новая ось: максимум без проникновения\nголень %+.1f° к вертикали'%rows[kl]['shank_fwd_deg'])]
        for a_,(T,ttl) in zip(axs,cases):
            render(a_,items(s,T),V,lim,ttl)
            a_.axhline(heel[1]-19.2,color='0.6',lw=0.8)
        fig.suptitle({'r':'Правая','l':'Левая'}[s]+' нога, стопа закреплена на полу, вид снаружи',fontsize=12)
        plt.tight_layout(); plt.savefig(f'figures/planted-{s}.png',facecolor='white'); plt.close()
        print(s,'old standing shank',shank(L,scene_old(L,ast)[0]),'old max',shank(L,scene_old(L,hi)[0]))
        continue
        # GIF
        frames=[]
        ks=list(np.arange(0,kl+0.1,2))+[kl]; ks=ks+ks[-2:0:-1]
        for k in ks:
            fig,a_=plt.subplots(figsize=(4.6,5.6),dpi=90)
            render(a_,items(s,scene_new(L,st,k)),V,lim,'Новая ось · голень %+.1f°'%rows[int(round(k))]['shank_fwd_deg'])
            a_.axhline(heel[1]-19.2,color='0.6',lw=0.8)
            fig.canvas.draw(); frames.append(Image.fromarray(np.asarray(fig.canvas.buffer_rgba())[:,:,:3])); plt.close()
        frames[0].save(f'figures/planted-{s}.gif',save_all=True,append_images=frames[1:],duration=140,loop=0)
        print('ok',s,len(frames))
