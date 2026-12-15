"""Verify registered markers independently of the pose builder. Run against the private ZIP."""
import io, math, bisect
from build import *

root=Path(sys.argv[1])
z=zipfile.ZipFile(root/'c07s.zip')
z0=zipfile.ZipFile(io.BytesIO(base.blob(base.BASE,'frontal-chain-c05/squat-r5-frontal-c05.zip')))
assert z.namelist()==z0.namelist()
assert {n for n in z.namelist() if z.read(n)!=z0.read(n)}=={'index.html','replay-data.js','mvp-report.json'}
data=payload(z)
original=payload(z0)
assert original['meshes']==data['meshes']
f=data['frames']
legs=source('squat_frames')
lp=source('lumbopelvic')
arms=[r for r in source('trunk_arms')['rows'] if r['schedule']=='arms_forward_ramp']
l=lp['rows']['candidate']
assert data['floorY']==legs['floor']['y_m']
assert len(f)==len(l)==len(arms)==481
ts=[r['t'] for r in f]
assert [i for i,r in enumerate(f) if 'holdUntil' in r]==[240]
assert ts[240]==2 and f[240]['holdUntil']==2.5
M=np.array([r['matrices'] for r in f])
assert np.array_equal(M,M[::-1]) and all(ts[i]+ts[-1-i]==4.5 for i in range(240))
planted=[]
for i,mesh in enumerate(data['meshes'][:42]):
    side='bones_left' if mesh['mirrorZ'] else 'bones_right'
    name=mesh['geometry']
    if name not in legs['frames'][0][side]:
        assert name in ('navicular','cuboid','medial_cuneiform','intermediate_cuneiform','lateral_cuneiform') or name.startswith(('metatarsal','phalange_foot'))
        name='forefoot'
        planted.append(i)
    assert all(r[side][name]==f[j]['matrices'][i] for j,r in enumerate(legs['frames']))
assert len(planted)==30 and (M[:,planted]==M[0,planted]).all()
for side in ['bones_left','bones_right']:
    assert all(r[side]['forefoot']==legs['frames'][0][side]['forefoot'] for r in legs['frames'])

def points(r,wrong=False):
    xy=np.array(r['S1'])
    out=[xy]
    angle=math.degrees(math.atan2(*lp['params']['geometry']['lumbar_dir0']))+r['pelvis_pitch_deg']
    for weight in [.24,.24,.20,.17,.15]:
        delta=weight*r['lumbar_flex_deg']
        if not wrong:angle+=delta
        xy=xy+.034*np.array([math.sin(math.radians(angle)),math.cos(math.radians(angle))])
        out.append(xy)
        if wrong:angle+=delta
    return np.array(out)

ref=base.source('lumbopelvic_r5')['rows']['control_95_5'][0]
def landmarks(r):
    p=points(r)
    return [(i,r['shoulder']) for i in (42,72)]+[(i,r['hand']) for i in (45,75)]+[(106-j,x) for j in range(5) for x in p[j:j+2]]
def matrix(v):return np.array(v).reshape(4,4).T
local=[(i,np.linalg.solve(matrix(original['frames'][0]['matrices'][i]),np.r_[x,0,1])) for i,x in landmarks(ref)]
def measure(m):return np.array([(matrix(m[i])@v)[:2] for i,v in local])
target=np.array([[x for i,x in landmarks(r)] for r in l])
errors=[]
for i,(a,b,c,d) in enumerate(zip(f,l,arms,legs['frames'],strict=True)):
    assert a['t']==b['t']==c['t']==d['t']
    assert a.get('holdUntil')==b.get('hold_until')==c.get('hold_until')==d.get('hold_until')
    assert a['pelvisDropMm']==b['drop_mm']==c['drop_mm']==d['pelvis_drop_mm']
    assert abs(c['shoulder_flexion_deg']-90*b['drop_mm']/l[240]['drop_mm'])<1e-10
    assert np.linalg.norm(points(b)[-1]-b['L1'])<1e-12
    errors.append(np.linalg.norm(measure(M[i])-target[i],axis=1))
