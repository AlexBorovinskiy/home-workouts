"""Author's offline integrated replay test. Only aggregate diagnostics are printed."""
from contextlib import contextmanager
import argparse
import base64
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.request import urlopen
from zipfile import ZipFile

import numpy as np
from playwright.sync_api import sync_playwright

import package as bundle
from package import base, sha, require, HERE, CHAIN, MEMBERS

SAMPLE_KEYS = (0,37,77,120,153,154,155,185,231,281,307,308)
BASELINE_TIMES = (0,1.071,2.25,3.467,4.5)


def negative_inputs(dest, model, meta):
    # Corrupt only in-memory copies, keeping both delivered archives intact.
    def refused(fn, why):
        try:
            fn()
        except ValueError as error:
            require(why in str(error),"unexpected negative failure")
            return
        raise AssertionError("did not reject "+why)
    refused(lambda: bundle.original(dest/"START.txt"),"exact private A/B ZIP")
    for pin in (bundle.PRODUCER,bundle.MOTION):
        refused(lambda: bundle.pinned((*pin[:3],"0"*64)),"raw object identity")
    wrong_units=dict(model, layer={**model["layer"],"units":"mm"})
    refused(lambda: base.validate(wrong_units,base.LAYERS),"units")
    changed=list(model["frames"])
    changed[154]=dict(changed[154],holdUntil=changed[154]["t"])
    refused(lambda: bundle.check_clock(dict(model,frames=changed),meta,bundle.pinned(bundle.MOTION)),
            "motion mismatch")


def inspect(path, original, dest, old):
    files = bundle.assemble(original)
    with ZipFile(path) as z:
        require(list(files)==z.namelist() and z.testzip() is None, "archive structure")
        for name, expected in files.items():
            data = z.read(name)
            require(data==expected,"fresh build mismatch "+name)
            (dest/name).write_bytes(data)
    meta = json.loads(files["manifest.json"])
    require(meta["membersSHA256"]=={k:sha(v) for k,v in files.items() if k!="manifest.json"},"manifest")
    ab, _, model = bundle.original(original)
    for name, data in ab.items():
        (old/name).write_bytes(data)
    for name in ("serve.py","sections.csv","SECTIONS.svg"):
        require(files[name]==ab[name],"A/B source "+name)
    scripts = lambda raw: re.findall(b"<script[^>]*>(.*?)</script>",raw,re.S)
    items = scripts(files["index.html"])
    require(len(items)==6 and items[:3]==scripts(ab["index.html"])[:3],"A/B Three.js/model/geometry bytes")
    require(sha(items[3])==meta["display"]["keysSha256"],"exact producer output")
    negative_inputs(dest,model,meta)
    return model, json.loads(items[3])["rows"], ab["index.html"]


@contextmanager
def serve(dest):
    proc = subprocess.Popen([sys.executable,"-B","serve.py","--no-browser"],cwd=dest,
                            stdout=subprocess.PIPE,text=True)
    try:
        url = proc.stdout.readline().strip()
        require(re.fullmatch(r"http://127\.0\.0\.1:\d+/index\.html",url), "loopback")
        try:
            urlopen(url.replace("index.html","manifest.json"),timeout=10)
        except HTTPError as err:
            require(err.code==404,"unexpected HTTP status")
        else:
            raise AssertionError("non-page file exposed")
        yield url
    finally:
        proc.terminate()
        proc.wait(timeout=15)


def open_page(browser,url,errors):
    page = browser.new_page(viewport={"width":1180,"height":830})
    page.set_default_timeout(90000)
    def only_local(route):
        if route.request.url==url:
            return route.continue_()
        errors.append("request "+route.request.resource_type)
        route.abort()
    page.route("**/*",only_local)
    page.on("pageerror",lambda err: errors.append(str(err)[:180]))
    page.on("console",lambda msg: errors.append(msg.text[:180]) if msg.type=="error" else None)
    page.goto(url)
    page.locator("#loading").wait_for(state="hidden")
    require(page.locator("#loading").is_hidden(),page.locator("#loading").text_content())
    page.evaluate((HERE/"probe.js").read_text())
    return page


def state(page):
    return page.evaluate("getMuscle04State()")


def pressed(page,selector):
    return page.locator(selector).get_attribute("aria-pressed")=="true"


def camera_key(s):
    return [s[k] for k in ("time","index","alpha","camera","zoom","cameraTarget","matrices")]


def fingerprint(page, mode, t):
    return page.evaluate("""([mode,t])=>{
        document.getElementById(mode).click();
        document.getElementById('all').click();
        displayTest.seek(t);
        return displayTest.fingerprint();
    }""",[mode,t])


