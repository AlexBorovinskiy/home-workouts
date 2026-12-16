"""Optional second triangle method. Read only the pinned ZIPs and published scalar report."""
from hashlib import sha256
import json
from pathlib import Path
import sys

import numpy as np
from scipy.spatial import cKDTree
from vtkmodules.vtkCommonCore import reference
from vtkmodules.vtkCommonDataModel import vtkLine, vtkTriangle

from c07.geometry import read
from .audit import BUILDS, SIDES, require, source_check


def boxes(tri):
    lo, hi = tri.min(axis=1), tri.max(axis=1)
    return (hi+lo)/2, (hi-lo)/2


def candidates(h, sc, sw, tree, radius):
    # AABB Chebyshev bound followed by Euclidean separation of the two boxes.
    hc, hw = boxes(h)
    limit = radius + 1e-7
    hits = tree.query_ball_point(hc, hw.max(axis=1) + sw.max() + limit, p=np.inf)
    i = np.repeat(np.arange(len(h)), [len(row) for row in hits])
    j = np.concatenate(hits).astype(int)
    gap = np.maximum(abs(hc[i]-sc[j])-hw[i]-sw[j], 0)
    keep = (gap*gap).sum(axis=1) <= limit*limit
    return zip(i[keep], j[keep])


def separation(a, b):
    # For disjoint triangles test all six vertex-face and nine edge-edge pairs.
    cell = vtkTriangle()
    cell.GetPoints().SetDataTypeToDouble()
    cell.GetPoints().SetNumberOfPoints(3)
    p, q, weights = [0.]*3, [0.]*3, [0.]*3
    idx, d2, u, v = reference(0), reference(0.), reference(0.), reference(0.)
    best = np.inf
    for src, dst in ((a, b), (b, a)):
        for i in range(3):
            cell.GetPoints().SetPoint(i, src[i])
        for x in dst:
            if cell.EvaluatePosition(x, p, idx, q, d2, weights) >= 0:
                best = min(best, float(d2))
    for i in range(3):
        for j in range(3):
            best = min(best, vtkLine.DistanceBetweenLineSegments(
                a[i-1], a[i], b[j-1], b[j], p, q, u, v))
    return best**.5


def triangles(points, transform):
    return (points @ transform[:3, :3].T + transform[:3, 3]).reshape(-1, 3, 3)*1000


def verify(name, path):
    require(sha256(path.read_bytes()).hexdigest() == BUILDS[name][1], 'ZIP SHA-256')
    report = json.loads(Path(__file__).with_name('report.json').read_text())[name]
    data, mesh = read(path)  # Existing triangle-soup loader, separate from the BVH loader.
    m = np.array([f['matrices'] for f in data['frames']]).reshape(481, 160, 4, 4).swapaxes(2, 3)
    source_check(name, data, m)
    for index in (42, 72, 129, 130, 131, 132, 159, 45, 75):
        bad = m.copy()
        bad[113, index, 0, 3] += .0001
        try:
            source_check(name, data, bad)
        except ValueError as exc:
            require('source motion' in str(exc), 'unrelated failure')
        else:
            raise ValueError(f'undetected 0.1 mm shift at {index}')
    print(name, '9/9 perturbed matrices rejected')
    for side, (h, s, _) in SIDES.items():
        b = triangles(mesh[s], m[0, s])
        sc, sw = boxes(b)
        tree = cKDTree(sc)
        poses = {row['key']: row for row in report[side]['poses']}
        errors = []
        for k, frame in enumerate(m):
            a = triangles(mesh[h], m[0, s] @ np.linalg.solve(frame[s], frame[h]))
            hit = any(vtkTriangle.TrianglesIntersect(*a[i], *b[j])
                      for i, j in candidates(a, sc, sw, tree, 0.))
            expected = any(l <= k <= r for l, r in report[side]['HSintersectionRuns'])
            require(hit == expected, f'{name} {side} intersection key {k}')
            if k in poses:
                row = poses[k]
                require(row['HSintersect'] == hit, 'sample intersection')
                upper = row['HSmm'] + 1e-5
                distance = 0. if hit else min(separation(a[i], b[j])
                    for i, j in candidates(a, sc, sw, tree, upper))
                errors.append(abs(distance-row['HSmm']))
        require(len(errors) == 3 and max(errors) < 1e-6, 'sample distances in mm')
        print(name, side, '481 predicates, 3 distances, max rounding error mm', max(errors))


if __name__ == '__main__':
    for name, path in zip(BUILDS, map(Path, sys.argv[1:]), strict=True):
        verify(name, path)
