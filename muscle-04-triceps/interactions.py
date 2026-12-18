"""Discrete view of changed C surfaces only. No fitting, response or material tracking."""
from collections import Counter
from itertools import combinations
import numpy as np

from package import base, CHAIN, require
import screen  # Unmodified MUSCLE-04 VTK predicates, including common-plane classification.


def scan(model,rows,ix,positions):
    screen.probe()
    for k,xyz in positions[0].items():
        screen.closed_component(screen.poly(xyz,ix[k].ravel()),ix[k],len(xyz))
    bones=[screen.Bone(row) for row in model["meshes"]]
    changed=set(CHAIN)
    neighbors=[(a,b) for a,b in combinations(base.LAYERS,2) if {a,b}&changed]
    bone_hits,other,plane,nesting=Counter(),Counter(),Counter(),Counter()
    max_extent={}
    bone_pairs=neighbor_pairs=bone_narrow=0
    layer=model["layer"]
    for number,(r,world) in enumerate(zip(rows,positions,strict=True)):
        for body in base.BODIES:
            m=np.reshape(r["right"][body],(4,4),order="F")
            inv=np.linalg.inv(m[:3,:3]).T
            candidates=[b for b in bones if b.body==body]
            for k in CHAIN:
                local=(world[k]-m[:3,3])@inv
                box=screen.bounds(local)
                shell=None
                for bone in candidates:
                    bone_pairs+=1
                    if np.any((box[0]>bone.box[1]) | (bone.box[0]>box[1])):
                        continue
                    bone_narrow+=1
                    if shell is None:
                        shell=screen.poly(local,ix[k].ravel())
                    hit=bone.hit(shell,box)
                    if hit:
                        bone_hits[f"{k}/{bone.name}/{hit}"]+=1

        shells={k:screen.poly(v,ix[k].ravel()) for k,v in world.items()}
        bounds={k:screen.bounds(v) for k,v in world.items()}
        join=np.asarray(r["profile"]["join"])
        sample={"matrices":[r["right"]["tibia"]],
                "layers":[{"id":"achilles","controls":[join],"position":world["achilles"]}]}
        rot=np.reshape(r["right"]["tibia"],(4,4),order="F")[:3,:3]
        normal=np.cross(rot@layer["lateralLocal"],rot@layer["posteriorLocal"])
        normal/=np.linalg.norm(normal)
        for a,b in neighbors:
            neighbor_pairs+=1
            hits=screen.contacts(shells[a],shells[b])
            if hits is None:
                continue
            pair=a+"/"+b
            if not len(hits):
                for outer,inner in ((a,b),(b,a)):
                    if (screen.contains(bounds[outer],bounds[inner]) and
                            screen.inside(shells[outer],shells[inner].GetPoint(0))):
                        nesting[inner+" in "+outer]+=1
            elif {a,b}<=changed and screen.is_transition(hits,sample,layer):
                plane[pair]+=1
            else:
                other[pair]+=1
                if {a,b}<=changed:
                    # Signed plane distance describes WHERE the intersection
                    # was observed, not penetration depth or tissue slip.
                    d=float(np.max(np.abs((hits-join)@normal))*1000)
                    max_extent[pair]=max(max_extent.get(pair,0),d)
        if number%75==0 or number==len(rows)-1:
            print("Discrete C screen",number+1,"bone pairs",bone_pairs,"bone hits",sum(bone_hits.values()),
                  "neighbor pairs",neighbor_pairs,flush=True)
    require(bone_pairs==len(rows)*len(CHAIN)*21 and neighbor_pairs==len(rows)*30,"screen coverage")
    return dict(vtk=screen.vtk.vtkVersion.GetVTKVersion(),samples=len(rows),
                bonePairs=bone_pairs,boneNarrow=bone_narrow,boneFindings=bone_hits,
                neighborPairs=neighbor_pairs,commonPlaneOnly=plane,otherSurface=other,
                nestedIfNoSurfaceHit=nesting,chainOffPlaneLocationMaxMm=max_extent)