errors=np.array(errors)*1000
assert errors.max()<1e-5
wrong=np.array([[math.dist(a[field][:2],b[field]) for field in ('shoulder','hand')] for a,b in zip(arms,l)])*1000
bad_order=np.array([math.dist(points(r,True)[-1],r['L1']) for r in l])*1000
assert wrong.max()>0 and bad_order.max()>0
report=json.loads(z.read('mvp-report.json'))
report.update(lowerMatrices=481*42,forefootSourceMatrices=962,plantedMeshes=planted,returnPairs=240,exactReturnMeshes=160,
    unchangedViewer=True,unchangedGeometryShards=13,
    maxRegisteredErrorMm=dict(shoulder=errors[:,:2].max(),hand=errors[:,2:4].max(),links=errors[:,4:].max()),
    negativeControlsMm=dict(absoluteTrunkShoulder=wrong[:,0].max(),absoluteTrunkHand=wrong[:,1].max(),advanceBeforeRotation=bad_order.max()))
def velocity(i):
    a,b=f[i:i+2]
    start=a.get('holdUntil',a['t'])
    return dict(key=i,start=start,end=b['t'],mmPerS=(b['pelvisDropMm']-a['pelvisDropMm'])/(b['t']-start),kneeDegPerS=(b['kneeFlexDeg']-a['kneeFlexDeg'])/(b['t']-start))
report['keySecants']=[velocity(i) for i in [114,115,116,117,238,239,240,241,362,363,364,365]]
print(report,flush=True)
def validate(samples):
    rows=[]
    for s in samples:
        t=s['playbackTime']
        i=min(479,bisect.bisect_right(ts,t)-1)
        start=f[i].get('holdUntil',ts[i])
        u=max(0,(t-start)/(ts[i+1]-start))
        m=np.array(s['matrices'])
        assert np.array_equal(m[planted],M[0,planted])
        expected=f[i]['pelvisDropMm']*(1-u)+f[i+1]['pelvisDropMm']*u
        assert abs(s['depthMm']-expected)<1e-8
        dist=1000*np.linalg.norm(measure(m)-((1-u)*target[i]+u*target[i+1]),axis=1)
        if min(u,1-u)<1e-12:assert dist.max()<1e-5
        rows.append(dict(t=t,depthMm=s['depthMm'],left=i,u=u,shoulderMm=dist[:2].max(),handMm=dist[2:4].max(),linksMm=dist[4:].max()))
    return rows
trace=json.loads((root/'trace.json').read_text())
report['traceSamples']=len(validate(trace))
grid=[s for s in trace if s['t']*20==round(s['t']*20)]
assert len(grid)==91 and all(s['matrices']==grid[40]['matrices'] for s in grid[40:51])
report['mirrorMaxElement20Hz']=float(np.max(abs(np.array([s['matrices'] for s in grid])-np.array([s['matrices'] for s in grid[::-1]]))))
print('trace OK',flush=True)
real=json.loads((root/'real.json').read_text())
report['browserProbes']=validate(real)
report['browser']=json.loads((root/'browser.json').read_text())
assert report['browser']['ignoredHoldDepth225']<report['depthMm']
assert report['browser']['zipSha256']==hashlib.sha256((root/'c07s.zip').read_bytes()).hexdigest()
report['markerConvention']='Sagittal virtual registrations on c05 humeri, capitates and lumbar bodies. Probe differences are versus linear LP landmark chords, not anatomical surface errors.'
bytime={s['playbackTime']:s for s in real}
mirror=[np.max(np.abs(np.array(s['matrices'])-np.array(bytime[min(bytime,key=lambda v:abs(v+t-4.5))]['matrices']))) for t,s in bytime.items() if t<=2 and min(abs(v+t-4.5) for v in bytime)<1e-12]
report['browserMirrorPairs']=len(mirror)
report['browserMirrorMaxElement']=max(mirror)
report['browserSecantsMmPerS']=[dict(start=a,end=b,mmPerS=(bytime[b]['depthMm']-bytime[a]['depthMm'])/(b-a)) for a,b in ((1.999,2),(2,2.5),(2.5,2.501))]
report['movieMethod']='CPU rasterization of same meshes at viewer trace poses. Four orthographic views. 20 Hz including endpoint at 4.5 s. No hardware FPS inference.'
report['knownLimit']='Pre-rig hip overlap reported in #7724284879. No mesh change, independent contact test or clinical/release assessment.'
(root/'manifest.json').write_text(json.dumps(report,indent=2)+'\n')
