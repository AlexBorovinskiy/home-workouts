"""Private comparison sheet: B vs deep control vs deep knee-axis variant(s), front and top views at matched phases.
Usage: ANKLE_DATA=$PWD/data_sym python3 analysis/render_kneeaxis_compare.py OUT.png LABEL1=track1.json LABEL2=track2.json ...
Donor geometry -> image stays private (owner channel only)."""
import os,sys,json
HERE=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,HERE); ROOT=os.path.join(HERE,'..')
os.environ.setdefault('ANKLE_DATA',os.path.join(ROOT,'data_sym'))
import numpy as np
import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
from common import mesh
VHM=os.path.join(ROOT,'data','vhm')
local=dict(tibia=mesh('tibia','r').reshape(-1,3),fibula=mesh('fibula','r').reshape(-1,3),talus=mesh('talus','r').reshape(-1,3),calcaneus=mesh('calcaneus','r').reshape(-1,3),
           femur=np.load(os.path.join(VHM,'femur_right_world.npy')).astype(float),patella=np.load(os.path.join(VHM,'patella_right_world.npy')).astype(float))
local['forefoot']=np.vstack([mesh(n,'r').reshape(-1,3) for n in ('navicular','cuboid','medial_cuneiform','intermediate_cuneiform','lateral_cuneiform','metatarsal_1','metatarsal_2','metatarsal_3','metatarsal_4','metatarsal_5')])
for k in local: local[k]=local[k][::max(1,len(local[k])//2000)]
col=dict(femur='#4c6a92',patella='#c0392b',tibia='#6a8f5b',fibula='#8fb07e',talus='#b8860b',calcaneus='#a0522d',forefoot='#7f6a4f')
OUT=sys.argv[1]; tracks=[a.split('=',1) for a in sys.argv[2:]]
PH=[('стойка',0.0),('спуск 1,0 с',1.0),('низ 2,0 с',2.0),('подъём 3,4 с',3.4)]
S=np.diag([1,1,-1.0])
fig,ax=plt.subplots(2*len(tracks),len(PH),figsize=(4*len(PH),4.2*2*len(tracks)))
for r,(lab,path) in enumerate(tracks):
    fr=json.load(open(path))['frames']; t=np.array([f['t'] for f in fr])
    for j,(pn,T) in enumerate(PH):
        f=fr[int(np.argmin(abs(t-T)))]
        for side in ('bones_right','bones_left'):
            for b,m in f[side].items():
                M=np.array(m).reshape(4,4).T; P=local[b]@(S.T if side=='bones_left' else np.eye(3)); W=P@M[:3,:3].T+M[:3,3]
                ax[2*r,j].scatter(W[:,2],W[:,1],s=0.25,c=col[b],alpha=0.5)       # front: Z right, Y up
                ax[2*r+1,j].scatter(W[:,2],W[:,0],s=0.25,c=col[b],alpha=0.5)     # top: Z right, X anterior
        kv=f.get('knee_axis_variant',{})
        ax[2*r,j].set_title(f'{lab} | {pn}\nопускание {f["pelvis_drop_mm"]:.0f} мм'+(f' | θ {kv["theta_deg"]:.1f}°' if kv else ''),fontsize=9)
        ax[2*r+1,j].set_title('сверху (вперёд ↑)',fontsize=8)
        for a in (ax[2*r,j],ax[2*r+1,j]): a.set_aspect('equal'); a.set_xticks([]); a.set_yticks([])
plt.tight_layout(); plt.savefig(OUT,dpi=90); print('saved',OUT)
