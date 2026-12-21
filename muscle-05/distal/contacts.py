"""Offline, independent of the lift projection. Use the actual emitted triangles.

Distances to a closed mesh and finite-precision 3-D separating axes are different
observations. Keep possible contacts and uncertain signs for review. No bin,
voxel, centreline or vertex-only test can clear a volume for display.
"""
from dataclasses import dataclass
import hashlib

import numpy as np
from scipy.spatial import cKDTree
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from vtkmodules.util.numpy_support import numpy_to_vtk, numpy_to_vtkIdTypeArray, vtk_to_numpy
from vtkmodules.vtkCommonCore import vtkDoubleArray, vtkPoints
from vtkmodules.vtkCommonDataModel import vtkCellArray, vtkPolyData
from vtkmodules.vtkFiltersCore import vtkImplicitPolyDataDistance
from vtkmodules.vtkFiltersModeling import vtkSelectEnclosedPoints


# R1 stores Float32 shaft positions in metres. Near misses at storage precision
# remain *possible* contact. SCREEN is QA's reporting filter, never a permission.
EPS = 1.e-7
SCREEN = 1.e-4
SIDES, RINGS, FIRST, LAST_PRE = 24, 67, 45, 63
TIP = SIDES*RINGS+1
PRE_END = (LAST_PRE+1)*SIDES


class GuardError(ValueError):
    """Only fixed, non-identifying diagnostics may be returned to the caller."""


def require(condition, label):
    if not condition:
        raise GuardError(label)


def polydata(points, cells=None):
    data = vtkPolyData()
    pts = vtkPoints()
    pts.SetData(numpy_to_vtk(np.ascontiguousarray(points, dtype=np.float64), deep=True))
    data.SetPoints(pts)
    if cells is not None:
        tri = vtkCellArray()
        tri.SetData(3, numpy_to_vtkIdTypeArray(np.ascontiguousarray(cells, dtype=np.int64).ravel(), deep=True))
        data.SetPolys(tri)
    return data


def dot(a, b):
    return np.einsum("...i,...i->...", a, b)


def volume(triangles):
    t = triangles-triangles[0, 0]
    return float(dot(t[:, 0], np.cross(t[:, 1], t[:, 2])).sum()/6.)


def validate_surface(points, cells):
    """Exact-coordinate weld only. Reject seams, pinholes, flips and disconnected inputs."""
    triangles = points[cells]
    vectors = triangles[:, 1:]-triangles[:, :1]
    normals = np.cross(vectors[:, 0], vectors[:, 1])
    if np.any(dot(normals, normals) <= 0) or volume(triangles) <= 0:
        return False
    e = np.concatenate((cells[:, :2], cells[:, 1:], cells[:, [2, 0]]))
    a, b = e.T
    n = len(points)
    # An oriented two-manifold has each directed edge exactly once and
    # its opposite exactly once. Sort integer pairs without changing face IDs.
    codes = np.sort(a*n+b)
    if np.any(codes[1:] == codes[:-1]) or not np.array_equal(codes, np.sort(b*n+a)):
        return False
    graph = coo_matrix((np.ones(len(a), dtype=bool), (a, b)), shape=(n, n)).tocsr()
    return connected_components(graph, directed=False, return_labels=False) == 1


def possible_contacts(a, b):
    """One result per aligned pair of triangles in 3-D.

    Two face normals and nine edge crosses handle general triangles. In-plane
    edge normals also separate coplanar disjoint triangles. A degenerate axis
    can never certify separation. Broad phase is conservative by the same EPS.
    """
    require(a.shape == b.shape and a.shape[1:] == (3, 3) and
            np.isfinite(a).all() and np.isfinite(b).all(), "triangle pairs")
    a, b = a-a[:, :1], b-a[:, :1]
    ea, eb = np.roll(a, -1, axis=1)-a, np.roll(b, -1, axis=1)-b
    na = np.cross(ea[:, 0], ea[:, 1])
    nb = np.cross(eb[:, 0], eb[:, 1])
    axes = np.concatenate((na[:, None], nb[:, None],
                           np.cross(ea[:, :, None], eb[:, None]).reshape(-1, 9, 3),
                           np.cross(ea, na[:, None]), np.cross(eb, nb[:, None])), axis=1)
    x = np.einsum("nki,nji->njk", a, axes)
    y = np.einsum("nki,nji->njk", b, axes)
    gap = np.maximum(x.min(axis=2)-y.max(axis=2), y.min(axis=2)-x.max(axis=2))
    length = np.sqrt(dot(axes, axes))
    return ~np.any((length > 1.e-30) & (gap > EPS*length), axis=1)


