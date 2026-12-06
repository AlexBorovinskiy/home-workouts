"""Quick visual check of a frames file (side and front views of selected frames, lower-limb bones incl. patella, both legs).
Usage: python3 analysis/render_frames.py results/squat_frames_v5d_r3.json figures/squat-frames-r3.png"""
import os,sys,json
HERE=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,HERE); ROOT=os.path.join(HERE,'..')
os.environ.setdefault('ANKLE_DATA',os.path.join(ROOT,'data_sym'))
import numpy as np
import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
from common import mesh
F=json.load(open(sys.argv[1])); OUT=sys.argv[2]
VHM=os.path.join(ROOT,'data','vhm')
local=dict(tibia=mesh('tibia','r').reshape(-1,3),fibula=mesh('fibula','r').reshape(-1,3),talus=mesh('talus','r').reshape(-1,3),calcaneus=mesh('calcaneus','r').reshape(-1,3),
           femur=np.load(os.path.join(VHM,'femur_right_world.npy')).astype(float),patella=np.load(os.path.join(VHM,'patella_right_world.npy')).astype(float))
fore=[mesh(n,'r').reshape(-1,3) for n in ('navicular','cuboid','medial_cuneiform','intermediate_cuneiform','lateral_cuneiform','metatarsal_1','metatarsal_2','metatarsal_3','metatarsal_4','metatarsal_5')]
local['forefoot']=np.vstack(fore)
for k in local: local[k]=local[k][::max(1,len(local[k])//2500)]
col=dict(femur='#4c6a92',patella='#c0392b',tibia='#6a8f5b',fibula='#8fb07e',talus='#b8860b',calcaneus='#a0522d',forefoot='#7f6a4f')
fr=F['frames']; n=len(fr)//2+1; pick=[0,n//3,2*n//3,n-1]
fig,ax=plt.subplots(2,4,figsize=(16,9))
S=np.diag([1,1,-1.0])
for j,i in enumerate(pick):
    f=fr[i]
    for side in ('bones_right','bones_left'):
        for b,m in f[side].items():
            M=np.array(m).reshape(4,4).T; P=local[b]
            if side=='bones_left': P=P@S.T
            W=P@M[:3,:3].T+M[:3,3]
            a=0.25 if side=='bones_left' else 0.6
            ax[0,j].scatter(W[:,0],W[:,1],s=0.3,c=col[b],alpha=a if side=='bones_right' else 0.15)
            ax[1,j].scatter(W[:,2],W[:,1],s=0.3,c=col[b],alpha=a)
    ax[0,j].set_title('t=%.2fs drop %.0f mm\nknee %.0f° patella %.0f°'%(f['t'],f['pelvis_drop_mm'],f['joints']['knee_flex_deg'],f['joints'].get('patellar_flexion_deg',0)),fontsize=9)
    for a in ax[:,j]: a.set_aspect('equal'); a.axis('off')
fig.suptitle('Frames check (side: +X right of image = anterior; front: z across). Red = patella',fontsize=10)
fig.tight_layout(); fig.savefig(OUT,dpi=90); print('saved',OUT)
