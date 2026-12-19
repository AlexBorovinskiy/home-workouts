"""Read-only geometry checks on the actual displayed F32 arrays. No pose generation or solve."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import json
import multiprocessing as mp
from pathlib import Path
from time import monotonic
import numpy as np

from verify_buffers import Audit, HEADS, ci, private, put, require, sha
from pop53_pins import HERE
from sweep import receipt
from geometry_cycle import inspect, classify, directions, PAIRS
from geometry52 import external, achilles
from neighbours_cycle import candidates, crossings
from containment_cycle import envelops
from stars_cycle import star
from audit52 import canonical
from producer53 import producer
from grid53 import WINDOWS

ADDED=("flexor_digitorum_longus","flexor_hallucis_longus","popliteus")
CONTROLS={0,38,77,120,153,154,155,188,231,270,308,*WINDOWS}
RAW={f"k{i:03d}" for i in CONTROLS}|{"m153","m154","manual0","manual3"}


def wide(s):
    return (s.index in CONTROLS or s.id.startswith("manual") or
            (s.kind=="key" and s.index-1 in WINDOWS) or s.kind=="hold")


def other_pair(a,b,tc):
    u,v=a.V.min(0),a.V.max(0)
    x,y=b.V.min(0),b.V.max(0)
    r=crossings(a,b,candidates(b,u,v))
    w=[]
    if not r["total"] and not r["strict"]:
        if envelops(u,v,x,y):
            w.append(float(tc.winding(b.V[:1],a.V,a.F)[0]))
        if envelops(x,y,u,v):
            w.append(float(tc.winding(a.V[:1],b.V,b.F)[0]))
    require(np.isfinite(w).all(),"containment")
    return dict(inclusive=r["total"],strict=r["strict"],winding=w,pairs=r["pairs"],
                strict_only=r["strict_only"])


def neighbourhood(scene,layout,src,after,tc):
    modes={"C":src,"v53":after}
    records=external(modes,scene,layout,tc)
    hits={}
    for k,obj in scene.items():
        results=records[k]["heads"]
        for name in (ci.ACH,ci.BELLIES[0]):
            results[name]={"both":other_pair(src[name],obj,tc)}
        for name,versions in results.items():
            for mode,x in versions.items():
                if x["inclusive"] or x["strict"] or any(abs(w)>.5 for w in x["winding"]):
                    hits[k+"/"+name+"/"+mode]=x
    return dict(count=len(scene),tests=6*len(scene),hits=hits)


def metrics(a,n,p,src,out,other,tc,all_neighbours):
    # This tag describes outward motion only. It does not reconstruct the producer's weights.
    outward={}
    for k in ci.BELLIES:
        x=src[k]
        c=x.C[x.ids[:,1]]
        outward[k]=np.linalg.norm(out[k].V-c,axis=1)>np.linalg.norm(x.V-c,axis=1)
    r=inspect(src,out,outward,tc)
    states={"C":src,"v53":out}
    stars={k:star(out[k]) for k in HEADS}
    sid=p["id"]
    result=dict(states={"F32":r},stars=stars,achilles=achilles(states))
    if sid in RAW:
        before={i+"_"+j:classify(src[i],src[j]) for i,j in PAIRS}
        probes=directions(src,outward,tc)
        result["raw"]=dict(strict=sum(x["strict_count"] for x in before.values()),
                           off=sum(x["nonterminal_segments"] for x in before.values()),
                           max_depth_mm=max(x["max_mm"] for q in probes.values() for x in q.values()))
    if all_neighbours or wide(a.seq[n]):
        scene=a.scene(p,other)
    else:
        scene={k:other[k] for k in ADDED}
    result["other"]=neighbourhood(scene,{k:a.layout[k] for k in scene},src,out,tc)
    return result


def area(digest):
    root=private()/("integration-"+digest[:12])
    root.mkdir(exist_ok=True,mode=0o700)
    return root


def one(n):
    a,tc,root,binding,all_neighbours=_context
    t=monotonic()
    p,src,out,other,e,locks=a.frame(n)
    sid=p["id"]
    identity=dict(binding=binding,record=e,locks=locks)
    where=receipt(root,n)
    if where.exists():
        raw=where.read_bytes()
        report=json.loads(raw)
        require(report["identity"]==identity,"stale screen "+sid)
    else:
        report=dict(identity=identity,observation=metrics(a,n,p,src,out,other,tc,all_neighbours))
        raw=canonical(report)
        put(where,raw)
        if n%20==0 or n<3 or sid in RAW:
            s=report["observation"]
            print("screen",n,sid,round(monotonic()-t,2),s["states"]["F32"]["max_depth_mm"],
                  list(s["other"]["hits"]),flush=True)
    return sha(raw)


def analyse(digest,workers,partial,all_neighbours):
    global _context
    a=Audit(digest,not partial)
    root=area(digest)
    policy=dict(inputs=digest,coverage="all" if all_neighbours else "selected",
                code={f:sha((HERE/f).read_bytes()) for f in
                      ("verify_buffers.py","measure_player.py","source_check.py","buffers.js","sample_clock.py")})
    binding=put(root/"binding.json",canonical(policy))
    limit=len(a.seq)
    if partial:
        # Only completed, hash-checked rows. The final run always revalidates every row and both runs.
        limit=min(limit,partial)
        for n in range(limit):
            if any(not receipt(base,n+1).exists() for base,_,_ in a.players):
                limit=n
                break
    require(limit>0,"no completed rows")
    print("analysing",limit,"of",len(a.seq),flush=True)
    # The only producer facility used here is its winding-number predicate.
    with producer(a.cap.rim) as tc:
        _context=(a,tc,root,binding,all_neighbours)
        try:
            with ProcessPoolExecutor(workers,mp_context=mp.get_context("fork")) as executor:
                rows=list(executor.map(one,range(limit)))
        finally:
            _context=None
    if not partial:
        print("complete",len(rows),put(root/"done.json",canonical(dict(binding=binding,rows=rows))))
    else:
        print("provisional",len(rows))


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("digest")
    ap.add_argument("--workers",type=int,default=3)
    ap.add_argument("--ready",type=int,default=0)
    ap.add_argument("--all-neighbours",action="store_true")
    opts=ap.parse_args()
    analyse(opts.digest,opts.workers,opts.ready,opts.all_neighbours)
