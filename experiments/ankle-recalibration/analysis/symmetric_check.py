"""Mirror-equivariance and closed-chain check on data_sym (left leg = reflected right leg).
Writes results/symmetric-chain.json. Expectation: left limits equal right limits; lateral quantities change sign."""
import os,sys,json
HERE=os.path.dirname(os.path.abspath(__file__)); ROOT=os.path.join(HERE,'..')
os.environ['ANKLE_DATA']=os.path.join(ROOT,'data_sym')
sys.path.insert(0,HERE)
import numpy as np, common
from symmetric import REF
Rr=REF[:3,:3]; mirror_pt=lambda p:(REF@np.r_[p,1])[:3]; mirror_ax=lambda a:-(Rr@np.asarray(a))
os.makedirs(os.path.join(ROOT,'results_sym'),exist_ok=True); os.chdir(ROOT)
H=json.load(open('results/tcn_search_r.json'))
import final, chain3
from fitaxis import trochlea_points, fit_cylinder, unit
from fast import Faster
_build=final.build
def build(s):
    if s=='r': return _build('r')
    Jr,ax,c,R,rms=_build('r'); return Faster('l'),mirror_ax(ax),mirror_pt(c),R,rms
final.build=build
import stance; stance.build=build
chain3.STJ_CHOICE['l']=mirror_ax(chain3.STJ_CHOICE['r']).tolist()
_ci=chain3.Chain3.__init__
from common import atlas_frame, tf
fits={}
for s in 'rl':
    A0=atlas_frame(s,'ankle',0); P,N,up=trochlea_points(s,A0)
    a0=np.array(common.atlas['sides']['r']['axes']['ankle']['axis']); fits[s]=fit_cylinder(P,a0 if s=='r' else mirror_ax(a0))
out={'trochleaAxisAngleDeg':float(np.degrees(np.arccos(min(1,abs(fits['l'][0]@unit(mirror_ax(fits['r'][0]))))))),
     'trochleaCentreDiffMm':float(np.linalg.norm(fits['l'][1]-mirror_pt(fits['r'][1]))*1000)}
print(out)
from chain4 import standing_with, sweep4
from chain3 import KEYS, limit
from stance import Leg
import chain as chmod
# talar head centre for the mirrored left (chain.Chain reads results/tcn_search_{s}.json)
_orig_load=json.load
def _patched(f,*a,**k):
    name=getattr(f,'name','')
    if name.endswith('tcn_search_l.json'): return dict(head_centre=mirror_pt(np.array(H['head_centre'])).tolist())
    return _orig_load(f,*a,**k)
chmod.json.load=_patched
for s in 'rl':
    L=Leg(s); C0=chain3.Chain3(s); heel=tf(C0.A0[3],L.lm['heel']); chain3.CJ_CHOICE[s]=unit(C0.sc-heel).tolist(); C=chain3.Chain3(s)
    rot0,psi0=standing_with(C,6.0)
    for mm in (0.0,1.0):
        C.mortise_mm=mm; C.rot_standing=rot0; rows=sweep4(C,rot0,6.0,psi0); i=limit(rows,0.0,KEYS); r=rows[i]
        out[f'{s}_mortise{mm}']=dict(standing=dict(rot=rot0,psi=psi0),limit=r)
        print(s,'mortise',mm,'| +%g deg shank fwd %.3f side %.3f STJ %.3f CJ %.3f'%(r['k'],r['shank_fwd'],r['shank_side'],r['phi'],r['psi']),{k:round(r[k],3) for k in KEYS},flush=True)
json.dump(out,open('results/symmetric-chain.json','w'),indent=1)
