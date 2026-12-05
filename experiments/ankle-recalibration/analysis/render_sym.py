import sys,os,json;sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from symmetric import *
from render2 import render, COL
from geom import surf
import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
COL.update({'femur':(0.88,0.84,0.72),'patella':(0.88,0.84,0.72),'pelvis':(0.80,0.80,0.86),'sacrum':(0.76,0.76,0.84),'foot':(0.84,0.80,0.66)})
FOOT=['navicular','cuboid','medial_cuneiform','intermediate_cuneiform','lateral_cuneiform']+[f'metatarsal_{i}' for i in range(1,6)]+[f'phalange_foot_{i}' for i in range(1,6)]
KN=json.load(open(D+'ct-knee.json'))
def tris(P):   # unique verts + faces from a triangle soup
    q=np.round(P*1e6).astype(np.int64); u,inv=np.unique(q,axis=0,return_inverse=True); return u/1e6, inv.ravel().reshape(-1,3)
def decimate(P,step):
    return P.reshape(-1,3,3)[::step].reshape(-1,3)
def scene(track,sym):
    keys=[json.loads(k) for k in track['meshKeys']]; idx={(k[2],k[4]):i for i,k in enumerate(keys)}; fr=track['frames'][0]['matrices']
    items=[]
    for s,SS in (('r','RIGHT'),('l','LEFT')):
        src='r' if sym else s; flip=(sym and s=='l')
        def loc(P): return flip_winding(P*[1,1,-1]) if flip else P
        for b,body in (('tibia','tibia_'+s),('fibula','tibia_'+s),('talus','talus_'+s),('calcaneus','calcn_'+s)):
            Pl=loc(np.load(D+f'{b}_{src}.npy').astype(float)); Mw=M(fr[idx[(body,f'{b.upper()}_{SS}.stl')]])
            V,F=tris(tf(Mw,Pl)); items.append((b,V,F,None))
        Mc=M(fr[idx[('calcn_'+s,f'CALCANEUS_{SS}.stl')]])
        for b in FOOT:
            Pl=loc(np.load(D+f'foot/{b}_{src}.npy').astype(float)); V,F=tris(tf(Mc,Pl)); items.append(('foot',V,F,None))
        restF=M(HIP['sides'][src]['meshes']['femur']['restToWorld']); FW=np.load(D+f'vhm/femur_{"right" if src=="r" else "left"}_world.npy').astype(float)
        Pl=loc(decimate((FW-restF[:3,3])@restF[:3,:3],2)); V,F=tris(tf(M(fr[idx[('femur_'+s,None)]]),Pl)); items.append(('femur',V,F,None))
        restPa=M(KN['sides'][src]['meshes']['patella']['restToWorld']); PW=np.load(D+f'vhm/patella_{"right" if src=="r" else "left"}_world.npy').astype(float)
        Pl=loc((PW-restPa[:3,3])@restPa[:3,:3]); V,F=tris(tf(M(fr[idx[('patella_'+s,f'PATELLA_{SS}.stl')]]),Pl)); items.append(('patella',V,F,None))
    restP=M(HIP['sides']['r']['meshes']['pelvis']['restToWorld']); Wp=M(fr[idx[('pelvis','HIP_RIGHT.stl')]])@np.linalg.inv(restP)
    for f,c in (('hip_right_world','pelvis'),('hip_left_world','pelvis'),('sacrum_world','sacrum')):
        V,F=tris(tf(Wp,decimate(np.load(D+f'vhm/{f}.npy').astype(float),2))); items.append((c,V,F,None))
    return items
if __name__=='__main__':
    don=json.load(open(D+'axial-track.json')); sym=json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','data_sym','axial-track.json')))
    front=np.vstack([[0,0,-1.],[0,1.,0],[1.,0,0]])
    lim=((-260,260),(-990,80))
    fig,axs=plt.subplots(1,2,figsize=(12,11),dpi=100)
    render(axs[0],scene(don,False),front,lim,'Донор: исходная модель')
    render(axs[1],scene(sym,True),front,lim,'Симметричная модель: левая нога = отражённая правая')
    for a_ in axs: a_.axvline(0,color='0.75',lw=0.6,ls='--')
    fig.suptitle('Стойка, вид спереди (правая сторона тела — слева на рисунке). Таз и крестец донора без изменений',fontsize=12)
    plt.tight_layout(rect=[0,0,1,0.96]); plt.savefig('figures/symmetric-front.png',facecolor='white'); print('ok')
