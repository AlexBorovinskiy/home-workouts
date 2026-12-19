"""Sample real, paused WebGL player meshes using only the public control/inspection surface."""
import argparse
import json
import os
from pathlib import Path
from time import monotonic

from pop53_pins import HERE, NAME, POP_ZIP, canonical, private, put, require, sha
from sample_clock import samples, capture_source, effective
from offline_play import browser, launch

SIZE = (390,740)


def target(digest):
    return private()/("sweep-"+digest[:12])


def receipt(root,n):
    return root/f"{n:03d}.json"


def replay(pg,seq):
    # Re-establish the same sequence of camera offsets if a test was interrupted.
    for start in range(0,len(seq),20):
        pg.evaluate("""rows=>{for (const {time,kind} of rows){
          if(time===0)continue;
          if(kind==='key')document.getElementById('next').click();
          else {const e=document.getElementById('seek');
            e.value=String(time);e.dispatchEvent(new Event('input'));}
          if(getMuscle04State().time!==time)throw Error('replay clock');
        }}""", [vars(s) for s in seq[start:start+20]])


def sweep(digest,limit):
    cap=capture_source()
    seq = samples(cap)
    reference = digest==POP_ZIP
    item = Path(os.environ['POP']) if reference else private()/NAME
    root = target(digest)
    root.mkdir(exist_ok=True,mode=0o700)
    code = (HERE/"buffers.js").read_text()
    plan = dict(digest=digest,script=sha(code.encode()),size=SIZE,requested=[vars(s) for s in seq])
    binding = put(root/"plan.json",canonical(plan))
    start=monotonic()
    rows = []
    resume = 0
    for n, s in enumerate(seq):
        path=receipt(root,n)
        if not path.exists():
            break
        data = path.read_bytes()
        record = json.loads(data)
        require(record["id"]==s.id and record["binding"]==binding, "stale receipt")
        rows.append(sha(data))
        resume+=1
    if resume==len(seq) and (root/"done.json").exists():
        require(rows==json.loads((root/"done.json").read_bytes())["hashes"],"completed receipts")
        print("verified cached",len(rows))
        return
    print("reference" if reference else "viewer", digest, "starting at", resume,flush=True)
    with browser() as b, launch(b,item,digest,SIZE) as (pg,info):
        pg.locator("#all").click()
        if pg.evaluate("getMuscle04State().showNames"):
            pg.locator("#tags").click()
        numbers=pg.evaluate("""seq=>{
          const e=document.getElementById('seek'), start=e.value;
          const rows=seq.map(({kind,time})=>{
            if(kind==='key')return time;
            e.value=String(time); return e.valueAsNumber;
          });
          e.value=start;return rows;
        }""",[vars(s) for s in seq])
        seq=effective(cap,seq,numbers)
        put(root/"times.json",canonical(numbers))
        replay(pg,seq[:resume])
        print(info, flush=True)
        for n in range(resume,min(len(seq),limit)):
            s=seq[n]
            action="initial" if n==0 else "next" if s.kind=="key" else "slider"
            try:
                q=pg.evaluate(code,dict(time=s.time,first=n==0,action=action,reference=reference))
                if not reference:
                    p=q["scene"]
                    require((p["time"],p["index"],p["alpha"])==(s.time,s.index,s.alpha),"clock")
                    check=receipt(target(POP_ZIP),n)
                    if check.exists():
                        require(q["common"]==json.loads(check.read_bytes())["response"],"POP parity")
                rows.append(put(receipt(root,n),canonical(dict(id=s.id,binding=binding,response=q))))
                if n%25==0 or n<5 or n==len(seq)-1:
                    print(n,s.id,round(monotonic()-start,1),flush=True)
            except Exception:
                print("failed",n,s.id,info,flush=True)
                raise
    if len(rows)==len(seq):
        print("verified",len(seq),put(root/"done.json",canonical(dict(info=info,hashes=rows,binding=binding))))


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("digest",help="SHA-256 of viewer ZIP or 'pop' for B+POP")
    p.add_argument("--limit",type=int,default=639)
    args=p.parse_args()
    sweep(POP_ZIP if args.digest=="pop" else args.digest,args.limit)
