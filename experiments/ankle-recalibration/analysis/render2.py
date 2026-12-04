import sys,json;import os;sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from final import *
import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
from matplotlib.collections import PolyCollection
F=json.load(open('results/final.json'))
COL={'tibia':(0.90,0.86,0.74),'fibula':(0.74,0.82,0.92),'talus':(0.62,0.82,0.62),'calcaneus':(0.86,0.74,0.88)}
def tris_world(name,s,M,mask_y=None):
    V,N,Fc=surf(name,s); W=tf(M,V)
    T=Fc
    if mask_y is not None: T=T[(V[T][:,:,1]<mask_y).all(1)]
    return W,T
def render(ax_,items,view,lim,title,pen_sets=()):
    polys=[];cols=[];depth=[]
    L=unit(np.array([0.25,0.55,0.8]))
    for name,W,T,pen in items:
        P=W@view.T; tri=P[T]
        n=np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0]); nn=n/ (np.linalg.norm(n,axis=1,keepdims=True)+1e-15)
        front=nn[:,2]>0
        c0=np.array(COL[name]); sh=0.25+0.75*np.clip(nn@L,0,1)
        col=np.outer(sh,c0)
        if pen is not None:
            pt=pen[T].any(1); col[pt]=np.outer(sh[pt],[0.95,0.15,0.1])
        x=tri[:,:,0].mean(1)*1000; y=tri[:,:,1].mean(1)*1000
        inb=front&(x>lim[0][0]-5)&(x<lim[0][1]+5)&(y>lim[1][0]-5)&(y<lim[1][1]+5)
        polys.append(tri[inb][:,:,:2]*1000); cols.append(col[inb]); depth.append(tri[inb][:,:,2].mean(1))
    P=np.concatenate(polys); C=np.clip(np.concatenate(cols),0,1); D=np.concatenate(depth); o=np.argsort(D)
    ax_.add_collection(PolyCollection(P[o],facecolors=C[o],edgecolors='none',antialiased=False))
    ax_.set_xlim(*lim[0]); ax_.set_ylim(*lim[1]); ax_.set_aspect('equal'); ax_.axis('off'); ax_.set_title(title,fontsize=10)
def views(s):
    lat=np.array([0,0,1.]) if s=='r' else np.array([0,0,-1.])
    side=np.vstack([[1.,0,0] if s=='r' else [-1.,0,0],[0,1.,0],lat])  # lateral view, anterior right for r / left for l
    side=np.vstack([np.cross([0,1.,0],lat),[0,1.,0],lat])
    front=np.vstack([[0,0,-1.],[0,1.,0],[1.,0,0]])
    return side,front
def pen_mask(J,s,Mtal,tol=0.0):
    tal=surf('talus',s); tib=surf('tibia',s); fib=surf('fibula',s)
    gt,_,_=signed_gap(tal,Mtal,tib,J.A0[0],maskB=J.mt); gf,_,_=signed_gap(tal,Mtal,fib,J.A0[1],maskB=J.mf)
    return np.minimum(gt,gf)<-tol*1e-3
def limit_rot(rows,tol=0.0):
    r0=[r for r in rows if r['rot']>=0]; k=0
    while k+1<len(r0) and min(r0[k+1]['tibia'],r0[k+1]['fibula'],r0[k+1]['calc_tibia'],r0[k+1]['calc_fibula'])>=-tol: k+=1
    return r0[k]['rot']
if __name__=='__main__':
    for s in 'rl':
        J,ax,c,R,rms=build(s); f=F[s]
        Ttal=axial_mat(f'TALUS_{S[s]}.stl'); Tcal=axial_mat(f'CALCANEUS_{S[s]}.stl'); talcal=np.linalg.inv(Ttal)@Tcal
        lo,hi=atlas['sides'][s]['motions']['ankle']['range']; st=atlas['standing']['ankleDeg'][s]
        old=lambda a:(lambda A:J.A0[0]@(np.linalg.inv(A[0])@A[2]))(atlas_frame(s,'ankle',a))
        side,front=views(s)
        cen=c@side.T*1000; lim=((cen[0]-70,cen[0]+75),(cen[1]-70,cen[1]+65))
        rl=limit_rot(f['rows'])
        cases=[(old(st),'Риг: стойка\nклин. %.1f°'),(old(hi),'Риг: предел +%d°\nклин. %%.1f°'%hi),
               (J.pose(ax,c,rl),'Новая ось: предел\nбез проникновения, клин. %.1f°'),
               (J.pose(ax,c,rl+10),'Новая ось: +10° сверх предела\nклин. %.1f° (красное — контакт)')]
        fig,axs=plt.subplots(1,4,figsize=(17,5),dpi=110)
        for a_,(M,ttl) in zip(axs,cases):
            pen=pen_mask(J,s,M)
            items=[('tibia',*tris_world('tibia',s,J.A0[0],-0.30),None),('fibula',*tris_world('fibula',s,J.A0[1],-0.30),None),
                   ('talus',*tris_world('talus',s,M),pen),('calcaneus',*tris_world('calcaneus',s,M@talcal),None)]
            render(a_,items,side,lim,ttl%J.clinical(M) if '%' in ttl else ttl)
        side_ru={'r':'Правый','l':'Левый'}[s]
        fig.suptitle(f'{side_ru} голеностоп, вид снаружи. Голень неподвижна; клинический угол: 0° = голень ⟂ подошвенной линии, плюс = тыльное сгибание',fontsize=11)
        plt.tight_layout(); plt.savefig(f'figures/ankle-{s}-lateral.png',facecolor='white'); plt.close(); print('ok',s)
