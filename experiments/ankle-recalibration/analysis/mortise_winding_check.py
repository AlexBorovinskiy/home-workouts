"""Winding-number inside test (generalized winding number, van Oosterom-Strackee) of distal fibula/tibia vertices against the talus
when the leg rotates about the hip->talocrural line with the TALUS FIXED (case A), on B keys 200 and 285. Aggregates only.
Usage: ANKLE_DATA=$PWD/data_sym python3 analysis/mortise_winding_check.py"""
import os,sys
sys.path.insert(0,os.path.abspath('analysis')); sys.argv=['x','results/squat_frames_glideBs3par.json']
src=open('analysis/hip_ankle_rotation_bound.py').read(); exec(compile(src[:src.index('ib = int(')],'bound','exec'))
import numpy as np
from scipy.spatial import cKDTree
from common import mesh
tal_tri=mesh('talus','r').reshape(-1,3,3).astype(float)
def winding(P,T):   # T: (n,3,3) world triangles; generalized winding number (van Oosterom-Strackee)
    w=np.zeros(len(P))
    for s in range(0,len(T),4000):
        A=T[None,s:s+4000,0,:]-P[:,None,:];B=T[None,s:s+4000,1,:]-P[:,None,:];C=T[None,s:s+4000,2,:]-P[:,None,:]
        a=np.linalg.norm(A,axis=2);b=np.linalg.norm(B,axis=2);c=np.linalg.norm(C,axis=2)
        num=np.einsum('ijk,ijk->ij',A,np.cross(B,C))
        den=a*b*c+np.einsum('ijk,ijk->ij',A,B)*c+np.einsum('ijk,ijk->ij',B,C)*a+np.einsum('ijk,ijk->ij',C,A)*b
        w+=2*np.arctan2(num,den).sum(1)
    return w/(4*np.pi)
for key in (200,285):
    f=F[key]; Mt,Mf,Mta=M(f,'tibia'),M(f,'fibula'),M(f,'talus')
    H=np.array(f['pelvis']['hip_centre_right']); K=np.array(f['knee_centre_right']); Ac=tf(Mt@np.linalg.inv(A0[0]),L.c[None])[0]; ax=Ac-H
    s=1.0 if (tf(rot_about(ax,H,0.01),K[None])[0]-K)[2]<0 else -1.0
    Tw=tal_tri@Mta[:3,:3].T+Mta[:3,3]; Tv=Tw.reshape(-1,3); tree=cKDTree(Tv)
    w0=winding(Tv[:10],Tw); 
    for name,Mb,mask in (('fibula',Mf,mf),('tibia',Mt,mt)):
        V=S[name][0][mask]
        for th in (0,1,2,3.5):
            R=rot_about(ax,H,s*np.radians(th)); P=tf(R@Mb,V); d,_=tree.query(P); near=P[d<0.004]
            if len(near)==0: print(key,name,th,'no near'); continue
            wn=winding(near,Tw); ins=wn>0.5; dd=tree.query(near[ins])[0] if ins.any() else np.array([0.])
            print('key %d %s theta %.1f: near %d, inside talus %d, max depth(nearest vertex) %.2f mm'%(key,name,th,len(near),ins.sum(),dd.max()*1000),flush=True)
    print('talus self-check winding on its own vertices (~0.5 expected on surface):',np.round(w0[:3],2))
