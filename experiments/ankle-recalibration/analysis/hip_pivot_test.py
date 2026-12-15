# PHYSICS-08: femur-pelvis signed gap with the pelvis rotated about hip_centre_right vs about the fitted femoral-head centre (results/hip_centres_stance_glideBs3.json; fit: iterative sphere on vertices with normals within acos 0.97 of radial, +/-1.5 mm shell). Usage: python3 analysis/hip_pivot_test.py <frame indices>
import os,sys,json,numpy as np
sys.path.insert(0,'analysis'); os.environ.setdefault('ANKLE_DATA','data_sym')
import lumbopelvic as LP, squat_sym as Q
from scipy.spatial import cKDTree
c=LP._ct(); F=json.load(open('results/squat_frames_glideBs3.json'))['frames']; L=json.load(open('results/lumbopelvic_glideBs3.json'))['rows']['candidate']
H=json.load(open('results/hip_centres_stance_glideBs3.json')); M0=np.array(F[0]['bones_right']['femur']).reshape(4,4).T
hl=np.linalg.inv(M0)@np.r_[H['head_centre'],1]
P0=c['PEL0'].reshape(-1,3)-Q.H0+np.array(F[0]['pelvis']['hip_centre_right']); hc0=np.array(H['head_centre']); Hw0=np.array(F[0]['pelvis']['hip_centre_right'])
def gapat(j,pivot):
    f=F[j]; pel=L[j]['pelvis_pitch_deg']; Hw=np.array(f['pelvis']['hip_centre_right']); Mf=np.array(f['bones_right']['femur']).reshape(4,4).T
    hc=(Mf@hl)[:3]; a=np.radians(-pel); R=np.array([[np.cos(a),-np.sin(a),0],[np.sin(a),np.cos(a),0],[0,0,1]])
    pv=(P0-Hw0)@R.T+Hw if pivot=='hip' else (P0-hc0)@R.T+hc
    fem=c['FR'].reshape(-1,3)@Mf[:3,:3].T+Mf[:3,3]
    A=c['unique_surface'](fem.reshape(c['FR'].shape)); B=c['unique_surface'](pv.reshape(c['PEL0'].shape))
    def near(X,Y,rr=0.015):
        k=cKDTree(Y[0]).query(X[0],distance_upper_bound=rr)[0]<rr; return (X[0][k],X[1][k])
    return float(c['sgap'](near(A,B),near(B,A))[0])
for j in [int(x) for x in sys.argv[1:]]:
    print('t %.3f pel %.2f hip %.3f head %.3f'%(F[j]['t'],L[j]['pelvis_pitch_deg'],gapat(j,'hip'),gapat(j,'head')),flush=True)
