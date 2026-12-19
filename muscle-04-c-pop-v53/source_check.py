"""Separate reference capture at the actual times accepted by the two browser sliders."""
from dataclasses import replace
from io import BytesIO
from pathlib import Path
import json
import os
import numpy as np

from pop53_pins import C_ZIP, POP_ZIP, sha, canonical, private, put, require
from sample_clock import ci, capture_source, samples, effective
from capture_cycle import EXTRA_SKINS
from cycle_io import signature
from sweep import target


def clock(cap, digest):
    a = (target(digest)/"times.json").read_bytes()
    require(a == (target(POP_ZIP)/"times.json").read_bytes(),"players disagree on time")
    times = json.loads(a)
    requested = samples(cap)
    times = effective(cap,requested,times)
    peak = max(abs(t.time-s.time) for t,s in zip(times,requested,strict=True))
    print("clock",len(times),"keys",sum(s.kind=="key" for s in times),"slider conversion max sec",peak)
    return times, sha(a)


def cache(digest):
    cap = capture_source()
    times, marker = clock(cap,digest)
    root = private()/("c-clock-"+marker[:12])
    root.mkdir(exist_ok=True,mode=0o700)
    plan = dict(reference=C_ZIP,topology=cap.old.manifest["topology"],times=marker,
                native=ci.SAMPLE_SHA256)
    binding = put(root/"plan.json",canonical(plan))
    return cap,times,root,binding


def reference(digest):
    cap,times,root,binding = cache(digest)
    rows=[]
    for start in range(0,len(times),32):
        block=times[start:start+32]
        if any(not (root/(s.id+".json")).exists() for s in block):
            batch,others = cap.run(block,extra=True)
            for p in batch.manifest['poses']:
                sid=p["id"]
                objects=batch.surfaces[sid]
                fields = {}
                for k,o in objects.items():
                    fields[k+".V"]=o.V
                    fields[k+".C"]=o.C
                for k,o in others[sid].items():
                    fields[k+".V"]=o.V
                    fields[k+".F"]=o.F
                io=BytesIO()
                np.savez(io,**fields)
                raw=put(root/(sid+".npz"),io.getvalue())
                put(root/(sid+".json"),canonical(dict(sha=raw,pose=p,binding=binding)))
        for s in block:
            record=(root/(s.id+".json")).read_bytes()
            r=json.loads(record)
            require(r["binding"]==binding and r["sha"]==sha((root/(s.id+".npz")).read_bytes())
                    and all(r["pose"][k]==v for k,v in vars(s).items()),"cached reference")
            rows.append(sha(record))
        print("source",len(rows),flush=True)
    print(put(root/"done.json",canonical(dict(binding=binding,rows=rows))))


def read(cap,root,binding,s,digest):
    raw=(root/(s.id+".json")).read_bytes()
    entry=json.loads(raw)
    p=entry["pose"]
    require(entry["binding"]==binding and sha(raw)==digest and
            all(p[k]==v for k,v in vars(s).items()),"C pose receipt")
    data=(root/(s.id+".npz")).read_bytes()
    require(sha(data)==entry["sha"],"C payload")
    with np.load(BytesIO(data),allow_pickle=False) as z:
        src={k:replace(obj,sample_id=s.id,V=z[k+".V"],C=z[k+".C"])
             for k,obj in cap.old.surfaces["standing"].items()}
        for k,obj in src.items():
            require(obj.binding(p)==p["binding_sha256"][k],"C slot binding")
        require(signature(p,src)==p["input_sha256"],"C full binding")
        ci.check_junction(cap.old.manifest["topology"],p,src)
        if s.id=="m120.slider":
            for k,obj in src.items():
                require(ci.identical(obj.V,cap.old.surfaces["mid120_121"][k].V),"rounded slider F32")
        other={k:(z[k+".V"],z[k+".F"]) for k in EXTRA_SKINS}
    return p,src,other


if __name__=="__main__":
    import sys
    reference(sys.argv[1])