def controls(page,model,old_frames):
    start = state(page)
    require(start["version"]=="v2-deform" and start["display"]["mode"]=="C" and pressed(page,"#deform"),"default C")
    hashes = {m["id"]:m["sha256"] for m in model["meshes"]}
    require(page.evaluate("getMuscle04BoneHashes()")==hashes,"21 right bone hashes")
    for key, expected in old_frames.items():
        require(fingerprint(page,*key)==expected, "A/B rendering changed "+str(key))
    page.click("#deform")
    page.click("#chain")
    page.click("#hold")
    page.click('[data-view="join"]')
    page.click("#plus")
    held = state(page)
    require(held["nearJoin"] and held["zoom"]>1 and held["time"]==2.25,"join zoom")
    for button,code in (("after","B"),("before","A"),("deform","C")):
        page.click("#"+button)
        s = state(page)
        require(page.locator("#overlap-note").is_visible()==(code=="C"),"C disclosure")
        require(pressed(page,"#"+button) and s["display"]["mode"]==code and
                camera_key(s)==camera_key(held) and
                {p["id"] for p in s["layers"] if p["visible"]}==set(CHAIN), "same view "+code)
    page.click("#reset")
    page.click("#all")
    page.click("#cuts")
    require(page.locator("#sections").is_visible() and "A/B" in page.locator("#sliceHeading").inner_text(),
            "A/B sections only")
    page.click("#closeCut")
    page.click("#info")
    about=page.locator("#about").inner_text()
    require("47a76034" in about and "Пересечения в C" in about, "source and overlap notice")
    page.click("#close")
    for w in (320,390):
        page.set_viewport_size({"width":w,"height":844})
        page.click("#after")
        page.click("#deform")
        require(page.evaluate("document.body.scrollWidth<=innerWidth") and pressed(page,"#deform")
                and page.locator("#overlap-note").is_visible(),"portrait")
    page.click("[data-layer=soleus] .solo")
    require([p["id"] for p in state(page)["layers"] if p["visible"]]==["soleus"],"solo SOL")
    page.click("#all")
    page.set_viewport_size({"width":1024,"height":768})
    page.click('[data-view="back"]')
    for t in (0,1.071,2.25,3.467,4.5):
        page.evaluate("t=>displayTest.seek(t)",t)
        a = state(page)
        page.click("#bones")
        b = state(page)
        require(not any(p["visible"] for p in b["layers"]) and camera_key(a)==camera_key(b),"bones only")
        page.click("#all")
    page.keyboard.press("Home")
    page.click("#next")
    require(state(page)["index"]==1,"next")
    page.click("#prev")
    require(state(page)["time"]==0,"prev")
    page.click("#speed")
    require(state(page)["speed"]==.5,"half speed")
    page.evaluate("displayTest.watch()")
    page.click("#play")
    end=time.monotonic()+60
    while not page.evaluate("!!window.playError || window.playSamples.at(-1)?.t===4.5"):
        require(time.monotonic()<end,"Play did not finish")
        page.wait_for_timeout(150)
    require(not page.evaluate("playError"),"Play observation "+str(page.evaluate("playError")))
    natural = page.evaluate("playSamples")
    require(any(r["alpha"]>0 for r in natural) and any(2<=r["t"]<=2.5 for r in natural)
            and natural[-1]["t"]==4.5 and not state(page)["playing"]
            and state(page)["matrices"]==start["matrices"],"natural Play / return")
    for k in MEMBERS:
        require(len({r["profile"]["bellies"][k]["scale"] for r in natural})>1,"Play radius "+k)
    page.click("#speed")
    page.click("#speed")
    return natural


def mid(a,b):
    return ((a["holdUntil"] or a["t"])+b["t"])/2


def locations(model,quick):
    frames=model["frames"]
    for i, f in enumerate(frames):
        if quick and i not in SAMPLE_KEYS:
            continue
        yield "key", i, f["t"]
        if i==154:
            for t in (2.025,2.25,2.49,2.5):
                yield "hold",i,t
        if i+1<len(frames):
            yield "middle", i, mid(f,frames[i+1])


def unpack(table,dtype,width):
    return {k:np.frombuffer(base64.b64decode(v,validate=True),dtype).reshape(-1,width) for k,v in table.items()}


def midpoint_error(row,frames):
    # Same polar-factor comparison as A/B, on the actual matrices.
    i = row["index"]
    peak = 0.
    for k, body in enumerate(base.BODIES):
        x,y = [np.reshape(f["matrices"][k],(4,4),order="F") for f in frames[i:i+2]]
        avg = (x+y)/2
        if not np.array_equal(x,y):
            a,b = [np.linalg.norm(m[:3,:3],axis=0) for m in (x,y)]
            u,_,vt = np.linalg.svd((x[:3,:3]/a+y[:3,:3]/b)/2)
            avg[:3,:3]=(u@vt)*((a+b)/2)
        peak=max(peak,float(np.max(abs(avg-np.reshape(row["right"][body],(4,4),order="F")))))
    return peak


