import sys,os,json;sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from stance import *
def foot_axes_world(L):
    f,n=foot_frame({k:tf(L.Tcal,v) for k,v in L.lm.items()})
    up=np.array([0,1.,0]); fwd=unit(f-up*(f@up))
    med=np.cross(up,fwd) if L.s=='r' else np.cross(fwd,up)   # medial direction
    # check: for right foot, medial = -Z-ish
    return fwd,up,med
def orient(L,st,ax_ref):
    Rn=rot_about(L.ax,L.c,st['rot']); Rs=rot_about(L.sax,L.spv,st['phi'])
    Wn=L.Tcal@np.linalg.inv(Rn@Rs@L.A0[3])
    a=unit((Wn@Rn)[:3,:3]@ax_ref)   # axis attached to talus
    fwd,up,med=foot_axes_world(L)
    if a@fwd<0: a=-a
    incl=np.degrees(np.arcsin(a@up)); dev=np.degrees(np.arctan2(a@med,a@fwd))
    return incl,dev
if __name__=='__main__':
    for s in 'rl':
        L=Leg(s); st=solve_standing(L)
        fwd,up,med=foot_axes_world(L); print(s,'medial dir',med.round(2))
        rig=unit(np.array(atlas['sides'][s]['axes']['subtalar']['axis']))
        S=json.load(open(f'results/stj_search_{s}.json'))
        top=sorted(S,key=lambda r:(-r['range'],r['seat_dev_mm'] or 9))[:5]
        print(s,'rig axis: incl %.1f dev %.1f'%orient(L,st,rig))
        for r in top: print('   cand',np.round(r['axis'],3),'incl %.1f dev %.1f'%orient(L,st,np.array(r['axis'])),'range',r['lo'],r['hi'],'seat %.2f'%r['seat_dev_mm'])
