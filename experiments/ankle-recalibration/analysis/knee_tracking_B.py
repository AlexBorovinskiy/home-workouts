"""Producer-side knee tracking diagnostic on B (Trainer #8100920818). Reads results/squat_frames_glideBs3par.json and donor
reference meshes (data_sym, local only). Foot axis = most posterior calcaneus vertex -> centroid of anterior 10% of MT2 vertices,
horizontal plane (+X anterior, +Z right). Knee = producer knee_centre_right (CT knee fit), not an anatomically registered landmark.
Prints only aggregates."""
import json,sys,numpy as np
B=json.load(open('results/squat_frames_glideBs3par.json'));F=B['frames']
def M(f,b):return np.array(f['bones_right'][b],float).reshape(4,4).T
def tf(Mx,P):return P@Mx[:3,:3].T+Mx[:3,3]
D='data_sym/foot/';cal=np.load(D+'calcaneus_r.npy').reshape(-1,3);mt2=np.load(D+'metatarsal_2_r.npy').reshape(-1,3)
tib=np.load('data_sym/tibia_r.npy').reshape(-1,3)[::20];c=tib.mean(0);u=np.linalg.svd(tib-c,full_matrices=False)[2][0];u=u if u[1]>0 else -u
ib=int(np.argmax([f['pelvis_drop_mm'] for f in F]))
for i in sorted(set([0,100,200,ib])):
    f=F[i];C=tf(M(f,'calcaneus'),cal);T=tf(M(f,'forefoot'),mt2);heel=C[np.argmin(C[:,0])];head=T[T[:,0]>np.percentile(T[:,0],90)].mean(0)
    a=(head-heel)[[0,2]];a/=np.linalg.norm(a);n=np.array([-a[1],a[0]])
    k=np.array(f['knee_centre_right'])[[0,2]];off=(k-heel[[0,2]])@n;w=M(f,'tibia')[:3,:3]@u
    print('key %3d t %.3f drop %6.1f knee_flex %6.1f | knee lateral of foot axis %6.1f mm | foot axis %5.1f deg | tibia tilt %5.1f dir %5.1f deg'%(i,f['t'],f['pelvis_drop_mm'],f['joints']['knee_flex_deg'],off*1000,np.degrees(np.arctan2(a[1],a[0])),np.degrees(np.arccos(w[1])),np.degrees(np.arctan2(w[2],w[0]))))
k0=np.array(F[0]['knee_centre_right']);kb=np.array(F[ib]['knee_centre_right']);d=kb-k0
print('knee path standing->bottom: horizontal direction %.1f deg lateral, lateral %.1f mm; hip_z %.1f mm; knee_z %.1f -> %.1f mm'%(np.degrees(np.arctan2(d[2],d[0])),d[2]*1000,F[ib]['pelvis']['hip_centre_right'][2]*1000,k0[2]*1000,kb[2]*1000))