class TriangleIndex:
    """Static source triangles, indexed in the original local coordinates."""

    def __init__(self, triangles):
        t = np.asarray(triangles, dtype=np.float64)
        require(len(t) and t.shape[1:] == (3, 3) and np.isfinite(t).all(), "triangle surface")
        self.tri = t
        self.lo, self.hi = t.min(axis=1), t.max(axis=1)
        self.bottom, self.top = self.lo.min(axis=0)-EPS, self.hi.max(axis=0)+EPS
        centre = (self.lo+self.hi)/2
        # Each centre lies within its box half-diagonal of every point on
        # that triangle. Bucket radii to avoid a single large triangle
        # degrading the conservative broad phase for fine surfaces.
        radius = np.linalg.norm((self.hi-self.lo)/2, axis=1)
        self.trees = []
        bins = np.frexp(radius)[1]
        for k in np.unique(bins):
            ids = np.flatnonzero(bins == k)
            self.trees.append((cKDTree(centre[ids]), ids, radius[ids].max()))

    def pairs(self, triangles):
        lo, hi = triangles.min(axis=1)-EPS, triangles.max(axis=1)+EPS
        ids = np.flatnonzero(((lo <= self.top) & (hi >= self.bottom)).all(axis=1))
        if not len(ids):
            return
        c = (lo[ids]+hi[ids])/2
        r = np.linalg.norm((hi[ids]-lo[ids])/2, axis=1)
        for tree, lookup, bound in self.trees:
            neighbors = tree.query_ball_point(c, r+bound+EPS, return_sorted=False)
            lengths = np.fromiter(map(len, neighbors), int, count=len(ids))
            if not lengths.sum():
                continue
            i = np.repeat(ids, lengths)
            j = lookup[np.fromiter((v for row in neighbors for v in row), int, count=len(i))]
            use = ((lo[i] <= self.hi[j]) & (hi[i] >= self.lo[j])).all(axis=1)
            if use.any():
                yield i[use], j[use]

    def hits(self, triangles, skip_shared=None):
        result = []
        for i, j in self.pairs(triangles):
            if skip_shared is not None:
                moved, all_faces = skip_shared
                keep = ~(moved[i, :, None] == all_faces[j, None, :]).any(axis=(1, 2))
                i, j = i[keep], j[keep]
            for start in range(0, len(i), 4096):
                a, b = i[start:start+4096], j[start:start+4096]
                retain = possible_contacts(triangles[a], self.tri[b])
                if retain.any():
                    result.append(np.column_stack((a[retain], b[retain])))
        return np.concatenate(result) if result else np.empty((0, 2), int)


@dataclass(frozen=True)
class Zones:
    """Keep the original R1 vertex layout and QA's 0..63 diagnostic split."""
    faces: np.ndarray
    changed: np.ndarray
    groups: np.ndarray

    @classmethod
    def of(cls, faces):
        faces = np.asarray(faces)
        require(faces.shape == (3216, 3) and faces.min() == 0 and faces.max() == TIP,
                "R1 topology")
        i = np.where(faces == TIP-1, 0, faces)
        pre = i < PRE_END
        group = np.select([pre.all(axis=1), pre.any(axis=1), (i == TIP).any(axis=1)],
                          [0, 1, 3], default=2)
        changed = (i >= (FIRST+1)*SIDES).any(axis=1)
        require(np.array_equal(np.bincount(group), [3048, 48, 96, 24]), "strip identities")
        return cls(faces, changed, group)


