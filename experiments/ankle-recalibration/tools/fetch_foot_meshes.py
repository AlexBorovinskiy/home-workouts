"""Download VHM foot bones (BoneHub, CC BY 4.0) and express them in the rig's calcaneus body frame.

The rigid map donor STL (mm) -> body-local metres is solved from vertex correspondences of the
pinned TALUS and CALCANEUS atlas buffers (same triangle order as the STL files), so no registration
constant is re-implemented by hand. Residuals are written to the manifest.
"""
import hashlib,io,json,os,struct,sys,urllib.request,numpy as np
BASE='https://huggingface.co/datasets/BoneHub/visible-human-3d-models/resolve/main/visible_human_3d_models/CT/Mesh/01_Male/'
BONES=['TALUS','CALCANEUS','NAVICULAR','CUBOID','MEDIAL_CUNEIFORM','INTERMEDIATE_CUNEIFORM','LATERAL_CUNEIFORM',
       'METATARSAL_1','METATARSAL_2','METATARSAL_3','METATARSAL_4','METATARSAL_5',
       'PHALANGE_FOOT_1','PHALANGE_FOOT_2','PHALANGE_FOOT_3','PHALANGE_FOOT_4','PHALANGE_FOOT_5']
D=sys.argv[1]; OUT=sys.argv[2]; os.makedirs(OUT,exist_ok=True)
def stl(b):
    if b[:5]==b'solid' and b'facet' in b[:400]:
        v=[list(map(float,l.split()[1:4])) for l in b.decode().splitlines() if l.strip().startswith('vertex')]
        return np.array(v,float)*0.001
    n=struct.unpack('<I',b[80:84])[0]
    a=np.frombuffer(b[84:84+50*n],dtype=np.dtype([('n','<f4',3),('v','<f4',9),('a','<u2')]))
    return a["v"].reshape(-1,3).astype(float)*0.001
def kabsch(P,Q):
    cp,cq=P.mean(0),Q.mean(0); H=(P-cp).T@(Q-cq); U,S,Vt=np.linalg.svd(H); d=np.sign(np.linalg.det(Vt.T@U.T))
    R=Vt.T@np.diag([1,1,d])@U.T; return R,cq-R@cp
API='https://huggingface.co/api/datasets/BoneHub/visible-human-3d-models/tree/main/visible_human_3d_models/CT/Mesh/01_Male?recursive=1'
def listing():
    out={};url=API
    while url:
        r=urllib.request.urlopen(url,timeout=120); items=json.loads(r.read())
        for it in items:
            if it.get('type')=='file': out[it['path'].rsplit('/',1)[-1].upper()]=it['path']
        link=r.headers.get('Link','') or ''
        url=link.split(';')[0].strip('<> ') if 'rel="next"' in link else None
    return out
PATHS=listing(); print('listed',len(PATHS),'files')
ROOT='https://huggingface.co/datasets/BoneHub/visible-human-3d-models/resolve/main/'
man={'source':BASE,'license':'CC BY 4.0','frame':'calcaneus body-local metres (rig calcn_* body)','sides':{}}
for side,S in (('r','RIGHT'),('l','LEFT')):
    raw={}
    for b in BONES:
        key=f'{b}_{S}.STL'
        if key not in PATHS: raise SystemExit('missing '+key+' candidates: '+', '.join(k for k in PATHS if b.split('_')[0] in k)[:400])
        url=ROOT+PATHS[key]+'?download=true'
        data=urllib.request.urlopen(url,timeout=120).read()
        raw[b]=(stl(data),hashlib.sha256(data).hexdigest())
    loc={'TALUS':np.load(os.path.join(D,f'talus_{side}.npy')).astype(float),'CALCANEUS':np.load(os.path.join(D,f'calcaneus_{side}.npy')).astype(float)}
    info={}
    for ref in ('TALUS','CALCANEUS'):
        P=raw[ref][0]; Q=loc[ref]; assert len(P)==len(Q),(ref,len(P),len(Q))
        R,t=kabsch(P,Q); res=np.linalg.norm(P@R.T+t-Q,axis=1)
        if res.max()>1e-4: raise SystemExit(f'{side} {ref}: correspondence residual {res.max()*1000:.4f} mm, vertex order differs')
        info[ref]=dict(R=R.tolist(),t=t.tolist(),maxResidualMm=float(res.max()*1000),rmsResidualMm=float(np.sqrt((res**2).mean())*1000))
    R,t=np.array(info['CALCANEUS']['R']),np.array(info['CALCANEUS']['t'])
    files={}
    for b,(P,h) in raw.items():
        Q=(P@R.T+t).astype('<f4'); fn=f'{b.lower()}_{side}.npy'; np.save(os.path.join(OUT,fn),Q)
        files[b]=dict(file=fn,stlSha256=h,vertices=len(Q),positionsSha256=hashlib.sha256(Q.tobytes()).hexdigest())
    man['sides'][side]=dict(fit=info,files=files)
    print(side,{k:round(v['maxResidualMm'],6) for k,v in info.items()})
json.dump(man,open(os.path.join(OUT,'manifest.json'),'w'),indent=1)
