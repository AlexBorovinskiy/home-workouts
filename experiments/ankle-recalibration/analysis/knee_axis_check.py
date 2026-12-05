"""v4d checks.
(1) Rig knee hinge axis vs an independent geometric-centre axis (GCA): spheres fitted to the posterior-distal
    surfaces of the medial and lateral femoral condyles (VHM right femur, reference frame); GCA = line through centres.
(2) Transverse-plane orientation of the knee axis, the talocrural axis (claude v1 profile) and the foot
    transverse axis (perpendicular to heel -> MT1/MT5 midpoint) in the symmetric-model standing pose.
Writes results/knee_axis_check.json."""
import os,sys,json
HERE=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,HERE); ROOT=os.path.join(HERE,'..')
os.environ.setdefault('ANKLE_DATA',os.path.join(ROOT,'data_sym'))
import squat_sym as Q
from squat_sym import *
from scipy.optimize import least_squares
FR=np.load(os.path.join(ROOT,'data','vhm','femur_right_world.npy')).astype(float)
V=np.unique(np.round(FR*1e6).astype(np.int64),axis=0)/1e6
fax=unit(hc-kc); near=V[np.linalg.norm(V-kc,axis=1)<0.045]
def sph(P):
    r=lambda x: np.linalg.norm(P-x[:3],axis=1)-x[3]
    x=least_squares(r,np.r_[P.mean(0),0.02],loss='soft_l1',f_scale=0.001).x
    for _ in range(3):
        e=np.abs(r(x)); P=P[e<np.percentile(e,80)]; x=least_squares(r,x,loss='soft_l1',f_scale=0.001).x
    return x,len(P),float(np.sqrt(np.mean(r(x)**2))*1000)
cond={}
for name,sel in (('lateral',near[:,2]>kc[2]+0.008),('medial',near[:,2]<kc[2]-0.008)):
    P=near[sel]; q=P[(P[:,0]<kc[0]+0.005)&(P[:,1]<kc[1]+0.02)]
    d=np.linalg.norm(q-q.mean(0),axis=1); q=q[d>np.percentile(d,40)]
    x,n,rms=sph(q); cond[name]=dict(centre=x[:3].tolist(),radius_mm=float(x[3]*1000),points=n,rms_mm=rms)
gca=unit(np.array(cond['lateral']['centre'])-np.array(cond['medial']['centre']))
ang=lambda a,b: float(np.degrees(np.arccos(min(1,abs(a@b)))))
C,rot0,psi0=setup(); Tt,Ta,Tc,W=C.world3(21.3,5.99,9.38)
tax=W[:3,:3]@np.array(json.load(open(os.path.join(ROOT,'module','profile.json')))['r']['axis']); kax=W[:3,:3]@ka; gw=W[:3,:3]@gca
rax=W[:3,:3]@np.array(json.load(open(os.path.join(ROOT,'results','final.json')))['r']['rig_axis'])
def yaw(v): v=np.array(v,float); v[1]=0; v=v*np.sign(v[2]); return float(np.degrees(np.arctan2(v[0],v[2])))
out=dict(condyles=cond,gca=gca.tolist(),gca_vs_rig_axis_deg=ang(gca,ka),
    gca_mid_minus_rig_centre_mm=((np.array(cond['lateral']['centre'])+np.array(cond['medial']['centre']))/2-kc).tolist(),
    rig_axis_to_femoral_mech_axis_deg=float(np.degrees(np.arccos(abs(ka@fax)))),gca_to_femoral_mech_axis_deg=float(np.degrees(np.arccos(abs(gca@fax)))),
    transverse_yaw_deg=dict(note='angle of the axis from +Z (lateral) toward +X (anterior) in the horizontal plane; negative = lateral end posterior (external rotation)',
        foot_transverse=yaw(C.lat),knee_rig=yaw(kax),knee_gca=yaw(gw),talocrural_claude=yaw(tax),talocrural_rig=yaw(rax)),
)
t=out['transverse_yaw_deg']; out['talocrural_minus_knee_deg']=t['talocrural_claude']-t['knee_rig']; out['talocrural_minus_foot_deg']=t['talocrural_claude']-t['foot_transverse']
json.dump(out,open(os.path.join(ROOT,'results','knee_axis_check.json'),'w'),indent=1)
print(json.dumps({k:v for k,v in out.items() if k!='condyles'},indent=1))
