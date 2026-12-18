"""One exact-C screen against TP and two leg bones. No other branch or inferred anatomy."""
from base64 import b64decode
from dataclasses import dataclass
import json
from pathlib import Path
import re
import subprocess

import numpy as np

from v5_io import HEADS, HERE, ci, replay, require, sha
from assess import stages
from export_c import read_c, topology
from geometry import box_pairs, mm
from inclusive import classify_pairs, positive

CAPTURE = "3e0c3df60642c391bf65aa74a0bde244dbadfcfcc6aa3d638e0bb45e0571a4b3"
TP = "tibialis_post"
BONES = ("tibia", "fibula")


@dataclass(frozen=True)
class Mesh:
    V: np.ndarray
    F: np.ndarray

    @property
    def cap(self):
        return np.zeros(len(self.V), bool)


def auxiliary(html):
    """Add the actual TP skin to the same display.update call as the four witnesses."""
    code = (HERE.parent / "muscle-04-c-export" / "capture.cjs").read_bytes()
    require(sha(code) == CAPTURE, "capture-code")
    code = code.decode()
    for before, after in (
        ("ids:NAMES, skin:parts", "ids:[...NAMES, 'tibialis_post'], skin:parts"),
        ("  const sample = vm.runInContext", """
  const tp=parts.tibialis_post=makeSkin(T,layer,'tibialis_post');
  const sample = vm.runInContext"""),
        ("poses.push({time,index,alpha,source,profile,bodyToWorld,surfaces});", """
    const tpV=bytes(tp.geometry.attributes.position.array).toString('base64');
    const tpF=bytes(new Int32Array(tp.geometry.index.array)).toString('base64');
    poses.push({time,index,alpha,source,profile,bodyToWorld,surfaces,tpV,tpF});""")):
        require(code.count(before) == 1, "capture-anchor")
        code = code.replace(before, after)
    result = subprocess.run(["node", "-e", code], input=html, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, timeout=90)
    require(result.returncode == 0, "same-pose-TP")
    return json.loads(result.stdout)


def decode(text, dtype):
    return np.frombuffer(b64decode(text, validate=True), dtype=dtype).reshape(-1, 3)


def mesh(v, f):
    require(np.isfinite(v).all() and len(f) and f.min() >= 0 and f.max() < len(v), "mesh-bounds")
    return Mesh(v, f)


def capture(raw, batch):
    ref, source, html, credits = read_c(raw)
    require(batch.manifest["source"] == source, "C-origin")
    result = auxiliary(html)
    layout, static = topology(result["topology"], ref.guides)
    require(ci.canonical(layout) == ci.canonical(batch.manifest["topology"])
            and result["rimRadiiM"] == batch.manifest["rim_radii_m"],
            "C-witness-topology")
    # Same decode and vertex/index dtypes as the pinned viewer. Bone matrices are
    # body-to-world, taken from the same call to pose(), including the interpolated one.
    data = json.loads(re.findall(rb"<script[^>]*>(.*?)</script>", html, re.S)[1])
    local = {}
    for k in BONES:
        row, = [m for m in data["meshes"] if m["body"] == k and m["mesh"] == k]
        require(row["side"] == "R" and row["id"] == k+"-r" and row["width"] in (2, 4), "bone")
        f = decode(row["faces"], "<u"+str(row["width"])).astype("<i4")
        require(f.size == row["vertices"], "bone-index")
        local[k] = mesh(decode(row["xyz"], "<f4"), f)
    out = {}
    for p, q in zip(batch.manifest["poses"], result["poses"], strict=True):
        sid = p["id"]
        require(all(p[k] == q[k] for k in ("time", "index", "alpha", "source", "profile"))
                and p["body_to_world"] == q["bodyToWorld"], "C-clock-matrices")
        for k, s in batch.surfaces[sid].items():
            for key in ci.STATIC:
                require(ci.identical(static[k][key], getattr(s, key)), "C-static-witness")
            for key in ("V", "C"):
                require(b64decode(q["surfaces"][k][key], validate=True) == getattr(s, key).tobytes(),
                        "C-pose-witness")
        out[sid] = {TP: mesh(decode(q["tpV"], "<f4"), decode(q["tpF"], "<i4"))}
        require(ci.identical(out[sid][TP].F, out["standing"][TP].F), "TP-order")
        for k, s in local.items():
            m = np.reshape(q["bodyToWorld"][k], (4, 4), order="F")
            require(np.array_equal(m[3], [0, 0, 0, 1]), "bone-affine")
            out[sid][k] = mesh(s.V.astype(float) @ m[:3, :3].T + m[:3, 3], s.F)
    for k in (TP, *BONES):
        require(ci.identical(out["key154"][k].V, out["hold154"][k].V), "neighbour-hold")
    return out


def locator(surface):
    import vtk
    from vtk.util.numpy_support import numpy_to_vtk, numpy_to_vtkIdTypeArray

    pts = vtk.vtkPoints()
    pts.SetData(numpy_to_vtk(mm(surface), deep=True))
    faces = vtk.vtkCellArray()
    faces.SetData(3, numpy_to_vtkIdTypeArray(surface.F.ravel().astype(np.int64), deep=True))
    obj = vtk.vtkPolyData()
    obj.SetPoints(pts)
    obj.SetPolys(faces)
    require(obj.GetNumberOfCells() == len(surface.F), "vtk-neighbour")
    tree = vtk.vtkStaticCellLocator()
    tree.SetDataSet(obj)
    tree.BuildLocator()
    return tree


