"""Check the discovered SOL/FHL interface against B+POP in the same actual viewer."""
import json
import sys
import numpy as np
from scipy.spatial.transform import Rotation

from interface import FHL,SOL,FIELDS,mesh,require,sha,canonical,private,put,decode,receipt,target
from measure_player import other_pair,producer
from pop53_pins import NAME
from sample_clock import capture_source
from test_player import browser,launch,state,locked,click,seek,visible


def project(s,m,dimensions):
    p=np.reshape(s["projection"],(4,4),order="F")
    q=Rotation.from_quat(s["cameraQuaternion"]).inv().apply(m-s["camera"])
    v=p@np.r_[q,1.]
    return np.rint(.5*(1+v[:2]/v[3]*[1,-1])*dimensions).astype(int).tolist()


def layers(pg):
    return pg.evaluate("""()=>getMuscle04State(true).layers.filter(x=>
      x.id==='soleus'||x.id==='flexor_hallucis_longus').map(x=>{
        const pack=a=>{const v=new Uint8Array(a.buffer);let r='';
          for(let i=0;i<v.length;i+=8192)r+=String.fromCharCode(...v.subarray(i,i+8192));
          return btoa(r)};
        return {k:x.id,v:pack(new Float32Array(x.position)),f:pack(new Int32Array(x.index))};
      })""")


def control(digest):
    base=target(digest)
    plan=json.loads((base/"plan.json").read_bytes())["requested"]
    witnesses=json.loads((private()/("SOL-FHL-"+digest[:12]+".json")).read_bytes())
    where=private()/("ui-"+digest[:12])
    controls={}
    pictures=[]
    with browser() as b,launch(b,private()/NAME,digest,(1270,820)) as (pg,info), producer(capture_source().rim) as tc:
        click(pg,"tags")
        first=json.loads(receipt(base,0).read_bytes())["response"]
        for n,s in enumerate(plan):
            sid=s["id"]
            if sid not in FIELDS:
                continue
            if n:
                seek(pg,plan[n-1]["time"])
                click(pg,"next")
            data=receipt(base,n).read_bytes()
            require(sha(data)==witnesses[sid]["viewer"],"contact control")
            orig=json.loads(data)["response"]
            a=state(pg)
            require(a["time"]==s["time"] and a["index"]==s["index"] and
                    a["matrices"]==orig["scene"]["matrices"],"same pose")
            for btn in ("before","after","deform"):
                pg.evaluate("id=>document.getElementById(id).click()",btn)
                locked(a,state(pg))
                values={q["k"]:q for q in layers(pg)}
                require(values[FHL]["v"]==orig["extra"][FHL] and
                        all(x["f"]==first["faces"][k] for k,x in values.items()),"unchanged flexor or topology")
                if btn!="deform":
                    require(values[SOL]["v"]==orig["raw"][SOL],"SOL identity")
            raw={k:mesh(decode(o["v"],"<f4"),decode(o["f"],"<i4")) for k,o in values.items()}
            stats=other_pair(raw[SOL],raw[FHL],tc)
            controls[sid]=dict(inclusive=stats["inclusive"],strict=stats["strict"],winding=stats["winding"])
            print(sid,controls[sid],flush=True)
        require(state(pg)["time"]==2,"lower key")
        click(pg,"withSol")
        require(len(visible(state(pg)))==5 and {SOL,FHL,"popliteus"}.issubset(visible(state(pg))),"deep + SOL")
        slot=witnesses["k154"]["result"]["FHL_in_SOL"]["vertices"]["slots"][0]
        for name,plus in (("lateral",2),("back",2),("join",0)):
            pg.locator(f'[data-view="{name}"]').click()
            for _ in range(plus):
                click(pg,"plus")
            ref=state(pg)
            files={}
            for btn in ("deform","before","after"):
                click(pg,btn)
                locked(ref,state(pg))
                canvas=pg.locator("#stage canvas")
                size=canvas.bounding_box()
                png=canvas.screenshot(timeout=60000)
                (where/("boundary-"+name+"-"+btn+".png")).write_bytes(png)
                files[btn]=sha(png)
            center=project(ref,raw[FHL].V[slot],[size["width"],size["height"]])
            print(name,"location",center,"identical C/v53 pixels",files["before"]==files["after"],flush=True)
            pictures.append(dict(angle=name,hashes=files,location=center))
    print("old interface",put(where/"boundary.json",canonical(dict(info=info,controls=controls,pairs=pictures))))


if __name__=="__main__":
    control(sys.argv[1])
