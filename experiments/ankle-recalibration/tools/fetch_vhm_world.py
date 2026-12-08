"""Download VHM femur, patella, hemipelves and sacrum and express them in the rig reference frame.

Uses the single donor->reference transform recorded in plantar-regions.json (registration.donorToReferenceM),
which reproduces the pinned talus and calcaneus placements to 1e-9 (see README). For bones whose rig
local buffer hash is known, the float32 local positions are hashed for comparison.
"""
import hashlib,json,os,struct,sys,urllib.request,numpy as np
D=sys.argv[1]; OUT=sys.argv[2]; os.makedirs(OUT,exist_ok=True)
API='https://huggingface.co/api/datasets/BoneHub/visible-human-3d-models/tree/main/visible_human_3d_models/CT/Mesh/01_Male?recursive=1'
ROOT='https://huggingface.co/datasets/BoneHub/visible-human-3d-models/resolve/main/'
def listing():
    out={};url=API
    while url:
        r=urllib.request.urlopen(url,timeout=120); items=json.loads(r.read())
        for it in items:
            if it.get('type')=='file': out[it['path'].rsplit('/',1)[-1].upper()]=it['path']
        link=r.headers.get('Link','') or ''
        url=link.split(';')[0].strip('<> ') if 'rel="next"' in link else None
    return out
def stl(b):
    if b[:5]==b'solid' and b'facet' in b[:400]:
        return np.array([list(map(float,l.split()[1:4])) for l in b.decode().splitlines() if l.strip().startswith('vertex')])*0.001
    n=struct.unpack('<I',b[80:84])[0]
    a=np.frombuffer(b[84:84+50*n],dtype=np.dtype([('n','<f4',3),('v','<f4',9),('a','<u2')]))
    return a['v'].reshape(-1,3).astype(float)*0.001
P=json.load(open(os.path.join(D,'plantar.json')))
dw=P['registration']['donorToReferenceM']; A=np.array(dw['axes']).reshape(4,4).T; G=np.eye(4); G[:3,:3]=A[:3,:3]; G[:3,3]=dw['commonTranslationM']
# rig rest matrices and local hashes from the isolated hip/knee reports (passed as optional json)
rest={}
for f in sys.argv[3:]:
    d=json.load(open(f))
    for s,v in d['sides'].items():
        for k,m in v['meshes'].items():
            key=m.get('file') or m['body']
            rest[key]=m
PATHS=listing()
want={'FEMUR_RIGHT.STL':'femur_r','FEMUR_LEFT.STL':'femur_l','PATELLA_RIGHT.STL':'PATELLA_RIGHT.stl','PATELLA_LEFT.STL':'PATELLA_LEFT.stl',
      'HIP_RIGHT.STL':'HIP_RIGHT.stl','HIP_LEFT.STL':'HIP_LEFT.stl','SACRUM.STL':None,'SACRUM_COCCYX.STL':None}
man={'source':ROOT,'license':'CC BY 4.0','frame':'rig reference world (donor zero), metres','donorToReference':G.tolist(),'files':{}}
for key,restkey in want.items():
    if key not in PATHS: man['files'][key]={'missing':True}; continue
    data=urllib.request.urlopen(ROOT+PATHS[key]+'?download=true',timeout=300).read()
    W=stl(data)@G[:3,:3].T+G[:3,3]
    fn=key.lower().replace('.stl','')+'_world.npy'; np.save(os.path.join(OUT,fn),W.astype('<f4'))
    info=dict(file=fn,path=PATHS[key],stlSha256=hashlib.sha256(data).hexdigest(),vertices=len(W))
    r=rest.get(restkey) if restkey else None
    if r:
        M=np.array(r['restToWorld'],float).reshape(4,4).T; loc=(W-M[:3,3])@M[:3,:3]  # inverse of rigid rest
        info['rigLocalSha256Expected']=r['positionsSha256']; info['rigLocalSha256Computed']=hashlib.sha256(loc.astype('<f4').tobytes()).hexdigest()
        info['rigPositionCountExpected']=r.get('positionCount'); info['positionCount']=int(W.size)
    man['files'][key]=info; print(key,{k:v for k,v in info.items() if k!='path'})
json.dump(man,open(os.path.join(OUT,'manifest-world.json'),'w'),indent=1)