def distance(tree, points):
    import vtk
    x, face, sub, squared = [0.]*3, vtk.reference(-1), vtk.reference(0), vtk.reference(0.)
    out = np.empty(len(points))
    for j, p in enumerate(points):
        tree.FindClosestPoint(p, x, face, sub, squared)
        require(int(face) >= 0, "nearest-triangle")
        out[j] = float(squared)
    require(np.isfinite(out).all() and (out >= 0).all(), "nearest-squared")
    return np.sqrt(out)


def mesh_info(s):
    f = s.F
    edges = np.concatenate((f[:, (0, 1)], f[:, (1, 2)], f[:, (2, 0)]))
    _, inverse, counts = np.unique(np.sort(edges, 1), axis=0, return_inverse=True, return_counts=True)
    orient = np.bincount(inverse, np.where(edges[:, 0] < edges[:, 1], 1, -1))
    return dict(V_sha256=sha(s.V.tobytes()), F_sha256=sha(s.F.tobytes()),
                vertices=len(s.V), faces=len(s.F), unpaired_edges=int((counts != 2).sum()),
                unbalanced_edges=int((orient != 0).sum()))


def connected(s):
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    f = s.F.ravel()
    g = coo_matrix((np.ones(len(f)), (f, np.roll(s.F, 1, 1).ravel())), shape=(len(s.V),)*2)
    return connected_components(g, directed=False, return_labels=False) == 1


def against(s, other, tree, patch):
    """Full face screen. Sample distances are restricted to the SAME expanded patch in C/v5."""
    v, u = s.V.astype(float), other.V.astype(float)
    candidates = box_pairs(v[s.F], u[other.F])
    hits = classify_pairs(s, other, candidates) if len(candidates) else {}
    outside = bool(((v.min(0) < u.min(0)) | (v.max(0) > u.max(0))).any())
    rec = dict(candidates=len(candidates), all_pairs=len(hits), positive_pairs=len(positive(hits)),
               patch_pairs=sum(int(patch[i]) for i, j in hits),
               all_hits=[[i, j, kind, value] for (i, j), (kind, value, _) in hits.items()],
               exterior_witness=bool(not hits and outside and connected(s)),
               patch_faces=int(patch.sum()), samples=0, min_sample_mm=None,
               conservative_lower_mm=None)
    if not patch.any():
        return rec
    faces = s.F[patch]
    edges, inverse = np.unique(np.sort(np.concatenate([faces[:, [i, (i+1) % 3]] for i in range(3)]), 1),
                               axis=0, return_inverse=True)
    vertices, which = np.unique(faces, return_inverse=True)
    world = mm(s)
    p = np.vstack([world[vertices], world[edges].mean(1), world[faces].mean(1)])
    d = distance(tree, p)
    # Subdivide each triangle into four with half the parent diameter. Each
    # point has a barycentric weight >= 1/3 at one subtriangle corner. Nearest
    # sample distance minus diameter/3 is thus a conservative lower estimate.
    per_face = np.minimum(d[:len(vertices)][which.reshape(-1, 3)].min(1),
                          d[len(vertices)+inverse].reshape(3, -1).min(0))
    tri = world[faces]
    diameter = np.linalg.norm(tri - np.roll(tri, 1, axis=1), axis=2).max(1)
    rec.update(samples=len(d), min_sample_mm=float(d.min()), peak_index=int(d.argmin()),
               conservative_lower_mm=float(np.maximum(per_face - diameter/3, 0).min()))
    return rec


def screen(raw, batch, rows):
    neighbours = capture(raw, batch)
    results = {}
    for sid in ci.POSES:
        source, row = batch.surfaces[sid], rows[sid]
        logs = replay(source, row[1], row[2])
        states = {"C": source, **stages(row)}
        result = results[sid] = {}
        for name, other in neighbours[sid].items():
            info = mesh_info(other)
            tree = locator(other)
            rec = result[name] = dict(geometry=info, heads={})
            for k in HEADS:
                patch = (logs[k][source[k].F] > 0).any(1)
                rec["heads"][k] = {stage: against(state[k], other, tree, patch)
                                   for stage, state in states.items()}
        print(sid, "same-pose TP/tibia/fibula", flush=True)
    require(results["key154"] == results["hold154"], "neighbour-report-hold")
    return dict(C_sha256=sha(raw), capture_sha256=CAPTURE, poses=results)


if __name__ == "__main__":
    import argparse
    from v5_io import pack, publish, read_geometry
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source_c", type=Path)
    parser.add_argument("geometry", type=Path)
    parser.add_argument("receipt")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    batch, rows = read_geometry(args.geometry.read_bytes(), args.receipt)
    report = screen(args.source_c.read_bytes(), batch, rows)
    publish(pack({"screen.json": ci.canonical(report)}, dict(geometry_sha256=args.receipt)), args.output)
