"""Build data_sym/: a complete input set where the left leg is the reflected right leg (pelvic plane,
placed at the donor left hip centre). Right-side inputs are unchanged. Local buffers of left bones are
S*p_right (S = diag(1,1,-1)) with reversed winding; poses are REFL*M_right*S (proper rotations)."""
import sys,os,json,shutil;sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from symmetric import *
OUT=sys.argv[1] if len(sys.argv)>1 else os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','data_sym')
os.makedirs(OUT+'/foot',exist_ok=True)
S4=np.diag([1.,1.,-1.,1.])
MODE=os.environ.get('SYM_MODE','pure')
XR=REF if MODE=='pure' else REFL
def mpose(M): return XR@M@S4
def mloc(P): return flip_winding(P*np.array([1,1,-1.]))
cm=lambda M:[float(x) for x in M.T.reshape(-1)]
# meshes
for b in ['tibia','fibula','talus','calcaneus']:
    np.save(f'{OUT}/{b}_r.npy',np.load(D+f'{b}_r.npy')); np.save(f'{OUT}/{b}_l.npy',mloc(np.load(D+f'{b}_r.npy').astype(float)).astype('<f4'))
for f in os.listdir(D+'foot'):
    if f.endswith('_r.npy'):
        P=np.load(D+'foot/'+f); np.save(f'{OUT}/foot/'+f,P); np.save(f'{OUT}/foot/'+f.replace('_r.npy','_l.npy'),mloc(P.astype(float)).astype('<f4'))
shutil.copy(D+'foot/manifest.json',OUT+'/foot/manifest.json')
# atlas: left frames = mirrored right frames (same angle values), axes mirrored
a=json.load(open(D+'atlas-data.json')); R=a['sides']['r']; Lside=json.loads(json.dumps(R))
for j in ('ankle','subtalar'):
    for fr in Lside['motions'][j]['frames']:
        fr['matrices']=[cm(mpose(M(x))) for x in fr['matrices']]
    ax=a['sides']['r']['axes'][j]; Lside['axes'][j]={'pivotM':tf(XR,np.array(ax['pivotM'])).tolist(),'axis':(-(XR[:3,:3]@np.array(ax['axis']))).tolist()}
for m in Lside['meshes']: m['id']=m['id'].replace('RIGHT','LEFT'); m.pop('positionsF32LE',None)
a['sides']['l']=Lside; a['standing']['ankleDeg']['l']=a['standing']['ankleDeg']['r']; a['standing']['reserveDeg']['l']=a['standing']['reserveDeg']['r']
for m in a['sides']['r']['meshes']: m.pop('positionsF32LE',None)
json.dump(a,open(f'{OUT}/atlas-data.json','w'))
# axial standing track: replace left leg matrices by mirrored right ones
t=json.load(open(D+'axial-track.json')); keys=[json.loads(k) for k in t['meshKeys']]
idx={(k[2],k[4]):i for i,k in enumerate(keys)}
for i,k in enumerate(keys):
    if k[0] in ('CTLower','CTFemur') and k[2].endswith('_l'):
        rk=(k[2][:-2]+'_r',(k[4] or '').replace('LEFT','RIGHT') or None)
        j=idx[rk]
        for fr in t['frames']: fr['matrices'][i]=cm(mpose(M(fr['matrices'][j])))
if os.environ.get('SYM_FRAME','1')=='1':
    from symmetric import TSYM
    ref_i=idx[('calcn_r','CALCANEUS_RIGHT.stl')]
    pl=json.load(open(D+'plantar.json')); heel=[r for r in pl['regions'] if r['id']=='r-heel'][0]
    hb=tf(M(t['frames'][0]['matrices'][ref_i]),np.array(heel['centerLocalM']))
    ha=tf(TSYM@M(t['frames'][0]['matrices'][ref_i]),np.array(heel['centerLocalM']))
    Tz=np.eye(4); Tz[1,3]=hb[1]-ha[1]; G=Tz@TSYM
    for fr in t['frames']:
        fr['matrices']=[cm(G@M(m)) for m in fr['matrices']]
    t['symmetricFrame']=dict(transform=cm(G),note='TSYM (pelvic plane -> z=0) plus vertical shift keeping the right heel landmark height')
json.dump(t,open(f'{OUT}/axial-track.json','w'))
# plantar regions: left = mirrored right
p=json.load(open(D+'plantar.json'))
right=[r for r in p['regions'] if r['side']=='r']; newL=[]
for r in right:
    q=json.loads(json.dumps(r)); q['id']=q['id'].replace('r-','l-',1); q['side']='l'
    q['meshFile']=q['meshFile'].replace('RIGHT','LEFT'); q['bone']=q['bone'].replace('_r"','_l"').replace('"R"','"L"').replace('RIGHT','LEFT')
    q['centerLocalM']=(np.array(r['centerLocalM'])*[1,1,-1]).tolist(); q['normal']=(np.array(r['normal'])*[1,1,-1]).tolist()
    newL.append(q)
p['regions']=right+newL
json.dump(p,open(f'{OUT}/plantar.json','w'))
for f in ('ct-hip.json','ct-knee.json'):
    if os.path.exists(D+f): shutil.copy(D+f,OUT+'/'+f)
print('built',OUT)