class Bone:
    def __init__(self, triangles, strict=False):
        self.index = TriangleIndex(triangles)
        # Remap vertex indices only. Source triangle order is never permuted.
        self.points, indices = np.unique(self.index.tri.reshape(-1, 3), axis=0, return_inverse=True)
        self.faces = indices.reshape(-1, 3)
        self.closed = validate_surface(self.points, self.faces)
        self._results = {}
        self._parity = None
        require(not strict or self.closed, "unresolved patella surface")
        if self.closed:
            self.mesh = polydata(self.points, self.faces)
            self.distance = vtkImplicitPolyDataDistance()
            self.distance.SetInput(self.mesh)

    def signed(self, points, parity=False, observations=None):
        """Return flagged inside distances in metres. Zero is not a clearance."""
        require(self.closed and np.isfinite(points).all(), "unresolved membership")
        inside_box = ((points >= self.index.bottom) & (points <= self.index.top)).all(axis=1)
        result = np.zeros(len(points))
        if not inside_box.any():
            return result
        queries = np.ascontiguousarray(points[inside_box], dtype=np.float64)
        values = vtkDoubleArray()
        values.SetNumberOfComponents(1)
        values.SetNumberOfTuples(len(queries))
        self.distance.FunctionValue(numpy_to_vtk(queries, deep=True), values)
        raw = vtk_to_numpy(values)
        require(np.isfinite(raw).all(), "surface distance")
        if parity:
            # validate_surface above verifies the closed input once. Keep
            # VTK's static search structure for this same immutable surface.
            if self._parity is None:
                self._parity = vtkSelectEnclosedPoints()
                self._parity.SetTolerance(1.e-8)
                self._parity.Initialize(self.mesh)
            test = self._parity.IsInsideSurface
            other = np.fromiter((test(q) for q in queries), dtype=bool, count=len(raw))
            disputed = int(np.sum((other != (raw < 0)) & (np.abs(raw) > EPS)))
            if observations is None:
                require(not disputed, "ambiguous membership")
            else:
                observations["ambiguousPoints"] = disputed
        result[inside_box] = np.maximum(-raw, 0.)
        return result

    def audit(self, p, zones, cap_id=None, parity=False):
        """Full patella surface or exactly the changed strips on adjacent bones."""
        # Never infer a repeated shape from a frame number or a clock.
        # Different transforms must first be applied to every emitted point.
        key = (cap_id, parity, hashlib.sha256(p.tobytes()).digest(),
               hashlib.sha256(zones.faces.tobytes()).digest())
        if key not in self._results:
            self._results[key] = self._measure(p, zones, cap_id, parity)
        return self._results[key]

    def centre_path(self, p, cap_id):
        """Companion diagnostic on emitted ring centres, distinct from the skin.

        At 90 and 270 degrees the arch term vanishes. In R1 the centre of
        ring 66 coincides with the tip. In the proposed fan the two differ.
        Repeated endpoint turns each segment into a degenerate triangle for
        the same conservative SAT screen. Count possible contacts only.
        """
        rings = p[:-2].reshape(RINGS, SIDES, 3)
        path = (rings[27:, 6]+rings[27:, 18])/2
        if np.linalg.norm(path[-1]-p[TIP]) > EPS:
            path = np.vstack((path, p[TIP]))
        lines = np.stack((path[:-1], path[1:], path[:-1]), axis=1)
        hits = self.index.hits(lines)
        return int(np.sum((hits[:, 0] != len(lines)-1) | (hits[:, 1] != cap_id)))

    def _measure(self, p, zones, cap_id, parity):
        patella = cap_id is not None
        which = np.arange(len(zones.faces)) if patella else np.flatnonzero(zones.changed)
        # The shifted strip starts at the previous shared ring and ends
        # at the original tip. Include the latter even for an oblique fan.
        relevant = p if patella else np.vstack((p[FIRST*SIDES:-2], p[-1]))
        isolated = ((relevant.min(axis=0) > self.index.top) |
                    (relevant.max(axis=0) < self.index.bottom)).any()
        if not patella and isolated:
            return dict(contacts=[0]*4, peak=0., contained=False, unresolved=False)
        hits = self.index.hits(p[zones.faces[which]])
        groups = zones.groups[which[hits[:, 0]]]
        # A bone enclosed by a solid loft need not cross its skin. A single
        # source vertex outside the whole loft box rules out full containment.
        possible_containment = bool((p.min(axis=0) <= self.index.bottom+EPS).all() and
                                    (p.max(axis=0) >= self.index.top-EPS).all())
        if patella:
            a, b, c = self.index.tri[cap_id]
            n = np.cross(b-a, c-a)
            n /= np.linalg.norm(n)
            err = float(np.linalg.norm(p[TIP]-(a+b+c)/3))
            require(err < 1.e-6, "tip did not follow selected face")
            rim = p[LAST_RING:TIP-1]
            arrival = float(((rim-a)@n).min())
            # Only this one triangle against genuine end-fan faces can
            # contain the intended point. All other contacts stay visible.
            on_target = (hits[:, 1] == cap_id) & (groups == 3)
            groups = groups[~on_target]
            detail = dict(ambiguousPoints=0)
            depth = self.signed(p[:-1], parity=parity, observations=detail)
            # Include the proximal centre in full membership. It is outside
            # the QA-specific 0..63 / 64..66 ring counters.
            pre, end = depth[:PRE_END], depth[PRE_END:TIP-1]
            detail.update(prePeak=float(pre.max()), terminalPeak=float(end.max()),
                          preCount=int((pre > SCREEN).sum()), terminalCount=int((end > SCREEN).sum()),
                          centrePairs=self.centre_path(p, cap_id), targetPairs=int(on_target.sum()),
                          tipError=err, minRimArrival=arrival)
        else:
            depth = self.signed(relevant) if self.closed else np.zeros(1)
            detail = {}
        return dict(contacts=np.bincount(groups, minlength=4).tolist(),
                    peak=float(depth.max()), contained=possible_containment,
                    unresolved=not self.closed or bool(detail.get("ambiguousPoints")), **detail)


LAST_RING = (RINGS-1)*SIDES


def clears(result):
    """Conservative local audit decision, never a visual or release verdict."""
    return (not result["unresolved"] and not result["contained"] and
            not any(result["contacts"]) and result["peak"] == 0 and
            ("minRimArrival" not in result or
             (result["minRimArrival"] > EPS and result["targetPairs"] == SIDES and
              result.get("centrePairs", 0) == 0)))
