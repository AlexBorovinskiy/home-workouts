"""Screen POP against the original surfaces. Never compare two old surfaces."""
from collections import Counter

import numpy as np
import vtk

from build_pop import POP, bp, require
from screen import Bone, bounds, closed_component, contains, contacts, inside, poly, probe


class Screen:
    def __init__(self, model, faces, world):
        probe()  # synthetic crossings, both nestings and separated boxes
        self.bones = [Bone(row) for row in model["meshes"]]
        self.old = bp.LAYER_IDS
        require(len(self.old) == 12 and len(self.bones) == 21 and POP not in self.old, "pair inventory")
        self.faces = faces
        for name, ix in faces.items():
            closed_component(poly(world[name], ix.ravel()), ix, len(world[name]))
        self.counts = {"key": Counter(), "half": Counter()}
        self.bone_hits = Counter()
        self.neighbor_hits = Counter()

    def sample(self, mid, poses, world):
        seen = self.counts["half" if mid else "key"]
        seen["samples"] += 1
        # Compare to each bone in the bone's local frame. Retain scales.
        cache = {}
        for bone in self.bones:
            m = poses[bone.body]
            if bone.body not in cache:
                v = (world[POP] - m[:3, 3]) @ np.linalg.inv(m[:3, :3]).T
                cache[bone.body] = (v, bounds(v), None)
            v, box, shape = cache[bone.body]
            seen["bonePairs"] += 1
            if np.any((box[0] > bone.box[1]) | (bone.box[0] > box[1])):
                continue
            seen["boneNarrow"] += 1
            if shape is None:
                shape = poly(v, self.faces[POP].ravel())
                cache[bone.body] = (v, box, shape)
            hit = bone.hit(shape, box)
            if hit:
                self.bone_hits[bone.name + "/" + hit] += 1
        # Both surfaces closed and connected. If the surfaces do not
        # intersect, any overlap must be containment in one direction.
        pop = poly(world[POP].astype(float), self.faces[POP].ravel())
        pbox = bounds(world[POP])
        for name in self.old:
            seen["neighborPairs"] += 1
            other = poly(world[name].astype(float), self.faces[name].ravel())
            hits = contacts(pop, other)
            if hits is None:
                continue
            seen["neighborNarrow"] += 1
            obox = bounds(world[name])
            if len(hits):
                self.neighbor_hits[name+"/surface"] += 1
            elif contains(pbox, obox) and inside(pop, world[name][0]):
                self.neighbor_hits[name+" inside POP"] += 1
            elif contains(obox, pbox) and inside(other, world[POP][0]):
                self.neighbor_hits["POP inside "+name] += 1

    def summary(self):
        for count in self.counts.values():
            require(count["samples"]*21 == count["bonePairs"] and
                    count["samples"]*12 == count["neighborPairs"], "pair coverage")
        return dict(vtk=vtk.vtkVersion.GetVTKVersion(), counts=self.counts,
                    boneHits=self.bone_hits, neighborHits=self.neighbor_hits)
