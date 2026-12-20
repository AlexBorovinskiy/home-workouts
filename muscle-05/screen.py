"""Coarse author-side geometry diagnostics. SI inputs, millimetre summary.

An image stencil is a parity screen. Open or poorly segmented surfaces can
misclassify points. Use an actual nearest-triangle distance on flagged points
and inspect the corresponding views. Never report as continuous clearance.
"""
from __future__ import annotations

import numpy as np


class UnusableStencil(ValueError):
    """The surface produced no meaningful inside/outside partition."""


class Field:
    def __init__(self, faces, step=.002):
        """One static local bone. Build a uniform grid outside its full AABB."""
        from scipy.ndimage import distance_transform_edt
        from vtkmodules.util.numpy_support import numpy_to_vtk, numpy_to_vtkIdTypeArray, vtk_to_numpy
        from vtkmodules.vtkCommonCore import vtkPoints
        from vtkmodules.vtkCommonDataModel import vtkCellArray, vtkPolyData, vtkStaticCellLocator
        from vtkmodules.vtkImagingStencil import vtkPolyDataToImageStencil, vtkImageStencilToImage
        if not (np.isfinite(step) and step > 0):
            raise ValueError("invalid step")
        self.step = step
        flat = np.asarray(faces, dtype=np.float64).reshape(-1, 3)
        if not (len(flat) and len(flat)%3 == 0 and np.isfinite(flat).all()):
            raise ValueError("invalid triangle soup")
        self.origin = np.floor(flat.min(axis=0)/step)*step - 2*step
        shape = np.ceil((flat.max(axis=0)-self.origin)/step).astype(int) + 3
        self.shape = shape
        if np.prod(shape)>30_000_000:
            raise ValueError("invalid extent")
        mesh = vtkPolyData()
        pts = vtkPoints()
        pts.SetData(numpy_to_vtk(flat, deep=True))
        cells = vtkCellArray()
        cells.SetData(3, numpy_to_vtkIdTypeArray(np.arange(len(flat), dtype=np.int64), deep=True))
        mesh.SetPoints(pts)
        mesh.SetPolys(cells)
        to_stencil = vtkPolyDataToImageStencil()
        to_stencil.SetInputData(mesh)
        to_stencil.SetOutputSpacing(step, step, step)
        to_stencil.SetOutputOrigin(*self.origin)
        to_stencil.SetOutputWholeExtent(0,int(shape[0]-1), 0,int(shape[1]-1),0,int(shape[2]-1))
        binary = vtkImageStencilToImage()
        binary.SetInputConnection(to_stencil.GetOutputPort())
        binary.SetInsideValue(1)
        binary.SetOutsideValue(0)
        binary.SetOutputScalarTypeToUnsignedChar()
        binary.Update()
        vox = vtk_to_numpy(binary.GetOutput().GetPointData().GetScalars()).reshape(*shape[::-1]).T
        if not (vox.any() and not vox.all()):
            raise UnusableStencil("no usable stencil")
        self.depth = (distance_transform_edt(vox) * step).astype(np.float32)
        self.locator = vtkStaticCellLocator()
        self.locator.SetDataSet(mesh)
        self.locator.BuildLocator()

    def screen(self, points):
        """Interior distance to nearest outside grid centre. Zero outside the stencil."""
        points = np.asarray(points, dtype=float).reshape(-1, 3)
        if not np.isfinite(points).all():
            raise ValueError("nonfinite probe")
        out = np.zeros(len(points), dtype=np.float32)
        ijk = np.rint((points-self.origin)/self.step).astype(np.int32)
        inside = ((ijk >= 0) & (ijk < self.shape)).all(axis=1)
        out[inside] = self.depth[tuple(ijk[inside].T)]
        return out

    def nearest(self, point):
        """Unsigned distance to the source triangles. Does not determine inside/outside."""
        from vtkmodules.vtkCommonCore import reference
        closest, cell, sub, d2 = [0., 0., 0.], reference(0), reference(0), reference(0.)
        self.locator.FindClosestPoint(point, closest, cell, sub, d2)
        return float(d2)**.5


