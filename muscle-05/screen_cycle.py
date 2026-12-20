"""Private, author-side sampled incidence screen on exact B key matrices.

Uses the same JavaScript shape function as the viewer. No rasterization, no
interpolation claim, no inferred fascia or continuous clearance certificate.
Only scalar summaries go to stdout. Does not write meshes or screenshots.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess

import numpy as np

from fit import fit
from screen import Field, UnusableStencil, closed_topology, other_layer_depth, sections
from seek2 import FEMUR, PATELLA, Seek2, encode, require, xform


HERE = Path(__file__).resolve().parent
SLOTS = (19,20,0,1,107,127,128,40,41,21,22)


def vertices(recipe,poses):
    pair = poses[:,[FEMUR,PATELLA]].swapaxes(-1,-2).reshape(len(poses),2,16)
    run = subprocess.run(["node",str(HERE/"stream.cjs")],
                         input=encode(dict(recipe=recipe,poses=pair.tolist())),
                         capture_output=True,timeout=240)
    require(run.returncode==0,"JavaScript surface evaluation failed")
    header,raw=run.stdout.split(b"\n",1)
    meta=json.loads(header)
    require(meta["members"]==[m["id"] for m in recipe["members"]],"shape identity")
    n=meta["rings"]*meta["sides"]+2
    meta["faces"]=closed_topology(meta.pop("index"),n)
    data=np.frombuffer(raw,dtype=np.float32).reshape(len(poses),len(meta["members"]),n,3)
    require(np.isfinite(data).all(),"non-finite display position")
    return meta,data


def inspect_parts(recipe,poses,meta,data):
    # Frame-local vertices, followed by the exact frame-to-world movement.
    world=poses[:,FEMUR] @ np.asarray(recipe["frame"]).reshape(4,4).T
    out=[]
    for j,item in enumerate(recipe["members"]):
        pts=data[:,j]
        end=pts[:,-1,:]
        want=np.einsum("ijk,k->ij",poses[:,PATELLA],np.r_[item["cap"],1.])[:,:3]
        got=np.einsum("ijk,ik->ij",world[:,:3,:3],end)+world[:,:3,3]
        # Float32 storage tolerance only. No tissue accuracy claim.
        require(np.max(np.abs(want-got))<1e-6,"patellar guide moved off its parent")
        require(np.array_equal(pts[0],pts[-1]),"display return mismatch")
        if len(pts)==571:
            require(np.array_equal(pts[:285],pts[-1:285:-1]),"unequal display at paired keys")
        # Fixed authored stations and Hermite transition rings have different
        # motion. Never identify a moving transition as main-belly deformation.
        rings=pts[:,:-2].reshape(len(pts),meta["rings"],meta["sides"],3)
        change=np.any(rings!=rings[0],axis=(0,2,3))
        junction=(len(item["body"])-1)*meta["subdivisions"]
        end_fixed=junction-meta["subdivisions"]
        require(not np.any(change[:end_fixed+1]) and not change[junction],
                "unexpected local motion in fixed sections")
        scope=dict(fixedThroughRing=end_fixed,finalFixedStationRing=junction,
                   movingBlendRings=int(change[end_fixed+1:junction].sum()),
                   movingDistalRings=int(change[junction+1:].sum()))
        series=[sections(p,meta["sides"]) for p in pts]
        jumps=np.linalg.norm(np.diff(pts,axis=0),axis=-1).max(axis=-1)
        out.append(dict(id=item["id"],ownParent=True,returnExact=True,localMotion=scope,
                        reversedKeys=sum(s["reversed"]>0 for s in series),
                        maxReversedTriangles=max(s["reversed"] for s in series),
                        degenerateKeys=sum(s["degenerate"]>0 for s in series),
                        maxFemorallyRelativeStepMm=round(1e3*float(jumps.max()),1),
                        stepEndKey=int(jumps.argmax()+1),
                        minOppositeSpanMm=round(min(s["minOppositeSpanMm"] for s in series),1),
                        maxEdgeMm=round(max(s["maxEdgeMm"] for s in series),1)))
    return world,out


def screen_support(faces,transforms,data,parts):
    field=Field(faces)
    results=[]
    for j,item in enumerate(parts):
        peaks=[]
        closest=None
        high=0.
        for i,m in enumerate(transforms):
            probes=xform(m,data[i,j])
            depths=field.screen(probes)
            spot=int(depths.argmax())
            d=float(depths[spot])
            peaks.append(d)
            if d>high:
                high=d
                closest=probes[spot]
        worst=int(np.argmax(peaks))
        # Review triage only. Grid distance is not a measured penetration.
        flagged=np.flatnonzero(np.asarray(peaks)>field.step*3.1)
        result=dict(id=item["id"],flaggedKeys=len(flagged),
                    peakGridInteriorMm=round(high*1000,1))
        if closest is not None:
            result.update(peakKey=worst,
                          nearestTriangleUnsignedMm=round(field.nearest(closest)*1e3,1))
        results.append(result)
    return results


def screen_peers(meta,data):
    """Triage broad overlap in both directions. Counts include identical return keys."""
    ids=meta["members"]
    midpoint=len(data)//2
    require(len(data)%2==1 and np.array_equal(data[:midpoint],data[-1:midpoint:-1]),
            "peer screen requires paired keys")
    depth=np.zeros((len(data),len(ids),len(ids)))
    for i,pose in enumerate(data[:midpoint+1]):
        for j,surface in enumerate(pose):
            peers=[k for k in range(len(ids)) if k!=j]
            if not peers:
                continue
            samples=other_layer_depth(surface,meta["faces"],pose[peers])
            depth[i,j,peers]=samples.reshape(len(peers),-1).max(axis=1)
    depth[midpoint+1:]=depth[midpoint-1::-1]
    results=[]
    for j,name in enumerate(ids):
        for k,probe in enumerate(ids):
            if j==k:
                continue
            inside=depth[:,j,k]
            results.append(dict(surface=name,probes=probe,peakInteriorMm=round(1000*float(inside.max()),1),
                                peakKey=int(inside.argmax()) if inside.max()>0 else None,
                                keysOver6mm=int(np.sum(inside>.006))))
    return results


def check(path,kinematics_only=False):
    model=Seek2(path)
    recipe=fit(model)
    meta,points=vertices(recipe,model.poses)
    frame,parts=inspect_parts(recipe,model.poses,meta,points)
    review=peers=None
    scope="key vertices only, no bone or peer screen, no independent QA"
    if not kinematics_only:
        scope="key vertices, 2 mm bone stencil and closed-layer distances, no continuous clearance or QA"
        review={}
        for i in SLOTS:
            relative=np.linalg.solve(model.poses[:,i],frame)
            try:
                review[str(i)]=screen_support(model.local(i),relative,points,parts)
            except UnusableStencil:
                review[str(i)]={"unresolved":"no usable stencil, inspect this surface separately"}
        peers=screen_peers(meta,points)
    return dict(keys=len(points),verticesPerKey=int(np.prod(points.shape[1:3])),
                parts=parts,supports=review,peerSamples=peers,scope=scope)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    cli.add_argument("seek2",type=Path)
    cli.add_argument("--kinematics-only",action="store_true",help="omit the VTK bone and peer screens")
    args=cli.parse_args()
    print(json.dumps(check(args.seek2,args.kinematics_only),sort_keys=True,allow_nan=False))
