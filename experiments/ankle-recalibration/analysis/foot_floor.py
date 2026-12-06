"""Floor-contact check for a frames file: lowest plantar point of the calcaneus and of the forefoot block per frame,
relative to the standing contact level (min over both at t=0). Negative = below the standing floor (heel-pad compression
in reality). Usage: python3 analysis/foot_floor.py results/squat_frames_v5d_r3.json -> results/foot_floor_<name>.json"""
import os,sys,json
HERE=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,HERE); ROOT=os.path.join(HERE,'..')
os.environ.setdefault('ANKLE_DATA',os.path.join(ROOT,'data_sym'))
import numpy as np
from common import mesh
F=json.load(open(sys.argv[1]))
cal=mesh('calcaneus','r').reshape(-1,3); fore=np.vstack([mesh(n,'r').reshape(-1,3) for n in ('navicular','cuboid','medial_cuneiform','intermediate_cuneiform','lateral_cuneiform','metatarsal_1','metatarsal_2','metatarsal_3','metatarsal_4','metatarsal_5','phalange_foot_1','phalange_foot_2','phalange_foot_3','phalange_foot_4','phalange_foot_5')])
def low(M,P): M=np.array(M).reshape(4,4).T; return float((P@M[:3,:3].T+M[:3,3])[:,1].min())
rows=[]
for f in F['frames']:
    rows.append(dict(t=f['t'],calcaneus_min_y=low(f['bones_right']['calcaneus'],cal),forefoot_min_y=low(f['bones_right']['forefoot'],fore)))
floor=min(rows[0]['calcaneus_min_y'],rows[0]['forefoot_min_y'])
for r in rows: r['heel_mm']=(r['calcaneus_min_y']-floor)*1000; r['forefoot_mm']=(r['forefoot_min_y']-floor)*1000
out=dict(source=sys.argv[1],floor_y=floor,min_heel_mm=min(r['heel_mm'] for r in rows),max_heel_mm=max(r['heel_mm'] for r in rows),
         min_forefoot_mm=min(r['forefoot_mm'] for r in rows),max_forefoot_mm=max(r['forefoot_mm'] for r in rows),rows=rows)
name=os.path.splitext(os.path.basename(sys.argv[1]))[0]
json.dump(out,open(os.path.join(ROOT,'results',f'foot_floor_{name}.json'),'w'),indent=1)
print({k:(round(v,2) if isinstance(v,float) else v) for k,v in out.items() if k!='rows'})