def mesh_volume(positions,triangles):
    a,b,c=(positions.astype(float)-positions[0])[triangles].transpose(1,0,2)
    return float(np.einsum("ij,ij->",a,np.cross(b,c))/6)


def rim(points,changed):
    def ring(k):
        offset=1+32*(changed[k]["capIndex"]-1)
        return set(map(tuple,points[k][offset:offset+32]))
    edge=ring("achilles")
    require(len(edge)==32 and set.union(*(ring(k) for k in MEMBERS))>=edge and
            all(len(edge & ring(k))==(17 if k=="soleus" else 9) for k in MEMBERS),"shared displayed rim")


def sweep(page,model,keys,quick,contacts):
    rows,world = [],[]
    indices,first,held=None,None,None
    peak=0.
    for kind,i,t in locations(model,quick):
        freeze=(kind,i) in {("key",77),("key",154),("middle",77),("middle",154)}
        r=page.evaluate("opts=>displayTest.sample(opts)",dict(t=t,key=i if kind=="key" else None,pack=True,indices=indices is None,freeze=freeze))
        r["kind"]=kind
        require(r["index"]==i and (kind=="middle" or r["t"]==t),"slider/step time "+str((kind,i,r["index"],r["t"],t)))
        r["requested"]=t
        if kind=="middle":
            require(0<r["alpha"]<1 and r["source"]=="interpolated-pose","off-key")
            peak=max(peak,midpoint_error(r,model["frames"]))
        else:
            require(r["alpha"]==0 and r["source"]=="python-key" and
                    {**r["profile"],"t":keys[i]["t"]}==keys[i] and
                    list(r["right"].values())==model["frames"][i]["matrices"],"exact Python key and matrices")
        if indices is None:
            indices=unpack(r["indices"],"<u4",3)
        del r["indices"]
        pos=unpack(r.pop("positions"),"<f4",3)
        require(all(np.isfinite(p).all() for p in pos.values()),"finite vertices")
        for k in CHAIN:
            item = r["changed"][k]
            item["mesh"] = mesh_volume(pos[k],indices[k])
            require(item["mesh"]>0, "nonpositive signed volume "+k)
        rim(pos,r["changed"])
        if i==0 and kind=="key":
            first=pos
        if i==154 and kind=="key":
            held=pos
        if kind=="hold" or t==4.5:
            control=first if t==4.5 else held
            require(all(np.array_equal(pos[k],control[k]) for k in pos),"mesh hold / exact return")
        if kind!="hold":
            rows.append(r)
            if contacts:
                world.append(pos)
        if len(rows)%12==0:
            page.evaluate("""async ()=>{const gl=document.querySelector('canvas').getContext('webgl2');
                 gl.finish(); await new Promise(requestAnimationFrame); if(gl.isContextLost()) throw Error('context lost');}""")
        if kind=="key" and i%50==0:
            print("C key",i,"observations",len(rows),flush=True)
    return rows,indices,world,peak

def compare_producer(rows, original_html):
    # A *secondary* invocation only. These derived matrices are the locally
    # observed interpolated poses, never presented as the original motion blob.
    docs={"frames":[{"t":r["t"],"bones_right":r["right"]} for r in rows]}
    raw,_=bundle.run_claude(bundle.pinned(bundle.PRODUCER),original_html,base.compact(docs))
    reference=json.loads(raw)["rows"]
    errors={"pointsM":0.,"radiiM":0.,"scale":0.}
    def compare(a,b,name):
        x,y=np.asarray(a),np.asarray(b)
        errors[name]=max(errors[name],float(np.max(abs(x-y))))
        # Existing visual mesh precision. No new biological error budget.
        require(np.array_equal(x.astype("<f4"),y.astype("<f4")), "draw precision vs Python "+name)
    for r, ref in zip(rows,reference,strict=True):
        posed=r["profile"]
        for k in ("join","heel"):
            compare(posed[k],ref[k],"pointsM")
        for k in MEMBERS:
            for field,metric in (("points","pointsM"),("radii","radiiM"),("scale","scale")):
                compare(posed["bellies"][k][field],ref["bellies"][k][field],metric)
    return dict(poses=len(rows),maxAbs=errors)


def frustum(p):
    areas=np.prod(np.asarray(p["radii"]),axis=1)*np.pi
    heights=np.linalg.norm(np.diff(np.asarray(p["points"]),axis=0),axis=1)
    return float(heights @ (areas[:-1]+np.sqrt(areas[:-1]*areas[1:])+areas[1:])/3)


def limits(values):
    a=np.array(list(values))
    return [float(a.min()),float(a.max())]


