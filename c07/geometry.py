import base64,json,zipfile
import numpy as np

def read(path):
    z=zipfile.ZipFile(path)
    b=z.read('replay-data.js')
    d=json.loads(b[b.index(b'{'):b.rindex(b'}')+1])
    geo={}
    for name in z.namelist():
        if name.startswith('ct-geometry'):
            b=z.read(name)
            for m in json.loads(b'['+b[b.index(b'{'):b.rindex(b'}')+1]+b']'):
                v=np.frombuffer(base64.b64decode(m['positionsF32LE']),'<f4').reshape(-1,3)
                if m.get('indicesLE'):
                    v=v[np.frombuffer(base64.b64decode(m['indicesLE']),'<u%d'%(m['indexBits']//8))]
                geo[m['id']]=v
    return d,[geo[m['geometry']]*np.array([1,1,-1 if m['mirrorZ'] else 1],np.float32) for m in d['meshes']]

if __name__=='__main__':
    import sys
    d,g=read(sys.argv[1])
    with open(sys.argv[3],'wb') as f:
        for v in g:
            np.int32(len(v)).tofile(f)
            v.tofile(f)
        for s in json.load(open(sys.argv[2])):
            if s['t']*20==round(s['t']*20):
                np.asarray(s['matrices'],np.float32).tofile(f)
