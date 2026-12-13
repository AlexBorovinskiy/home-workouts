from build import *
from geometry import read
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation
# Reuse just the pinned edge/triangle test, without initializing Claude's solver.
code=blob(LOWER,'experiments/ankle-recalibration/analysis/tri_crossing.py').decode()
MARGIN=.0005
exec(code[code.index('def seg_tri'):code.index('mat = lambda')])
d,g=read(sys.argv[1])
trace=json.load(open(sys.argv[2]))
legs=source('squat_frames_glideB')['frames']
assert len(legs)==329 and all(r['direction']==f['phase'] for r,f in zip(legs,d['frames']))
def contact(matrices):
    def tri(i):
        m=np.array(matrices[i]).reshape(4,4).T
        return (g[i]@m[:3,:3].T+m[:3,3]).reshape(-1,3,3)
    result={}
    for i in (0,1):
        hits,total,_,parallel=crossing(tri(2),tri(i))
        result[d['meshes'][i]['geometry']]=[hits,total,parallel]
    return result
controls={}
for p in source('boundary_poses_tripod_sup')['poses']:
    if p['k_deg'] in (25.75,26):
        controls[str(p['k_deg'])]=contact([p['bones_world_colmajor'][n] for n in ('tibia','fibula','talus')])
print(controls,flush=True)
out=[]
for s in trace:
    if not s['probe']:continue
    t=s['t']
    i=np.searchsorted([r['t'] for r in legs],t,side='right')-1
    a,b=d['frames'][i:i+2]
    u=(t-a['t'])/(b['t']-a['t'])
    assert abs(s['depthMm']-((1-u)*a['pelvisDropMm']+u*b['pelvisDropMm']))<1e-8
    A,B,C=[np.array(r['matrices']).reshape(-1,4,4).transpose(0,2,1) for r in (a,b,s)]
    err=np.max(abs(C[:,:3,3]-((1-u)*A[:,:3,3]+u*B[:,:3,3])))
    assert err<1e-10
    if u==0: assert np.max(abs(A-C))<1e-10
    rot=[Rotation.from_matrix(m[:42,:3,:3]) for m in (A,B,C)]
    delta=(rot[0].inv()*rot[1]).as_rotvec()
    angleErr=np.max(abs((rot[0].inv()*rot[2]).as_rotvec()-u*delta))
    assert angleErr<1e-7
    k=legs[i]['joints']['talocrural_rot_deg']-22.64067272628008
    out.append(dict(t=t,left=int(i),alpha=u,leftSolverK=k,leftDisplayK=k-.25,depth=s['depthMm'],translationErrorM=err,rotationErrorRad=angleErr,right=contact(s['matrices'])))
    print(t,out[-1]['right'],flush=True)
support={}
for n,m in source('plantar_gaps_squat_frames_glideB')['morphologies'].items():
    assert m['floor_y_m']==d['floorY']
    assert len(m['rows'])==329 and all(r['t']==f['t'] and r['pelvis_drop_mm']==f['pelvisDropMm'] for r,f in zip(m['rows'],d['frames']))
    gaps=np.array([list(r['gap_mm'].values()) for r in m['rows']])
    support[n]=dict(minMm=gaps.min(),maxMm=gaps.max(),allSixFrames=int(((-.02<=gaps)&(gaps<=5)).all(axis=1).sum()))
def rate(i):
    a,b=legs[i:i+2]
    return dict(start=a['t'],end=b['t'],depthMmSec=(b['pelvis_drop_mm']-a['pelvis_drop_mm'])/(b['t']-a['t']),kneeDegSec=(b['joints']['knee_flex_deg']-a['joints']['knee_flex_deg'])/(b['t']-a['t']))
report=dict(pipeline='9936071bef94ae6cfff5a3120ed484ea755d8079',lower=LOWER,upper=UPPER,lowerBlob='8359dfa070fdf9c068b50ee1ee4e4c1908fe7d41',solverK='rot - 22.64067272628008',displayedK='solverK - 0.25',floorY=d['floorY'],supportRecount=support,intervals=[rate(i) for i in (131,132,195,196)],crossingColumns=['hits','tested','parallel'],controlsA=controls,samplesB=out)
Path('c07/audit.json').write_text(json.dumps(report,indent=2)+'\n')
assert len(out)==24
assert [controls[k]['fibula'][0] for k in ('25.75','26.0')]==[0,8]
assert all(not pair[0] for r in out for pair in r['right'].values())
assert support['nominal']['allSixFrames']==329
assert [r['left'] for r in out if r['leftSolverK']==26 and r['alpha']==0]==[103,225]
bytime={r['t']:r for r in trace}
assert bytime[0]['matrices']==bytime[4.5]['matrices']
assert all(bytime[n/20]['matrices']==bytime[2]['matrices'] for n in range(40,51))
assert bytime[2.55]['depthMm']<bytime[2]['depthMm']
