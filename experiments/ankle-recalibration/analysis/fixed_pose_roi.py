"""From experiments/ankle-recalibration: bash fetch-inputs.sh && python analysis/build_sym.py
Then python analysis/fixed_pose_roi.py > results/fixed_pose_roi.json
Dependencies: numpy, libigl, python-fcl, vtk. Coordinates and distances in mm.
"""
import hashlib
import json
from pathlib import Path

import fcl
import igl
import numpy as np
import vtk

ROOT = Path(__file__).resolve().parents[1]
BONES = ('talus', 'fibula', 'tibia')
PAIRS = [('posterolateral', 'fibula'), ('anterior', 'tibia'), ('roof', 'tibia')]


def transform(vertices, matrix):
    return vertices @ matrix[:3, :3].T + matrix[:3, 3]


def matrices(pose):
    world = {b: np.array(v).reshape(4, 4).T for b, v in pose['bones_world_colmajor'].items()}
    local = {b: np.linalg.solve(world['tibia'], m) for b, m in world.items()}
    for b, rounded in pose['tibia_local_rowmajor'].items():
        np.testing.assert_allclose(local[b], rounded, atol=5.01e-10, rtol=0)
    return world, local


def read_mesh(spec):
    path = ROOT / spec['path']
    assert hashlib.sha256(path.read_bytes()).hexdigest() == spec['sha256']
    v, inverse = np.unique(np.load(path).reshape(-1, 3), axis=0, return_inverse=True)
    v = v.astype(float)
    f = inverse.reshape(-1, 3)
    edges = f[:, [0, 1, 1, 2, 2, 0]].reshape(-1, 2)
    key, count = np.unique(np.sort(edges, axis=1), axis=0, return_counts=True)
    assert np.all(count == 2)
    np.testing.assert_array_equal(np.sort(edges[edges[:, 0] < edges[:, 1]], axis=0), np.sort(key, axis=0))
    assert len(np.unique(edges, axis=0)) == len(edges)
    if np.einsum('ij,ij->', v[f[:, 0]], np.cross(v[f[:, 1]], v[f[:, 2]])) < 0:
        f = f[:, ::-1].copy()
    return v, f


def proxies(ref, faces):
    centers = {b: v[faces[b]].mean(axis=1) for b, v in ref.items()}
    tal = centers['talus']
    x25, x50, x75 = np.percentile(tal[:, 0], [25, 50, 75])
    y50 = np.median(tal[:, 1])
    z50 = np.median(tal[:, 2])
    out = {}
    for region, bone in PAIRS:
        for b in ('talus', bone):
            x, y, z = centers[b].T
            mask = y <= tal[:, 1].max() + 5
            if region == 'posterolateral':
                mask &= (x <= x50) & (z >= z50)
            elif region == 'anterior':
                mask &= (x >= x75) & (y >= y50)
            else:
                mask &= (x >= x25) & (x < x75) & (y >= y50)
            out[region, b] = np.flatnonzero(mask)
    return out


def geometry(tris):
    cross = np.cross(tris[:, 1]-tris[:, 0], tris[:, 2]-tris[:, 0])
    twice_area = np.linalg.norm(cross, axis=1)
    return twice_area/2, cross / np.maximum(twice_area[:, None], 1e-30)


def simple(x):
    return np.asarray(x).round(7).tolist()


def measure(tris, ids, target, faces):
    area, normal = geometry(tris)
    answer = {}
    for level in (1, 2):
        if level == 2:
            a, b, c = tris.transpose(1, 0, 2)
            ab, bc, ca = (a+b)/2, (b+c)/2, (c+a)/2
            tris = np.concatenate([np.stack(t, axis=1) for t in
                                   [(a, ab, ca), (b, bc, ab), (c, ca, bc), (ab, bc, ca)]])
            area, normal, ids = np.tile(area/4, 4), np.tile(normal, (4, 1)), np.tile(ids, 4)
        q = tris.mean(axis=1)
        d, hit, nearest, _ = igl.signed_distance(q, target, faces, igl.SIGNED_DISTANCE_TYPE_PSEUDONORMAL)
        order = d.argsort()
        p05 = d[order[np.searchsorted(np.cumsum(area[order]), .05*area.sum())]]
        i = int(np.argmin(d))
        radius = np.linalg.norm(tris-q[:, None], axis=2).max(axis=1)
        answer[str(level)] = dict(min=float(d[i]), p05=float(p05),
                                  min_lower=float((d-radius).min()), max_sample_radius=float(radius.max()))
    answer['deepest'] = dict(source_face=int(ids[i]), target_face=int(hit[i]), source=simple(q[i]),
                             nearest=simple(nearest[i]), source_normal=simple(normal[i]),
                             target_normal=simple(geometry(target[faces[hit[i:i+1]]])[1][0]))
    return answer


