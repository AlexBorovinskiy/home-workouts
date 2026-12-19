"""Local complement to the non-adjacent triangle test, using only saved meshes.

For a cyclic one-ring, project normal to the mean of its unit face normals.
If every projected corner has positive determinant, its directed wedge is
strictly between 0 and pi. One positive crossing of the half-open ray then
means that these wedges partition the circle. Incident triangles project
onto disjoint wedge interiors. An inconclusive star is not itself a fold.
The projection calculation is numerical, unlike the exact dyadic pair test.
"""
import numpy as np

from cycle_io import HEADS, ci, require


def topology(faces, n):
    links = [{} for _ in range(n)]
    for triangle in faces.tolist():
        for v, a, b in (triangle, triangle[1:]+triangle[:1], triangle[2:]+triangle[:2]):
            require(len({v, a, b}) == 3 and a not in links[v], "star-oriented")
            links[v][a] = b
    for mapping in links:
        require(len(mapping) >= 3 and set(mapping) == set(mapping.values()), "star-link")
        first = node = next(iter(mapping))
        for i in range(len(mapping)):
            node = mapping[node]
            require((node == first) == (i == len(mapping)-1), "star-components")
    return int(min(map(len, links))), int(max(map(len, links)))


def star(obj):
    v = obj.V.astype(float)
    xyz = v[obj.F]
    face = np.cross(xyz[:, 1]-xyz[:, 0], xyz[:, 2]-xyz[:, 0])
    sizes = np.linalg.norm(face, axis=1)
    require(np.all(sizes > 0), "star-zero-face")
    face /= sizes[:, None]
    normal = np.zeros_like(v)
    for i in obj.F.T:
        np.add.at(normal, i, face)
    length = np.linalg.norm(normal, axis=1)
    unit = normal/np.where(length > 0, length, 1.)[:, None]
    transverse = np.cross(unit, np.eye(3)[np.argmin(np.abs(unit), axis=1)])
    cosines = (face[:, None]*unit[obj.F]).sum(2)
    bad = np.unique(obj.F[cosines <= 0])
    u = (np.roll(xyz, -1, axis=1)-xyz)
    w = (np.roll(xyz, 1, axis=1)-xyz)
    orient = transverse[obj.F]
    forward = ((u*orient).sum(2) <= 0) & ((w*orient).sum(2) > 0)
    crossings = np.bincount(obj.F[forward], minlength=len(v))
    multi = np.flatnonzero(crossings != 1)
    minimum = np.unravel_index(cosines.argmin(), cosines.shape)
    return dict(vertices=len(v), min_cos=float(cosines[minimum]), at=int(obj.F[minimum]),
                nonpositive=bad.tolist(), not_once=[[int(i), int(crossings[i])] for i in multi])


def all_stars(study):
    first = study.batch.surfaces["k000"]
    degrees = {k: list(topology(first[k].F, len(first[k].V))) for k in HEADS}
    records = {}
    for sid in study.history:
        record = records[sid] = {}
        for mode in ("C", "F64", "F32"):
            record[mode] = {}
            for k in HEADS:
                obj = study.states[sid][mode][k]
                require(ci.identical(obj.F, first[k].F), "star-faces")
                record[mode][k] = star(obj)
    result = {}
    for mode in ("C", "F64", "F32"):
        out = result[mode] = {}
        for k in HEADS:
            series = {s: records[study.principal[s]][mode][k] for s in study.poses}
            sid = min(series, key=lambda s: series[s]["min_cos"])
            out[k] = dict(minimum=[series[sid]["min_cos"], sid, series[sid]["at"]],
                          vertices=sum(r["vertices"] for r in series.values()),
                          inconclusive=[s for s, r in series.items() if r["not_once"] or r["nonpositive"]])
    return dict(degrees=degrees, records=records, summary=result)
