"""v4f diagnostic: transverse alignment of foot, ankle axis and knee axis in the donor CT pose and in standing,
plus the closed-chain sensitivity of the knee to each foot joint (signs). Writes results/foot_alignment.json."""
import sys,os,json; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import numpy as np, chain3
from chain4 import *
from stance import Leg
def ang_tr(a,b,up):
    p=lambda v:(v-(v@up)*up)/np.linalg.norm(v-(v@up)*up); a,b=p(a),p(b)
    d=float(np.degrees(np.arctan2(np.cross(a,b)@up,a@b)))
    return d-180 if d>90 else d+180 if d<-90 else d     # axes are lines: fold to (-90, 90]
out={}
for s in 'rl':
    L=Leg(s); C0=chain3.Chain3(s); chain3.CJ_CHOICE[s]=unit(C0.sc-tf(C0.A0[3],L.lm['heel'])).tolist(); C=chain3.Chain3(s)
    A=C.A0; ax=L.ax; ka=unit(np.array(json.load(open(D+'ct-knee.json'))['sides'][s]['axis']))
    heel=tf(A[3],L.lm['heel']); m=(tf(A[3],L.lm['mt1'])+tf(A[3],L.lm['mt5']))/2
    up=unit(tf(A[0],np.zeros(3))-tf(A[0],np.array([0,-0.4,0]))); ftr=unit(np.cross(m-heel,up))
    rot0,psi0=standing_with(C,6.0); Tt,Ta,Tc,W=C.world3(rot0,6.0,psi0); k0=tf(Tt,C.prox)
    def dk(rot,phi,psi): Tq=C.world3(rot,phi,psi)[0]; d=(tf(Tq,C.prox)-k0)*1000; return dict(fwd=float(d@C.fwd),lat=float(d@C.lat))
    out[s]=dict(donor_ct=dict(foot_transverse_vs_ankle_axis=ang_tr(ftr,ax,up),knee_vs_ankle_axis=ang_tr(ka,ax,up),foot_transverse_vs_knee=ang_tr(ftr,ka,up)),
        standing=dict(foot_transverse_vs_ankle_axis=ang_tr(C.lat,W[:3,:3]@ax,np.array([0,1.0,0]))),
        knee_shift_mm_per_5deg=dict(talocrural_DF=dk(rot0+5,6,psi0),subtalar_plus=dk(rot0,11,psi0),midtarsal_plus=dk(rot0,6,psi0+5)),
        note='subtalar +phi = calcaneal eversion/pronation relative to the talus (open chain); in the planted chain the calcaneus is fixed, so +phi tilts the leg laterally. Heel roll is carried by the midtarsal parameter (axis through the heel contact).')
    print(s,json.dumps(out[s]))
json.dump(out,open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','results','foot_alignment.json'),'w'),indent=1)
