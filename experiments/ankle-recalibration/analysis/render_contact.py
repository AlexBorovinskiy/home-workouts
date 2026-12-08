import sys,os,json;sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from final import *
from render2 import render, pen_mask
import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
F=json.load(open('results/final.json'))
def mask_tibia(J,s,Mtal):
    tib=surf('tibia',s); tal=surf('talus',s)
    g,_,_=signed_gap(tib,J.A0[0],tal,Mtal,maskA=None)
    return g<0
fig,axs=plt.subplots(1,2,figsize=(12,6),dpi=110)
for a_,s in zip(axs,'rl'):
    J,ax,c,R,rms=build(s); rows=F[s]['rows']
    r0=[r for r in rows if r['rot']>=0]; k=0
    while k+1<len(r0) and min(r0[k+1]['tibia'],r0[k+1]['fibula'])>=0: k+=1
    M=J.pose(ax,c,r0[k]['rot']+6)
    pt=pen_mask(J,s,M); tm=mask_tibia(J,s,M)
    med=np.array([0,0,-1.]) if s=='r' else np.array([0,0,1.])
    view_dir=unit(np.array([1.,0,0])+0.8*med)     # anteromedial viewer
    z=view_dir; y=np.array([0,1.,0]); x=unit(np.cross(y,z)); V=np.vstack([x,y,z])
    cen=c@V.T*1000; lim=((cen[0]-45,cen[0]+45),(cen[1]-35,cen[1]+45))
    tib=surf('tibia',s); tal=surf('talus',s); fib=surf('fibula',s)
    items=[('tibia',tf(J.A0[0],tib[0]),tib[2],tm),('fibula',tf(J.A0[1],fib[0]),fib[2],None),('talus',tf(M,tal[0]),tal[2],pt)]
    render(a_,items,V,lim,'%s: клин. %.1f° (предел %.1f° + 6°)\nкрасное — взаимное проникновение'%({'r':'Правый','l':'Левый'}[s],J.clinical(M),r0[k]['clin']))
fig.suptitle('Где упирается голеностоп при тыльном сгибании: вид спереди-изнутри',fontsize=12)
plt.tight_layout(rect=[0,0,1,0.93]); plt.savefig('figures/contact-anteromedial.png',facecolor='white'); print('ok')