def closed_topology(index,count):
    """Verify a single genus-zero strip's expected edge counts before using signs."""
    faces=np.asarray(index).reshape(-1,3)
    if (not np.issubdtype(faces.dtype,np.integer) or len(faces)!=2*count-4 or
        faces.min()<0 or faces.max()>=count or len(np.unique(faces))!=count):
        raise ValueError("unexpected layer topology")
    edges=set()
    for a,b,c in faces:
        edges.update(((a,b),(b,c),(c,a)))
    if len(edges)!=3*len(faces) or any((b,a) not in edges for a,b in edges):
        raise ValueError("open or incorrectly wound layer")
    return faces


def other_layer_depth(points,faces,probes):
    """Sample peer vertices against a closed loft, never against open donor surfaces.

    Signed pseudo-normal distance is unreliable at a fold. Check reversed strips
    and inspect images separately. Clipped outside values are not a gap measure.
    """
    from vtkmodules.util.numpy_support import numpy_to_vtk, numpy_to_vtkIdTypeArray, vtk_to_numpy
    from vtkmodules.vtkCommonCore import vtkPoints, vtkDoubleArray
    from vtkmodules.vtkCommonDataModel import vtkCellArray, vtkPolyData
    from vtkmodules.vtkFiltersCore import vtkImplicitPolyDataDistance
    p=np.asarray(points,dtype=np.float64).reshape(-1,3)
    q=np.asarray(probes,dtype=np.float64).reshape(-1,3)
    if not (np.isfinite(p).all() and np.isfinite(q).all()):
        raise ValueError("nonfinite surface")
    out=np.zeros(len(q))
    use=((q>=p.min(axis=0)) & (q<=p.max(axis=0))).all(axis=1)
    if not np.any(use):
        return out
    verts=vtkPoints()
    verts.SetData(numpy_to_vtk(p,deep=True))
    cells=vtkCellArray()
    cells.SetData(3,numpy_to_vtkIdTypeArray(np.asarray(faces,dtype=np.int64).ravel(),deep=True))
    mesh=vtkPolyData()
    mesh.SetPoints(verts)
    mesh.SetPolys(cells)
    field=vtkImplicitPolyDataDistance()
    field.SetInput(mesh)
    values=vtkDoubleArray()
    values.SetNumberOfComponents(1)
    values.SetNumberOfTuples(int(use.sum()))
    field.FunctionValue(numpy_to_vtk(q[use],deep=True),values)
    out[use]=np.maximum(-vtk_to_numpy(values),0)
    if not np.isfinite(out).all():
        raise ValueError("invalid distance")
    return out


def sections(vertices, sides):
    """Check all closed loft rings. A fold reverses a strip's orientation.

    This is a local screen, unable to exclude remote self-intersections.
    Use the vector between opposite vertices to avoid assuming circular rings.
    """
    vertices = np.asarray(vertices, dtype=float)
    if not np.isfinite(vertices).all() or len(vertices)<2*sides+2 or sides%2:
        raise ValueError("invalid section data")
    rings = vertices[:-2].reshape(-1, sides, 3)
    after = np.roll(rings, -1, axis=1)
    along = np.diff(rings,axis=0)
    lateral = after-rings
    radial = rings-np.roll(rings,sides//2,axis=1)
    n1 = np.cross(lateral[:-1], along)
    n2 = np.cross(lateral[1:], np.roll(along, -1, axis=1))
    # Two oriented triangles per quad. A backwards-facing sample *flags*
    # a review point. Neither volume sign nor one small triangle is decisive.
    q1 = np.einsum("ijk,ijk->ij", n1, radial[:-1])
    q2 = np.einsum("ijk,ijk->ij", n2, np.roll(radial[1:], -1, axis=1))
    short = np.minimum(np.linalg.norm(n1,axis=-1), np.linalg.norm(n2,axis=-1))
    return dict(reversed=int((q1<0).sum()+(q2<0).sum()),
                degenerate=int((short==0).sum()),
                minOppositeSpanMm=float(1e3*np.linalg.norm(radial,axis=-1).min()),
                maxEdgeMm=float(1e3*np.linalg.norm(along,axis=-1).max()))