def stats(rows, model):
    f0=model["frames"][0]
    m={key:np.array(x).reshape(4,4).T for key,x in zip(base.BODIES,f0["matrices"],strict=True)}
    v0={}
    for k in MEMBERS:
        p=model["layer"]["profiles"][k]
        v0[k]=frustum(dict(points=[(m[g["body"]]@np.r_[g["local"],1])[:3] for g in p],
                           radii=[g["radii"] for g in p]))
    def summary(observations):
        def observed(k,field):
            return np.array([r["changed"][k][field] for r in observations])
        result=dict(n=len(observations),Bmm=limits(observed("achilles","rawMm")),
                    Cmm=limits(1000*np.linalg.norm(np.subtract(r["profile"]["join"],r["profile"]["heel"]))
                               for r in observations),layers={})
        for k in CHAIN:
            start=rows[0]["changed"][k]
            v,b=observed(k,"mesh"),observed(k,"baseline")
            layer=result["layers"][k]=dict(
                BmeshChangePct=limits(100*(b/start["baseline"]-1)),
                CmeshChangePct=limits(100*(v/start["mesh"]-1)))
            if k in MEMBERS:
                a=np.array([frustum(r["profile"]["bellies"][k]) for r in observations])
                layer.update(maxFrustaAbsRel=float(np.max(abs(a/v0[k]-1))),
                    meshMinusFrustaPct=limits(100*(v/a-1)),
                    scales=limits(r["profile"]["bellies"][k]["scale"] for r in observations))
        return result
    frozen=[]
    for r in rows:
        if "frozen" in r["changed"][MEMBERS[0]]:
            frozen.append(dict(sample=r["kind"],leftKey=r["index"],seconds=r["t"],
                vsDynamicMeshPct={k:100*(r["changed"][k]["frozen"]/r["changed"][k]["mesh"]-1) for k in MEMBERS}))
    require(len(frozen)==4,"negative control coverage")
    return dict(keys=summary([r for r in rows if r["kind"]=="key"]),
                midpoints=summary([r for r in rows if r["kind"]=="middle"]),freeze=frozen)


def run(args):
    result={"sha256":sha(args.zip.read_bytes()),"quick":args.quick}
    with TemporaryDirectory() as root:
        old, dest = Path(root)/"AB",Path(root)/"ABC"
        old.mkdir()
        dest.mkdir()
        model,keys,html=inspect(args.zip,args.ab,dest,old)
        print("A/B source, Git objects, 309 right poses, producer and archive verified",flush=True)
        errors=[]
        with sync_playwright() as p:
            browser=p.chromium.launch(executable_path=os.getenv("CHROMIUM","/usr/bin/chromium"),
                                      args=["--use-angle=swiftshader","--enable-unsafe-swiftshader"])
            result["chromium"]=browser.version
            with serve(old) as url:
                page=open_page(browser,url,errors)
                original={(mode,t):fingerprint(page,mode,t) for mode in ("before","after") for t in BASELINE_TIMES}
                page.close()
            with serve(dest) as url:
                page=open_page(browser,url,errors)
                natural=controls(page,model,original)
                result.update(naturalPlayObservations=len(natural),rightHashes=21,ABFingerprints=len(original))
                print("A/B fingerprints and Play",len(natural),"observations. Controls, hold, return verified",flush=True)
                rows,ix,pos,peak=sweep(page,model,keys,args.quick,args.contacts)
                result.update(maxMidpointMatrixAbs=peak,heldSamples=4,unchangedLayers=len(rows)*6,
                              maxSliderTimeDifferenceS=max(abs(r["t"]-r["requested"]) for r in rows),
                              maxAlphaDifference=max(abs(r["alpha"]-.5) for r in rows if r["kind"]=="middle"))
                require(page.evaluate("getMuscle04BoneHashes()")=={m["id"]:m["sha256"] for m in model["meshes"]},
                        "bone hashes after replay")
                page.close()
            browser.close()
        require(not errors,"browser errors or unexpected requests "+str(errors)[:300])
        result.update(unexpectedRequests=0,browserErrors=0)
        result["secondaryPython"]=compare_producer([rows[0]]+[r for r in rows if r["kind"]=="middle"]+natural,html)
        result["diagnostic"]=stats(rows,model)
        print("Producer differential and frozen-radius controls complete",flush=True)
        if args.contacts:
            from interactions import scan
            result["interactions"]=scan(model,rows,ix,pos)
    return result


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("zip",type=Path)
    p.add_argument("--ab",type=Path,required=True,help="exact private A/B ZIP")
    p.add_argument("--quick",action="store_true",help="sample the key and midpoint sweep")
    p.add_argument("--contacts",action="store_true",help="also screen the four changed shells against bones and neighbors")
    os.umask(0o077)
    print(json.dumps(run(p.parse_args()),allow_nan=False))
