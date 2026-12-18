"""Author's discrete screen of browser triangles. No contact mechanics or clearance inference."""
from base64 import b64encode
from itertools import combinations
import sys

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
import vtk

from build import BODIES, EDGE, LAYERS, OLD, require, unpack, sha

sys.path.insert(0,str(OLD))
from contacts import contacts, poly  # Same zero-tolerance triangle filter as MUSCLE-03.


def bounds(points):
    return np.array([points.min(axis=0), points.max(axis=0)])


def closed_component(surface, faces, n):
    require(vtk.vtkSelectEnclosedPoints.IsSurfaceClosed(surface), "open input to containment check")
    edges = faces.ravel(), np.roll(faces, -1, axis=1).ravel()
    graph = coo_matrix((np.ones(edges[0].size, dtype=bool), edges), shape=(n,n))
    require(connected_components(graph, directed=False, return_labels=False)==1,
            "cannot use one witness for a disconnected mesh")


def inside(surface, point):
    test = vtk.vtkSelectEnclosedPoints()
    test.SetTolerance(0)
    test.Initialize(surface)
    result = bool(test.IsInsideSurface(*point))
    test.Complete()
    return result


def contains(a,b):
    return bool(np.all(a[0] <= b[0]) and np.all(a[1] >= b[1]))


class Bone:
    """Cache the heavy static surface in its local frame."""
    def __init__(self, row):
        self.name = row["id"]
        self.body = row["body"]
        xyz,ix = unpack(row)
        self.surface = poly(xyz.astype(float), ix.ravel())
        closed_component(self.surface, ix, len(xyz))
        self.box = bounds(xyz)
        self.detector = vtk.vtkCollisionDetectionFilter()
        self.detector.SetInputData(0,self.surface)
        for k in (0,1):
            self.detector.SetMatrix(k,vtk.vtkMatrix4x4())
        self.detector.SetCollisionModeToFirstContact()
        self.detector.SetCellTolerance(0)
        self.detector.SetBoxTolerance(0)
        self.detector.SetNumberOfCellsPerNode(8)

    def hit(self, surface, box):
        self.detector.SetInputData(1,surface)
        self.detector.Update()
        if self.detector.GetNumberOfContacts():
            return "surface"
        # Without an intersection, two connected closed boundaries can only
        # overlap by nesting. Test each possible nesting in a common frame.
        if contains(self.box,box) and inside(self.surface,surface.GetPoint(0)):
            return "shell inside bone"
        if contains(box,self.box) and inside(surface,self.surface.GetPoint(0)):
            return "bone inside shell"
        return None


def probe():
    """Independent of the private archive. Check both nesting directions."""
    p = np.array([[-1,-1,-1],[1,-1,-1],[1,1,-1],[-1,1,-1],
                  [-1,-1,1],[1,-1,1],[1,1,1],[-1,1,1]],dtype="<f4")
    ix = np.asarray([(0,3,2),(0,2,1),(4,5,6),(4,6,7),(0,1,5),(0,5,4),
                     (1,2,6),(1,6,5),(2,3,7),(2,7,6),(3,0,4),(3,4,7)],dtype="<u2")
    dummy = dict(id="box",body="test",xyz=b64encode(p.tobytes()),faces=b64encode(ix.tobytes()),
                 width=2,vertices=ix.size,sha256=sha(p[ix].tobytes()))
    bone = Bone(dummy)
    for q,kind in ((p+.5,"surface"),(p*.5,"shell inside bone"),(p*1.5,"bone inside shell"),
                   (p+3,None),(p+[.1,.15,1.8],"surface")):
        require(bone.hit(poly(q.astype(float),ix.ravel()),bounds(q))==kind,"box probe "+str(kind))


