"""Optional sampled inter-surface screen of the actual browser triangles, not clinical QA."""
import base64
from itertools import combinations
import numpy as np
import vtk
from vtk.util.numpy_support import numpy_to_vtk, numpy_to_vtkIdTypeArray, vtk_to_numpy


def poly(points, indices):
    xyz = vtk.vtkPoints()
    xyz.SetData(numpy_to_vtk(np.ascontiguousarray(points), deep=True))
    cells = vtk.vtkCellArray()
    cells.SetData(3, numpy_to_vtkIdTypeArray(np.asarray(indices, dtype=np.int64), deep=True))
    result = vtk.vtkPolyData()
    result.SetPoints(xyz)
    result.SetPolys(cells)
    return result


def contacts(first, second):
    a, b = [np.reshape(p.GetBounds(), (3, 2)) for p in (first, second)]
    if np.any((a[:, 0]>b[:, 1]) | (b[:, 0]>a[:, 1])):
        return None  # broad phase
    detector = vtk.vtkCollisionDetectionFilter()
    for k, p in enumerate((first, second)):
        detector.SetInputData(k, p)
        detector.SetMatrix(k, vtk.vtkMatrix4x4())
    detector.SetCollisionModeToAllContacts()
    detector.SetCellTolerance(0)
    detector.SetBoxTolerance(0)
    detector.SetNumberOfCellsPerNode(8)
    detector.Update()
    if not detector.GetNumberOfContacts():
        return []
    return vtk_to_numpy(detector.GetContactsOutput().GetPoints().GetData()).copy()


def scan(model, samples):
    meshes = {row["id"]: (
        np.frombuffer(base64.b64decode(row["xyz"]),"<f4").reshape(-1,3),
        np.frombuffer(base64.b64decode(row["faces"]),"<u"+str(row["width"])))
              for row in model["meshes"]}
    group = set(model["layer"]["shared"]["achilles"]["members"]) | {"achilles"}
    report = dict(vtk=vtk.vtkVersion.GetVTKVersion(), keys=[s["index"] for s in samples],
                  pairs=0, narrowPhase=0, expectedJoinOnlyPairs=0, otherContactPairs=[])
    for s in samples:
        right = {}
        for key, column in zip(s["meshIds"], s["matrices"], strict=True):
            m = np.reshape(column,(4,4),order="F")
            xyz, ix = meshes[key]
            right[key] = poly(xyz@m[:3,:3].T+m[:3,3], ix)
        layers = {d["id"]: poly(np.asarray(d["position"],dtype=np.float32).reshape(-1,3), d["index"])
                  for d in s["layers"]}
        join = np.array(layers["achilles"].GetPoint(0))
        pairs = [(x,y) for x in layers for y in right] + list(combinations(layers,2))
        all_items = {**right, **layers}
        for x,y in pairs:
            report["pairs"] += 1
            hits = contacts(all_items[x],all_items[y])
            if hits is None:
                continue
            report["narrowPhase"] += 1
            if len(hits):
                if {x,y} <= group and np.all(hits == join):
                    report["expectedJoinOnlyPairs"] += 1
                else:
                    report["otherContactPairs"].append((s["index"],x,y))
    return report
