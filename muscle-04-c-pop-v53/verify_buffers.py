"""Compare the actual WebGL buffers against both upstreams and the bound v5.3 keys."""
from dataclasses import replace
import json
import numpy as np

from pop53_pins import (PIN, HEADS, HERE, NAME, POP_ZIP, archive, scripts, sha, canonical, private, put,
                        require, parents)
from sweep import target,receipt
from source_check import read, cache, ci, samples
from neighbours5 import decode, mesh, mesh_info, connected
from measure import invariants, partition
from scene_cycle import bone_world
from stars_cycle import topology


def validated(digest):
    files=archive(private()/NAME,digest)
    m=json.loads(files["manifest.json"])
    require(m["inputs"]==PIN and m["htmlSha256"]==sha(files["index.html"]) and
            set(m["membersSHA256"])==set(files)-{"manifest.json"} and
            all(sha(files[k])==v for k,v in m["membersSHA256"].items()) and
            all(sha((HERE/k).read_bytes())==v for k,v in m["sourceFilesSHA256"].items()),"delivery manifest")
    _,_,pop,c=parents()
    blocks=scripts(files["index.html"])
    require(len(blocks)==10 and blocks[:7]==[*pop[:5],c[3],c[4]] and
            list(map(sha,blocks))==m["scriptsSHA256"],"embedded code")
    offsets=json.loads(blocks[7])
    require(offsets["method"]==PIN["method"] and offsets["times"]==[p["t"] for p in
            json.loads(pop[1])["frames"]],"viewer binding")
    # Compare against the exact archived solution at keys, independent of interpolation.
    done=(private()/"knots"/"done.json").read_bytes()
    rec=json.loads((private()/"offsets-receipt.json").read_bytes())
    require(sha(blocks[7])==rec["sha256"] and rec["knots"]==sha(done) and
            m["expectedKeySHA256"]==rec["final"] and m["originalKeySHA256"]==rec["C"],"expected buffers")
    for i,row in enumerate(json.loads(done)["receipts"]):
        path=private()/"knots"/(row["id"]+".npy")
        require(sha(path.read_bytes())==row["output"] and row["pins"]==PIN, "operator receipt")
        solved=np.load(path,allow_pickle=False)
        expected={k:sha(a.astype("<f4").tobytes()) for k,a in zip(HEADS,solved,strict=True)}
        for j,ref in enumerate(offsets["ref"]):
            if i==ref:
                require(expected==m["expectedKeySHA256"][j],"display versus stored solution")
    tables={}
    for k,g in offsets["tracks"].items():
        ids=np.asarray(g["ids"],int)
        v=decode(g["vectors"],"<f8")
        require(sha(v.tobytes())==g["sha256"] and len(np.unique(ids))==len(ids),"correction table")
        tables[k]=ids, v.reshape(offsets["count"],len(ids),3)
    return m,tables,offsets["ref"]


def observe(root,n,s,binding,hashes):
    data=receipt(root,n).read_bytes()
    rec=json.loads(data)
    require(rec["id"]==s.id and rec["binding"]==binding and
            (hashes is None or sha(data)==hashes[n]), "viewer receipt")
    return rec["response"],sha(data)