def collision(v, f, w, g, masks, regions):
    def model(points, faces):
        obj = fcl.BVHModel()
        obj.beginModel(len(faces), len(points))
        obj.addSubModel(points, faces)
        obj.endModel()
        return fcl.CollisionObject(obj)
    result = fcl.CollisionResult()
    left, right = model(v, f), model(w, g)
    fcl.collide(left, right, fcl.CollisionRequest(num_max_contacts=100000, enable_contact=True), result)
    pairs = sorted(set((c.b1, c.b2) for c in result.contacts))
    assert len(result.contacts) < 100000
    separation = None
    if not pairs:
        distance = fcl.DistanceResult()
        gap = fcl.distance(left, right, fcl.DistanceRequest(enable_nearest_points=True), distance)
        separation = dict(mm=gap, nearest=simple(distance.nearest_points))
    segments = []
    matched = {r: 0 for r in regions}
    witness = None
    for i, j in pairs:
        a, b = [0.]*3, [0.]*3
        coplanar = vtk.reference(0)
        ok = vtk.vtkIntersectionPolyDataFilter.TriangleTriangleIntersection(
            *v[f[i]], *w[g[j]], coplanar, a, b, [0., 0.], 1e-9)
        if ok and not int(coplanar):
            segments.extend([a, b])
            if witness is None:
                witness = dict(faces=[i, j], endpoints=simple([a, b]))
            for r in regions:
                src, dst = masks[r]
                matched[r] += int(i in src and j in dst)
    return dict(separation=separation, fcl_pairs=len(pairs), noncoplanar_segments=len(segments)//2, both_proxy_faces=matched,
                bbox=simple([np.min(segments, axis=0), np.max(segments, axis=0)]) if segments else None,
                witness=witness)


def main():
    output = dict(frame='right leg, tibia-local mm, normals unit length, negative inside closed target',
                  anatomical_ROI='unresolved; engineering face-centroid masks in proxies(), frozen in first sup world pose (+X anterior,+Y up,+Z right)',
                  c05='NO MATCH', poses=[])
    for suffix in ('', '_fib1'):
        doc = json.loads((ROOT / ('results/boundary_poses_tripod_sup'+suffix+'.json')).read_text())
        meshes = {b: read_mesh(s) for b, s in doc['meshes'].items()}
        faces = {b: meshes[b][1] for b in BONES}
        output['mesh_sha256'] = {b: s['sha256'] for b, s in doc['meshes'].items()}
        for pose in doc['poses']:
            world, local = matrices(pose)
            coords = {b: 1000*transform(meshes[b][0], local[b]) for b in BONES}
            if not output['poses']:
                roi = proxies({b: 1000*transform(meshes[b][0], world[b]) for b in BONES}, faces)
            row = dict(k=pose['k_deg'], label=pose['label'], collisions={}, metrics={})
            for bone in ('fibula', 'tibia'):
                masks = {r: (set(roi[r,'talus']), set(roi[r,bone])) for r, target in PAIRS if target == bone}
                row['collisions'][bone] = collision(coords['talus'], faces['talus'], coords[bone], faces[bone], masks, masks)
                for r in masks:
                    for src, dst in [('talus', bone), (bone, 'talus')]:
                        ids = roi[r,src]
                        row['metrics'][r+'/'+src] = measure(coords[src][faces[src][ids]], ids, coords[dst], faces[dst])
            if pose['label'] == 'last_accepted':
                previous = coords
            else:
                row['same_vertex_max_motion_mm'] = {b: float(np.linalg.norm(coords[b]-previous[b],axis=1).max()) for b in BONES}
            output['poses'].append(row)
    print(json.dumps(output, indent=1))


if __name__ == '__main__':
    main()
