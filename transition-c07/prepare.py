import sys, json, csv
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'c07'))
from geometry import read

archive,tmp=sys.argv[1],Path(sys.argv[2])
d,g=read(archive)
rows=json.loads((tmp/'dense.json').read_text())
centers={i:np.r_[g[i].astype(float).mean(axis=0),1.] for i in (2,20,41)}
with (tmp/'input.bin').open('wb') as f, open('times.csv','w') as table:
    for v in g:
        np.int32(len(v)).tofile(f)
        v.tofile(f)
    writer=csv.writer(table,lineterminator='\n')
    writer.writerow(['phase','seq','key0','target_s','actual_s','offset_ms','depth_mm']+
        [d['meshes'][i]['id']+'_'+a+'_mm' for i in centers for a in 'xyz']+['png'])
    for r in rows:
        M=np.asarray(r['matrices'])
        M.astype(np.float32).tofile(f)
        coords=np.concatenate([(M[i].reshape(4,4).T@c)[:3]*1000 for i,c in centers.items()])
        writer.writerow([r['phase'],r['seq'],r['key'],r['target'],r['playbackTime'],round(1000*(r['playbackTime']-r['center']),9),r['depthMm'],*coords.round(6),f"frames/{r['phase']}-{r['seq']:02}.png"])
print(len(rows))
