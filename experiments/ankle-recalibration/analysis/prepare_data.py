"""Unpack the pinned ankle atlas: embedded JSON and the eight VHM mesh buffers (checked against their SHA256)."""
import base64,hashlib,json,os,zipfile,numpy as np
D=os.environ.get('ANKLE_DATA',os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','data'))
h=zipfile.ZipFile(os.path.join(D,'atlas.zip')).read('ct-ankle-atlas.html').decode()
tag='<script type="application/json" id="atlas-data">'; s=h.index(tag)+len(tag); e=h.index('</script>',s)
d=json.loads(h[s:e]); json.dump(d,open(os.path.join(D,'atlas-data.json'),'w'))
for side in 'rl':
    for m in d['sides'][side]['meshes']:
        b=base64.b64decode(m['positionsF32LE'])
        assert hashlib.sha256(b).hexdigest()==m['positionsSha256'], m['id']
        np.save(os.path.join(D,f"{m['name'].lower()}_{side}.npy"),np.frombuffer(b,'<f4').reshape(-1,3))
print('atlas meshes verified')
