"""Observed SOL–FHL interface in the combined scene. Do not alter any of the four surfaces."""
import json
import sys
import numpy as np

from verify_buffers import ci, decode, mesh, target, receipt, require
from sample_clock import capture_source
from pop53_pins import private, put, canonical, sha
from producer53 import producer
from geometry_cycle import Enclosure, probes, mm, distance_to_surface

SOL,FHL="soleus","flexor_hallucis_longus"
FIELDS={"k000","k042","k076","k120","k150","k154"}


def depths(a,b,tc):
    v=mm(b)
    tri=v[b.F]
    box=Enclosure(v,b.F)
    stats={}
    for label,(p,ids) in {"vertices":(mm(a),np.arange(len(a.V))[:,None]),**probes(a)}.items():
        ii=box.candidates(p)
        w=tc.winding(p[ii],v,b.F)
        require(np.isfinite(w).all(),"winding")
        inside=ii[w>.5]
        d=distance_to_surface(p[inside],tri)
        require(np.isfinite(d).all(),"surface distance")
        row=dict(tested=len(p),inside=int((d>tc.ON_SURFACE*1000).sum()),
                 depth_mm=float(d.max(initial=0)))
        if len(inside):
            i=inside[d.argmax()]
            row["slots"]=ids[i].tolist()
        stats[label]=row
    return stats


def pair(a,b,tc):
    return {"SOL_in_FHL":depths(a,b,tc),"FHL_in_SOL":depths(b,a,tc)}


def peaks(r):
    return {k:max((x["depth_mm"] for x in kinds.values()),default=0.) for k,kinds in r.items()}


def viewer(digest):
    folder=target(digest)
    readings=json.loads((folder/"plan.json").read_bytes())["requested"]
    q0=json.loads(receipt(folder,0).read_bytes())["response"]
    f={k:decode(q0["faces"][k],"<i4") for k in (SOL,FHL)}
    output={}
    with producer(capture_source().rim) as tc:
        for n,p in enumerate(readings):
            if p["id"] not in FIELDS:
                continue
            data=receipt(folder,n).read_bytes()
            doc=json.loads(data)
            require(doc['id']==p["id"],"sample")
            q=doc["response"]
            a=mesh(decode(q["raw"][SOL],"<f4"),f[SOL])
            b=mesh(decode(q["extra"][FHL],"<f4"),f[FHL])
            out=pair(a,b,tc)
            print(doc["id"],peaks(out),flush=True)
            output[doc["id"]]=dict(viewer=sha(data),result=out)
    print("control",put(private()/("SOL-FHL-"+digest[:12]+".json"),canonical(output)))


if __name__=="__main__":
    viewer(sys.argv[1])
