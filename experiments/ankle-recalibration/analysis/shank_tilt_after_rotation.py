"""Shank inclination in the world frontal (camera front) and sagittal planes before/after the hip-ankle rotation needed to put the
knee centre on the foot axis (case B of hip_ankle_rotation_bound.py), on B. Aggregates only.
Usage (from experiments/ankle-recalibration): ANKLE_DATA=$PWD/data_sym python3 analysis/shank_tilt_after_rotation.py"""
import os,sys
HERE=os.path.abspath('analysis'); sys.path.insert(0,HERE); sys.argv=['x','results/squat_frames_glideBs3par.json']
src=open('analysis/hip_ankle_rotation_bound.py').read(); exec(compile(src[:src.index('ib = int(')],'bound','exec'))
import numpy as np
tibv=np.load(os.path.join(os.environ['ANKLE_DATA'],'tibia_r.npy')).reshape(-1,3)[::20]; c=tibv.mean(0); u=np.linalg.svd(tibv-c,full_matrices=False)[2][0]; u=u if u[1]>0 else -u
for i in (0,100,140,200,285,400,480):
    f=F[i]; Mt=M(f,'tibia'); H=np.array(f['pelvis']['hip_centre_right']); K=np.array(f['knee_centre_right']); Ac=tf(Mt@np.linalg.inv(A0[0]),L.c[None])[0]; ax=Ac-H
    s=1.0 if (tf(rot_about(ax,H,0.01),K[None])[0]-K)[2]<0 else -1.0
    off0=foot_offset(f,K); per=off0-foot_offset(f,tf(rot_about(ax,H,s*np.radians(1)),K[None])[0]); need=max(0.0,off0/per)
    def tilt(R):
        w=R[:3,:3]@Mt[:3,:3]@u; return np.degrees(np.arctan2(w[2],w[1])), np.degrees(np.arctan2(w[0],w[1]))
    t0=tilt(np.eye(4)); t1=tilt(rot_about(ax,H,s*np.radians(need)))
    print('key %3d t %.3f offset %6.1f | need %.1f deg | shank frontal tilt (top lateral +) %5.1f -> %5.1f deg | sagittal %5.1f -> %5.1f'%(i,f['t'],off0,need,t0[0],t1[0],t0[1],t1[1]))
