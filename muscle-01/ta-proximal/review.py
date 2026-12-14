"""Review-only face selectors on the immutable right tibia."""
import argparse, base64, hashlib, io, json, subprocess, zipfile
from pathlib import Path
import numpy as np

BASE='af08353e9637fe28960a8a49901f4639961afc4b'
SEED='25d606738983719e36ea29a78a4bb028cf16dab1'
BLOB='549b20319684e2c0ab9896b0785566f40f0e5c22'
HASH='cd6de060469c62fd8e71b2f5a04a543f43a6f2bb9a2c3af929a96e0d2bee2d4d'
HERE=Path(__file__).resolve().parent

def git(*args):
    return subprocess.check_output(['git',*args],cwd=HERE)

def verify(raw,R):
    if hashlib.sha256(raw).hexdigest()!=HASH:
        raise ValueError('hash')
    if not np.array_equal(R,expected):
        raise ValueError('axis')

if not __debug__:
    raise RuntimeError('Assertions required')
cli=argparse.ArgumentParser(description=__doc__)
cli.add_argument('--write',action='store_true')
cli.add_argument('--face',type=int,help='inspect triangle locally in metres')
args=cli.parse_args()
for ref in (BASE,SEED):
    assert git('rev-parse',ref+':muscle-01/bindings/right.json').decode().strip()==BLOB
inv=json.loads(git('cat-file','blob',BLOB))
b=inv['bones']['tibia']
assert (b['mesh'],b['side'],b['body'],b['rigBody'],b['rigidProxy'])==('TIBIA_RIGHT.stl','R','tibia','tibia_r',False)
assert inv['units']=='m' and inv['layout']=='column-major 4x4, column vectors'
binding=inv['bodies']['tibia']
M=np.array(binding['localToStanding']).reshape(4,4).T
np.testing.assert_allclose(np.array(binding['standingToLocal']).reshape(4,4).T@M,np.eye(4),atol=1e-12)
frame=json.loads(git("show",inv["refs"]["trajectory"]+":experiments/ankle-recalibration/results/squat_frames_tripod_sup.json"))["frames"][0]
assert frame["bones_right"]["tibia"]==binding["localToStanding"]
expected=M[:3,:3]
assert np.linalg.det(expected)>.999999
atlas=inv['refs']['atlas']
assert b'Creative Commons Attribution 4.0' in git('show',atlas+':CT-SOURCE.txt')
archive=git('show',atlas+':ct-ankle-atlas.zip')
assert hashlib.sha256(archive).hexdigest()=='f14ab3a97cd7adf035d8177727397bee6e1907ad86f68e03a3699db92f3fd2ba'
with zipfile.ZipFile(io.BytesIO(archive)) as z:
    html=z.read('ct-ankle-atlas.html').decode()
meshes=json.loads(html.split('id="atlas-data">')[1].split('</script>')[0])['sides']['r']['meshes']
mesh=next(m for m in meshes if m['id']==b['mesh'])
assert HASH==mesh['positionsSha256']==b['positionsF32LESha256']
raw=base64.b64decode(mesh['positionsF32LE'])
verify(raw,expected)
x=np.frombuffer(raw,'<f4').reshape(-1,3)
assert len(x)==b['vertices']==459408 and np.isfinite(x).all()
buf=io.BytesIO()
np.save(buf,x)
assert hashlib.sha256(buf.getvalue()).hexdigest()==b['npySha256']
for data,R,kind in [(raw[:-1],expected,'hash'),(raw,expected@np.diag([-1,1,-1]),'axis')]:
    try:
        verify(data,R)
    except ValueError as exc:
        assert str(exc)==kind
        print('Rejected',kind)
    else:
        raise AssertionError(kind)

tri=x.astype(float).reshape(-1,3,3)
world=tri@expected.T
p=world.mean(1)
normal=np.cross(world[:,1]-world[:,0],world[:,2]-world[:,0])
normal/=np.maximum(np.linalg.norm(normal,axis=1,keepdims=True),1e-18)
up=np.linalg.eigh(np.cov(p.T))[1][:,-1]
up*=np.sign(up[1])
lat=np.cross([1.,0.,0.],up)
lat/=np.linalg.norm(lat)
front=np.cross(up,lat)
assert up[1]>.9 and lat[2]>.9 and front[0]>.9
depth=(p@up).max()-p@up
length=depth.max()
a,l=p@front,p@lat
na,nl,nu=normal@front,normal@lat,normal@up
assert np.mean(np.sum(normal*(p-p.mean(0)),axis=1))>0
prox=depth<.035
condyle=prox&(depth>.013)&(l>np.median(l[prox])+.010)&(a>np.median(a[prox]))&(nl>.5)&(abs(nu)<.3)
rim=prox&(depth<.012)&(nu>.85)
dist=depth>length-.035
tip=np.flatnonzero(dist&(l<np.median(l[dist])))
tip=int(tip[depth[tip].argmax()])
assert depth[tip]>length-.002

# Independent search tracks by section. No curve interpolation or origin limit.
tracks=[]
cortex=[]
for mm in range(60,int(length*1000)-65,5):
    ids=np.flatnonzero((depth>=mm/1000)&(depth<(mm+5)/1000))
    assert len(ids)>10
    mid_a,mid_l=np.median(a[ids]),np.median(l[ids])
    sector=(a[ids]>mid_a)&(l[ids]>mid_l)&(na[ids]>.15)&(nl[ids]>.15)
    cortex.extend(ids[sector].tolist())
    tracks.append(dict(section_mm=mm,anterior=int(ids[a[ids].argmax()]),
                       lateral=int(ids[l[ids].argmax()])))
masks={'R.TIB.lateralWall':np.flatnonzero(condyle).tolist(),
       'R.TIB.superiorExclude':np.flatnonzero(rim).tolist(),
       'R.TIB.anteriorLateralSector':cortex}
assert all(masks.values()) and not set(masks['R.TIB.lateralWall']).intersection(masks['R.TIB.superiorExclude'])
result=dict(status='REVIEW ONLY',registration='BLOCKED',bindings=BLOB,positionsSHA256=HASH,
            frame='tibia_r local m',faceIds=masks,medialDistalExtreme=tip,sections=tracks,
            anteriorOriginLimit=None,posteriorOriginLimit=None,kneeJointLine=None,
            interosseousMembrane=None,distalCorridor=None,talarNeck=None)
file=HERE/'candidates.json'
if args.write:
    file.write_text(json.dumps(result,separators=(',',':'))+'\n')
assert json.loads(file.read_text())==result
print({k:len(v) for k,v in masks.items()},'sections',len(tracks),'tip candidate',tip)
if args.face is not None:
    if not 0<=args.face<len(tri):
        cli.error('face outside original triangle order')
    print('Local triangle vertices (m), private review only',tri[args.face])