def bone_screen(model, positions, indices):
    bones = [Bone(row) for row in model["meshes"]]
    report = dict(keys=0, pairs=0, narrowPhase=0, nestingProbes=0, findings=[])
    for k,(frame,world) in enumerate(zip(model["frames"],positions,strict=True)):
        report["keys"] += 1
        for body, column in zip(BODIES,frame["matrices"],strict=True):
            mat = np.reshape(column,(4,4),order="F")
            inv = np.linalg.inv(mat[:3,:3]).T
            members = [b for b in bones if b.body==body]
            for name in LAYERS:
                # Keep the browser's actual Float32 mesh. Invert the verified
                # body matrix in double precision, including non-unit scales.
                pts = (world[name] - mat[:3,3]) @ inv
                box = bounds(pts)
                shell = None
                for bone in members:
                    report["pairs"] += 1
                    if np.any((box[0]>bone.box[1]) | (bone.box[0]>box[1])):
                        continue
                    report["narrowPhase"] += 1
                    if shell is None:
                        shell = poly(pts,indices[name].ravel())
                    if contains(bone.box,box) or contains(box,bone.box):
                        report["nestingProbes"] += 1
                    hit = bone.hit(shell,box)
                    if hit:
                        report["findings"].append((k,name,bone.name,hit))
        if k%50==0 or k==len(positions)-1:
            print("bone screen key",k,"pairs",report["pairs"],"findings",len(report["findings"]),flush=True)
    return report


def is_transition(hits, sample, layer):
    # Only describe whether VTK contact coordinates are consistent with the
    # drawn plane. Bound roundoff by the actual rounded rim plus rounding of
    # VTK's reported point. This is not a general overlap allowance.
    tendon = next(p for p in sample["layers"] if p["id"]=="achilles")
    join = np.array(tendon["controls"][0])
    rot = np.reshape(sample["matrices"][0],(4,4),order="F")[:3,:3]
    n = np.cross(rot@layer["lateralLocal"], rot@layer["posteriorLocal"])
    n /= np.linalg.norm(n)
    rim = np.reshape(tendon["position"],(-1,3))[1:33]
    err = np.max(abs((rim-join)@n))
    rounding = np.abs(np.spacing(hits)) @ abs(n)
    return np.all(abs((hits-join)@n) <= err+rounding)


def sampled_neighbors(layer, samples):
    report = dict(keys=[s["index"] for s in samples],pairs=0,narrowPhase=0,
                  commonPlaneOnly=0,otherSurfacePairs=[])
    group = {*EDGE["members"], "achilles"}
    for sample in samples:
        shells = {d["id"]:poly(np.reshape(d["position"],(-1,3)).astype(np.float32),d["index"])
                  for d in sample["layers"]}
        for a,b in combinations(shells,2):
            report["pairs"] += 1
            hits = contacts(shells[a],shells[b])
            if hits is None:
                continue
            report["narrowPhase"] += 1
            if len(hits):
                if {a,b} <= group and is_transition(hits,sample,layer):
                    report["commonPlaneOnly"] += 1
                else:
                    report["otherSurfacePairs"].append((sample["index"],a,b))
    return report


def scan(model,samples,positions):
    probe()
    indices = {p["id"]:np.reshape(p["index"],(-1,3)) for p in samples[0]["layers"]}
    for name,ix in indices.items():
        xyz = positions[0][name]
        closed_component(poly(xyz,ix.ravel()),ix,len(xyz))
    for sample in samples:
        for p in sample["layers"]:
            name=p["id"]
            require(np.array_equal(indices[name].ravel(),p["index"]) and
                    np.array_equal(positions[sample["index"]][name].ravel(),p["position"]),
                    "unexpected topology or position change in transfer")
    return dict(vtk=vtk.vtkVersion.GetVTKVersion(),
                neighbors=sampled_neighbors(model["layer"],samples),
                boneScreen=bone_screen(model,positions,indices))


if __name__=="__main__":
    probe()
    print("Synthetic boxes. Crossing, both nestings, separation and second crossing passed.")
