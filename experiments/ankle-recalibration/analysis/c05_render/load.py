import json,base64,numpy as np,glob,re,os
X=os.environ.get('C05_DIR','/tmp/c05/x')+'/'
def load():
    s=open(X+'replay-data.js').read(); D=json.loads(s[s.index('{'):s.rindex('}')+1])
    G={}
    for f in sorted(glob.glob(X+'ct-geometry-*.js')):
        txt=open(f).read()
        for part in txt.split('window.CT_REPLAY.geometry.push(')[1:]:
            part=part.strip().rstrip(';').strip()
            for g in json.loads('['+part[:part.rindex(')')]+']'):
                P=np.frombuffer(base64.b64decode(g['positionsF32LE']),dtype='<f4').reshape(-1,3).astype(np.float64)
                if g.get('indicesLE'):
                    I=np.frombuffer(base64.b64decode(g['indicesLE']),dtype='<u2' if g.get('indexBits')==16 else '<u4').astype(np.int64)
                    G[g['id']]=P[I].reshape(-1,3,3)
                else: G[g['id']]=P.reshape(-1,3,3)
    return D,G
if __name__=='__main__':
    D,G=load(); print(len(D['meshes']),len(G),sum(len(v) for v in G.values()),'tris; frames',len(D['frames']),'floorY',D['floorY'],list(D['frames'][0].keys())[:8])
