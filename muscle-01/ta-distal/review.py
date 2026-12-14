"""Reproduce candidate face IDs only. No attachment coordinates."""
import hashlib, io, json, subprocess, sys
from pathlib import Path
import numpy as np
from scipy.spatial import cKDTree

BASE='af08353e9637fe28960a8a49901f4639961afc4b'
DATA='b1b581763ff0e81d5fd57ceab7972d336b751d5d'
HASHES={'medial_cuneiform':'9e391cb53a2d6568114757acd1315fa63e12f411ed9d665b74524434ad98a2c7',
        'metatarsal_1':'b16b8897778515bbdc6977c7509f03481ea81964316d950ba1ceb18ded0daec1'}
def read(ref,path):
    return subprocess.check_output(['git','cat-file','blob',ref+':'+path])

def verify(x,h,R):
    if hashlib.sha256(x.tobytes()).hexdigest()!=h:
        raise ValueError('positions hash')
    if not np.array_equal(R,rotation):
        raise ValueError('standing axis')

if not __debug__:
    raise RuntimeError('Assertions required')
path='muscle-01/bindings/right.json'
assert subprocess.check_output(['git','rev-parse',BASE+':'+path]).strip()==b'549b20319684e2c0ab9896b0785566f40f0e5c22'
inv=json.loads(read(BASE,path))
manifest=json.loads(read(DATA,'manifest.json'))
assert manifest['license']=='CC BY 4.0'
rotation=np.array(inv['bodies']['forefoot']['localToStanding']).reshape(4,4).T[:3,:3]
assert np.linalg.det(rotation)>0.999999 and inv['units']=='m'
meshes=[]
for name,h in HASHES.items():
    b=inv['bones'][name]
    assert b['body']=='forefoot' and b['rigBody']=='calcn_r' and b['rigidProxy'] and b['side']=='R'
    f=manifest['sides']['r']['files'][name.upper()]
    assert h==b['positionsF32LESha256']==f['positionsSha256']
    raw=read(DATA,f['file'])
    assert hashlib.sha256(raw).hexdigest()==b['npySha256']
    x=np.load(io.BytesIO(raw),allow_pickle=False)
    assert x.dtype==np.dtype('<f4') and x.shape==(f['vertices'],3)
    verify(x,h,rotation)
    for wrong,axes in [('0'*64,rotation),(h,rotation@np.diag([1,-1,-1]))]:
        try:
            verify(x,wrong,axes)
        except ValueError as err:
            print(name,'rejected',err)
        else:
            raise AssertionError('negative control')
    tri=(x.astype(float)@rotation.T).reshape(-1,3,3)
    n=np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0])
    n/=np.maximum(np.linalg.norm(n,axis=1,keepdims=True),1e-20)
    meshes.append((tri,tri.mean(1),n))

def connected(tri,mask):
    from collections import defaultdict
    edges=defaultdict(list)
    _,v=np.unique(tri.reshape(-1,3),axis=0,return_inverse=True)
    faces=v.reshape(-1,3)
    for k in np.flatnonzero(mask):
        a,b,c=faces[k]
        for u,w in [(a,b),(b,c),(c,a)]:
            edges[tuple(sorted((u,w)))].append(int(k))
    adj=defaultdict(set)
    for group in edges.values():
        for k in group:
            adj[k].update(group)
    components=[]
    while adj:
        todo=[next(iter(adj))]
        component=set()
        while todo:
            k=todo.pop()
            if k not in component:
                component.add(k)
                todo.extend(adj.pop(k)-component)
        components.append(component)
    largest=max(components,key=len)
    rim={group[0] for group in edges.values() if len(group)==1} & largest
    return sorted(largest), sorted(rim)

def unit(v):
    return v/np.linalg.norm(v)

distal=unit(meshes[1][1].mean(0)-meshes[0][1].mean(0))
medial=unit(np.cross([0,1,0],distal))
plantar=np.cross(medial,distal)
assert distal[0]>0 and medial[2]<0 and plantar[1]<0
axes=dict(distal=distal,proximal=-distal,dorsal=-plantar,plantar=plantar,medial=medial)
output=dict(status='BLOCKED',actuator='tibialis_ant',reviewOnly=True,bones={})
for i,name in enumerate(HASHES):
    tri,p,n=meshes[i]
    _,q,m=meshes[1-i]
    d,j=cKDTree(q).query(p)
    facing=distal*(1-2*i)
    assert np.mean(np.sum((p-p.mean(0))*n,axis=1))>0
    opposed=(n@facing>.4)&(np.sum(n*m[j],axis=1)<-.5)
    facet,rim=connected(tri,(d<.002)&opposed)
    assert rim and set(rim)<set(facet)
    along=p@facing
    zone=(along>along.max()-.016)&(d>.003)&(n@facing<.4)
    prefix='R.'+('MC','MT1')[i]+'.'
    patches={'TMT1':facet,'TMT1.rim':rim}
    for label,axis in [('medial',medial),('plantar',plantar)]:
        mask=zone&(n@axis>.5)&((p-p.mean(0))@axis>0)
        patches[label]=connected(tri,mask)[0]
        assert not set(patches[label])&set(facet)
    marks={k:int(np.argmax(p@a)) for k,a in axes.items()}
    assert len(set(marks.values()))==len(marks)
    output['bones'][name]=dict(positionsSHA256=HASHES[name],
        faceIds={prefix+k:v for k,v in patches.items()},orientationFaces=marks,
        confirmedPairs=None,heldOutMm=None,uncertaintyMm=None,registration=None)
    print(prefix,{k:len(v) for k,v in patches.items()},marks)
    if '--plot' in sys.argv:
        import matplotlib.pyplot as plt
        if not i:
            fig,plots=plt.subplots(2,3,figsize=(13,7))
        for ax,vertical,title in zip(plots[i],[ -plantar,medial,-plantar],['medial','plantar','TMT1']):
            horizontal=distal if title!='TMT1' else medial
            for key,color in [(None,'lightgrey'),('medial','royalblue'),('plantar','green'),('TMT1','orange'),('TMT1.rim','red')]:
                z=p if key is None else p[patches[key]]
                ax.scatter(z@horizontal,z@vertical,s=1,c=color)
            for label,k in marks.items():
                ax.annotate(label[:2],(p[k]@horizontal,p[k]@vertical),fontsize=8)
            ax.set_aspect('equal')
            ax.set_title(prefix+title)
            ax.axis('off')
if '--plot' in sys.argv:
    fig.savefig('local-review.png')
report=Path('candidates.json')
if '--write' in sys.argv:
    report.write_text(json.dumps(output,separators=(',',':'))+'\n')
assert output==json.loads(report.read_text())
