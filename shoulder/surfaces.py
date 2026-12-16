"""Unsigned distances and intersections of complete triangle surfaces, never articular labels."""
import base64
from hashlib import sha256
import json

import fcl
import numpy as np


def buffers(archive, meshes, slots):
    wanted = {meshes[i]['geometry'] for i in slots}
    result, hashes = {}, {}
    for shard in (1, 7):
        b = archive.read(f'ct-geometry-{shard:02d}.js')
        for source in json.loads(b'[' + b[b.index(b'{'):b.rindex(b'}')+1] + b']'):
            key = source['id']
            if key not in wanted:
                continue
            pos = base64.b64decode(source['positionsF32LE'], validate=True)
            idx = base64.b64decode(source.get('indicesLE') or '', validate=True)
            vertices = np.frombuffer(pos, '<f4').reshape(source['positionCount'], 3).astype(float)
            if idx:
                faces = np.frombuffer(idx, '<u%d' % (source['indexBits']//8)).reshape(-1, 3)
            else:
                faces = np.arange(len(vertices)).reshape(-1, 3)
            if key in result or faces.max() >= len(vertices) or not np.isfinite(vertices).all():
                raise ValueError('triangle buffer')
            result[key] = vertices, faces.astype(np.int32)
            hashes[json.loads(key)[2]] = dict(vertices=len(vertices), triangles=len(faces),
                positionsF32LESha256=sha256(pos).hexdigest(), indicesSha256=sha256(idx).hexdigest() if idx else None)
    out = {}
    for i in slots:
        m = meshes[i]
        p, f = result[m['geometry']]
        # viewer.js reverses winding after Z reflection, including for unindexed soup.
        out[i] = (p * [1, 1, -1], f[:, [0, 2, 1]].copy()) if m['mirrorZ'] else (p, f)
    return out, hashes


def model(mesh, world):
    p, triangles = mesh
    bvh = fcl.BVHModel()
    bvh.beginModel(len(triangles), len(p))
    bvh.addSubModel(p @ world[:3, :3].T + world[:3, 3], triangles)
    bvh.endModel()
    return fcl.CollisionObject(bvh)


def intersect(a, b):
    return bool(fcl.collide(a, b, fcl.CollisionRequest(), fcl.CollisionResult()))


def gap(a, b):
    if intersect(a, b):
        return 0.0
    d = fcl.distance(a, b, fcl.DistanceRequest(), fcl.DistanceResult())
    if not np.isfinite(d) or d < 0:
        raise ValueError('invalid unsigned surface distance')
    return 1000 * d


def sweep(mesh_h, mesh_s, h, s):
    # Undo each scapula pose and restore its standing placement; this cancels
    # the common rigid transform without treating a rounded registration as orthogonal.
    stationary = model(mesh_s, s[0])
    hits = [intersect(stationary, model(mesh_h, a)) for a in s[0] @ np.linalg.inv(s) @ h]
    start = np.flatnonzero(np.diff([0, *hits, 0]) == 1)
    end = np.flatnonzero(np.diff([0, *hits, 0]) == -1) - 1
    return np.column_stack((start, end)).tolist()
