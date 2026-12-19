"""Verify recorded controls, motion, registration and geometry. No external, hardware or anatomy verdict."""
from collections import Counter
import json
import sys
from pathlib import Path

import numpy as np

from assemble import package
from pop53_pins import NAME, HEADS, POP_ZIP, private, put, require, sha
from sweep import target,receipt
from measure_player import RAW, area, canonical
from source_check import cache
from summary_cycle import surfaces
from neighbours5 import decode


def read(path):
    return json.loads(path.read_bytes())


def control(digest):
    home=private()
    ui=home/("ui-"+digest[:12])
    controls=read(ui/"controls.json")
    pictures=read(ui/"views.json")
    actual=read(home/("play-"+digest[:12]+".json"))
    for x in (controls,pictures["info"],actual):
        require(not x["consoleErrors"] and not x["webgl"]["contextLost"],"browser errors")
    require(controls["controls"]["solo"]==13 and controls["switch"][0]==3,"controls")
    require(len(pictures["views"])==6,"paired views")
    replay=[]
    for item in actual["replays"]:
        rows=item["rows"]
        require(item["track"]=="v5.3" and rows[-1]["time"]==4.5 and not rows[-1]["playing"]
                and {r["phase"] for r in rows}>={"Спуск","Подъём","Стойка"}
                and all(r["shown"]==13 and r["triangles"]>0 for r in rows),"native Play")
        replay.append({k:v for k,v in item.items() if k!="rows"})
    require([r["speed"] for r in replay]==[1,.25,1] and replay[1]["sampledHold"]>0,"playback coverage")
    return dict(controls=controls,views=pictures["views"],play=replay)


def grouped(rows):
    r=surfaces(rows,"F32")
    external=Counter()
    scenes=Counter()
    ach=Counter()
    stars=Counter()
    comparisons={}
    probes=Counter()
    for sid,v in rows.items():
        other=v["other"]
        scenes[other["count"]]+=1
        for k,rec in other["hits"].items():
            external[k+"/poses"]+=1
            external[k+"/intersections"]+=rec["inclusive"]
            external[k+"/strict"]+=rec["strict"]
            external[k+"/inside"]+=int(any(abs(w)>.5 for w in rec["winding"]))
        for k,c in v["achilles"].items():
            a=c["v53"]
            ach.update({name:a["counts"].get(name,0) for name in ("away_positive","away_all","strict")})
            ach.update({name:a[name] for name in ("gained","lost")})
        for k,t in v["stars"].items():
            stars[k+"/inconclusive"]+=int(bool(t["nonpositive"] or t["not_once"]))
        if "raw" in v:
            state=v["states"]["F32"]
            comparisons[sid]={"C":v["raw"],"v53":dict(strict=state["strict_count"],
                off=sum(x["nonterminal_segments"] for x in state["inter"].values()),
                max_depth_mm=state["max_depth_mm"])}
        for direction in v["states"]["F32"]["directions"].values():
            for kind,record in direction.items():
                probes[kind]+=record["tested"]
    return dict(geometry=r,achilles=dict(ach),external=dict(external),scenes=dict(scenes),
                star=dict(stars),compared=comparisons,probes=probes)


def local_offsets(q):
    i=q["scene"]["meshIds"].index("tibia-r")
    r=np.reshape(q["scene"]["matrices"][i],(4,4),order="F")[:3,:3]
    delta={}
    for k in HEADS:
        v=decode(q["final"][k],"<f4").astype(float)-decode(q["raw"][k],"<f4")
        delta[k]=np.linalg.solve(r,v.T).T*1000.
    return delta


def collect(digest):
    root=area(digest)
    controls=control(digest)
    data=private()/NAME
    require(sha(data.read_bytes())==digest and package(private())==data.read_bytes(),"repeat packaging")
    done=read(root/"done.json")
    binding=read(root/"binding.json")
    require(done["binding"]==sha((root/"binding.json").read_bytes()) and binding["inputs"]==digest,
            "screen origin")
    cap,seq,source,ref=cache(digest)
    original=read(source/"done.json")
    viewers=[read(target(d)/"done.json") for d in (digest,POP_ZIP)]
    require(original["binding"]==ref and len(done["rows"])==len(seq)==639,"observations")
    rows={}
    signs={}
    checks=[]
    previous=None
    steps=[]
    for n,s in enumerate(seq):
        raw=receipt(root,n).read_bytes()
        record=json.loads(raw)
        check=record["identity"]
        proof=check["record"]
        require(sha(raw)==done["rows"][n] and check["binding"]==done["binding"] and
                proof["record"]==s.id and proof["reference"]==original["rows"][n] and
                proof["viewer"]==viewers[0]["hashes"][n] and proof["baseline"]==viewers[1]["hashes"][n],
                "source chain")
        checks.append(check["locks"])
        rows[s.id]=record["observation"]
        signs[s.id]=proof["geometry"]
        if s.kind=="key":
            envelope=receipt(target(digest),n).read_bytes()
            require(sha(envelope)==proof["viewer"],"browser observation")
            values=local_offsets(json.loads(envelope)["response"])
            if previous is not None:
                for k in HEADS:
                    steps.append(dict(index=s.index-1,head=k,
                        mm=float(np.linalg.norm(values[k]-previous[k],axis=1).max())))
            previous=values
    require(len(rows)==639 and len(steps)==616 and
            all(x==checks[0] for x in checks),"lock set")
    held=[s.id for s in seq if 2<=s.time<=2.5]
    require(len(held)==7 and all(signs[s]==signs["k154"] for s in held) and
            signs["k000"]==signs["k308"],"entire displayed hold and return")
    summary=grouped(rows)
    require(set(summary["compared"])==RAW,"paired source controls")
    summary.update(digest=digest,bytes=data.stat().st_size,interactive=controls,locks=checks[0],
        kinds=dict(Counter(s.kind for s in seq)),held=held,returnToStanding=True,
        evidenceSHA256=sha((root/"done.json").read_bytes()),
        largestKeyChanges=[max((x for x in steps if x["head"]==k),key=lambda x:x["mm"]) for k in HEADS])
    print("summary",put(root/"summary.json",canonical(summary)))
    for name in ("kinds","locks","achilles","star","scenes","external","probes","largestKeyChanges"):
        print(name,summary[name])
    for name in ("n","self_pairs","max_depth","strict","strict_transition","with_off_line","above_poses"):
        print(name,summary["geometry"][name])
    print("paired bottom",summary["compared"]["k154"])


if __name__=="__main__":
    collect(sys.argv[1])
