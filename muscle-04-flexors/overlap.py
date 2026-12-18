"""Optional discrete screen of web player triangles involving a new shell only."""
from collections import Counter
from itertools import combinations

import numpy as np
import vtk

from package import LAYER_IDS, flexors, require
from screen import Bone, bounds, closed_component, contains, contacts, inside, poly, probe


class Screen:
    """Reuse the original c06 filters, first testing them on synthetic boxes."""
    def __init__(self, model, faces, world):
        probe()
        self.bones = [Bone(row) for row in model["meshes"]]
        self.pairs = [(a, b) for a, b in combinations(LAYER_IDS, 2)
                      if a in flexors.ADDED or b in flexors.ADDED]
        require(len(self.pairs) == len(self.bones) == 21, "pair inventory")
        self.faces = faces
        for name, ix in faces.items():
            closed_component(poly(world[name], ix.ravel()), ix, len(world[name]))
        self.counts = {"key": Counter(), "half": Counter()}
        self.bone_hits = Counter()
        self.neighbor_hits = Counter()

    def sample(self, mid, poses, world):
        seen = self.counts["half" if mid else "key"]
        seen["samples"] += 1
        # Narrow phase in each bone's own coordinate system. Invert the
        # rendered matrix with its original scales, never assume unit axes.
        cache = {}
        for bone in self.bones:
            m = poses[bone.body]
            for name in flexors.ADDED:
                key = (bone.body, name)
                if key not in cache:
                    v = (world[name] - m[:3, 3]) @ np.linalg.inv(m[:3, :3]).T
                    cache[key] = (v, bounds(v), None)
                v, box, shape = cache[key]
                seen["bonePairs"] += 1
                if np.any((box[0] > bone.box[1]) | (bone.box[0] > box[1])):
                    continue
                seen["boneNarrow"] += 1
                if shape is None:
                    shape = poly(v, self.faces[name].ravel())
                    cache[key] = (v, box, shape)
                hit = bone.hit(shape, box)
                if hit:
                    self.bone_hits[f"{name}/{bone.name}/{hit}"] += 1
        # Test all new/old and the one new/new pair. No old/old micro-gap retest.
        shapes = {k: poly(v.astype(float), self.faces[k].ravel()) for k, v in world.items()}
        boxes = {k: bounds(v) for k, v in world.items()}
        for a, b in self.pairs:
            seen["neighborPairs"] += 1
            hits = contacts(shapes[a], shapes[b])
            if hits is None:
                continue
            seen["neighborNarrow"] += 1
            if len(hits):
                self.neighbor_hits[f"{a}/{b}/surface"] += 1
            elif contains(boxes[a], boxes[b]) and inside(shapes[a], world[b][0]):
                self.neighbor_hits[f"{b} inside {a}"] += 1
            elif contains(boxes[b], boxes[a]) and inside(shapes[b], world[a][0]):
                self.neighbor_hits[f"{a} inside {b}"] += 1

    def summary(self):
        for count in self.counts.values():
            require(count["samples"] * 42 == count["bonePairs"] == 2*count["neighborPairs"],
                    "pair coverage")
        return dict(vtk=vtk.vtkVersion.GetVTKVersion(), counts=self.counts,
                    boneHits=self.bone_hits, neighborHits=self.neighbor_hits)
