"""Localize C belly/neighbor findings away from the common closing transition.

Run after the integrated screen. This samples vertices, not material points,
clearance, minimum separating translation, contact mechanics or continuous time.
"""
import argparse
from itertools import combinations
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import numpy as np
from playwright.sync_api import sync_playwright

from package import MEMBERS, require, sha
from verify import inspect, mid, open_page, serve
import screen


def winding(triangles, point):
    # Oriented solid angle over the closed triangular boundary, in turns.
    a,b,c=(triangles-point).transpose(1,0,2)
    n=lambda x: np.linalg.norm(x,axis=1)
    dot=lambda x,y: np.einsum("ij,ij->i",x,y)
    x,y,z=map(n,(a,b,c))
    den=x*y*z+dot(a,b)*z+dot(a,c)*y+dot(b,c)*x
    return float(np.sum(np.arctan2(dot(a,np.cross(b,c)),den))/(2*np.pi))


def witness(surface,triangles,vertices):
    # The greatest negative signed distance at the sampled vertices is
    # checked independently for containment by the target's winding number.
    signed=screen.vtk.vtkImplicitPolyDataDistance()
    signed.SetInput(surface)
    distances=np.array([signed.EvaluateFunction(p) for p in vertices])
    require(np.all(np.isfinite(distances)),"invalid distance")
    i=np.argmin(distances)
    if distances[i]>=0:
        return None
    w=winding(triangles,vertices[i])
    return dict(inside=bool(abs(round(w))==1),winding=w,distanceMm=float(-1000*distances[i]))


def measure(parts):
    positions={k:np.reshape(parts[k]["position"],(-1,3)).astype(float) for k in MEMBERS}
    faces={k:np.reshape(parts[k]["index"],(-1,3)) for k in MEMBERS}
    shells={}
    for k in MEMBERS:
        surface=screen.poly(positions[k],faces[k].ravel())
        screen.closed_component(surface,faces[k],len(positions[k]))
        shells[k]=surface
    found={}
    for a,b in combinations(MEMBERS,2):
        for src,dst in ((a,b),(b,a)):
            # geometry.js: start=count-9, capIndex=count-1, synthetic
            # replacement rings start+1..capIndex and the fan tip omitted.
            last_original=parts[src]["capIndex"]-8
            samples=positions[src][:1+32*last_original]
            w=witness(shells[dst],positions[dst][faces[dst]],samples)
            if w is not None:
                found[src+" inside "+dst]=w
    return found


def run(archive,original):
    result={"sha256":sha(archive.read_bytes()),"samples":[]}
    with TemporaryDirectory() as temp:
        root=Path(temp)
        old=root/"baseline"
        old.mkdir()
        model,_,_=inspect(archive,original,root,old)
        f=model["frames"]
        moments=[0,mid(f[77],f[78]),2.25,mid(f[154],f[155]),3.5]
        errors=[]
        with sync_playwright() as pw, serve(root) as url:
            browser=pw.chromium.launch(executable_path=os.getenv("CHROMIUM","/usr/bin/chromium"),
                                       args=["--use-angle=swiftshader","--enable-unsafe-swiftshader"])
            page=open_page(browser,url,errors)
            for t in moments:
                r=page.evaluate("""t=>{
                    displayTest.seek(t);
                    const s=getMuscle04State(true);
                    if(s.version!=='v2-deform') throw Error('expected C');
                    const parts=Object.fromEntries(s.layers.filter(x=>s.shared.achilles.members.includes(x.id))
                           .map(({id,position,index,capIndex})=>[id,{position,index,capIndex}]));
                    return {t:s.time,index:s.index,parts};
                }""",t)
                r["vertices"]=measure(r.pop("parts"))
                result["samples"].append(r)
            browser.close()
        require(not errors,"browser issue")
    return result


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("zip",type=Path)
    p.add_argument("--ab",type=Path,required=True)
    args=p.parse_args()
    os.umask(0o077)
    print(json.dumps(run(args.zip,args.ab),allow_nan=False))