class Audit:
    def __init__(self,digest,complete):
        self.digest=digest
        self.meta,self.tables,self.refs=validated(digest)
        self.cap,self.seq,self.root,self.binding=cache(digest)
        self.bones=self.cap.bones()
        self.topo=self.cap.old.manifest["topology"]
        self.source_hashes=None
        if complete or (self.root/"done.json").exists():
            rec=json.loads((self.root/"done.json").read_bytes())
            require(rec["binding"]==self.binding and len(rec["rows"])==len(self.seq),"original coverage")
            self.source_hashes=rec["rows"]
        self.players=[]
        for d in (digest,POP_ZIP):
            base=target(d)
            raw=(base/"plan.json").read_bytes()
            plan=json.loads(raw)
            require(plan["digest"]==d and plan["script"]==sha((HERE/"buffers.js").read_bytes())
                    and plan["requested"]==[vars(x) for x in samples(self.cap)],"browser test plan")
            hashes=None
            if complete or (base/"done.json").exists():
                done=json.loads((base/"done.json").read_bytes())
                hashes=done["hashes"]
                require(done["binding"]==sha(raw) and len(hashes)==len(self.seq) and
                        not done["info"]["consoleErrors"],"browser coverage")
            self.players.append((base,sha(raw),hashes))
        initial,_,_=self.buffers(0)
        self.common=initial["common"]
        self.faces={k:decode(v,"<i4") for k,v in initial["faces"].items()}
        require(set(self.faces)==set(self.common["names"]) and len(self.faces)==13 and
                self.common["topology"]==sha(b"".join(self.faces[k].tobytes() for k in self.common["names"])),
                "original face indices")
        _,_,sample,others,_,_=self.frame(0)
        self.layout={}
        for k,obj in {**others,**{k:o for k,(b,o) in self.bones.items()}}.items():
            info=mesh_info(obj)
            require(not info["unpaired_edges"] and not info["unbalanced_edges"] and connected(obj),
                    "external topology "+k)
            self.layout[k]=info["F_sha256"]
        require(len(self.layout)==30,"synchronized neighbours")
        for k,o in sample.items():
            require(connected(o),"muscle topology "+k)
            topology(o.F,len(o.V))

    def buffers(self,n):
        (viewer,vb,vh),(prior,pb,ph)=self.players
        x,a=observe(viewer,n,self.seq[n],vb,vh)
        ref,b=observe(prior,n,self.seq[n],pb,ph)
        require(x["common"]==ref,"B+POP, layers, camera or skeleton")
        return x,a,b

    def corrected(self,p,obj,k):
        i,u=p["index"],p["alpha"]
        slots,table=self.tables[k]
        a=table[self.refs[i]]
        b=table[self.refs[i+1]] if u else a
        delta=a+u*(b-a)
        r=np.reshape(p["body_to_world"]["tibia"],(4,4),order="F")[:3,:3]
        # Use JavaScript's addition order before the final F32 store.
        world=sum(delta[:,[j]]*r[:,j] for j in range(3))
        result=obj.V.copy()
        changed=np.any(delta!=0,axis=1)
        result[slots[changed]]+=world[changed]
        return result

    def frame(self,n):
        s=self.seq[n]
        q,vh,ph=self.buffers(n)
        original=(self.source_hashes[n] if self.source_hashes is not None
                  else sha((self.root/(s.id+".json")).read_bytes()))
        p,source,control=read(self.cap,self.root,self.binding,s,original)
        scene=q["scene"]
        require((scene["time"],scene["index"],scene["alpha"])==(s.time,s.index,s.alpha)
                and scene["meshIds"]==[m["id"] for m in self.cap.meshes] and
                scene["matrices"]==[p["body_to_world"][m["body"]] for m in self.cap.meshes],
                "actual clock and bones")
        require(scene["triangles"]>0 and q["common"]["names"]==self.common["names"] and
                q["common"]["topology"]==self.common["topology"] and
                set(q["raw"])==set(ci.NAMES) and set(q["final"])==set(HEADS) and
                set(q["extra"])==set(self.faces)-set(ci.NAMES),"track identities")
        require(bool(q["faces"])==(n==0),"fixed layout")
        others={k:mesh(decode(v,"<f4"),self.faces[k]) for k,v in q["extra"].items()}
        for k,(v,f) in control.items():
            require(ci.identical(others[k].V,v) and ci.identical(others[k].F,f),"unchanged muscle "+k)
        output={}
        for k,obj in source.items():
            v=decode(q["raw"][k],"<f4")
            require(ci.identical(v,obj.V) and ci.identical(self.faces[k],obj.F),"C binding "+k)
            out=decode(q["final"][k],"<f4") if k in HEADS else v
            if k in HEADS:
                require(ci.identical(out,self.corrected(p,obj,k)),"correction "+k)
                protected=obj.fixed_rim|obj.cap|(obj.ids[:,2]<0)
                require(not protected[self.tables[k][0]].any() and ci.identical(out[protected],v[protected]),
                        "protected vertices "+k)
                if s.alpha==0:
                    require(sha(out.tobytes())==self.meta["expectedKeySHA256"][s.index][k],"key v5.3")
                if s.index in (0,308) and s.alpha==0:
                    require(ci.identical(out,v),"standing")
            if s.alpha==0:
                require(sha(v.tobytes())==self.meta["originalKeySHA256"][s.index][k],"key C")
            output[k]=replace(obj,V=out,F=self.faces[k])
        locks=invariants(self.topo,p,source,output)
        locks["partition"]=partition(self.topo,output)
        signature=sha(canonical([p["input_sha256"],scene["matrices"],q["common"]["topology"],
                                 q["raw"],q["final"],q["extra"]]))
        evidence=dict(record=s.id,viewer=vh,baseline=ph,reference=original,geometry=signature)
        return p,source,output,others,evidence,locks

    def scene(self,p,others):
        return dict(others,**{k:bone_world(v,p) for k,v in self.bones.items()})


if __name__=="__main__":
    import sys
    a=Audit(sys.argv[1],False)
    for n in (0,1,2,10,25,46):
        print(n,a.frame(n)[-1])
