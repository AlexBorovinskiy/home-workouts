"""Describe the largest terminal changes on the already frozen paths. No new pose or new test path."""
from tempfile import TemporaryDirectory

import numpy as np

from grid53 import HEADS, require, world
from geometry import mm
from context_cycle import prepare
from exposure import EYES, kernel as rays, screen
from views5 import kernel as raster, projection
from plates_full import spatial
from plates53 import draw_view, FIELDS, SIZE


def focus(q, run):
    chosen = {}
    for k in HEADS:
        for phase, down in (("down", True), ("up", False)):
            candidates = {}
            for name, path in run["paths"].items():
                if (run["tracks"][name]["index"] < 154) != down:
                    continue
                a, b = path[-1]["pair"]
                d = np.linalg.norm(q.local[b][k]-q.local[a][k], axis=1)
                candidates[name] = (float(d.max()), int(d.argmax()))
            name = max(candidates, key=lambda t: candidates[t][0])
            chosen[phase+"_"+k] = dict(head=k, track=name, step_mm=candidates[name][0],
                                       id=candidates[name][1], **run["paths"][name][-1])
    return chosen


def observe(q, run):
    selected = focus(q, run)
    with TemporaryDirectory() as tmp, rays() as so:
        render = raster(tmp)
        for tag, p in selected.items():
            ids, k, j = p["triplet"], p["head"], p["id"]
            obj = q.source[ids[0]][k]
            fan = np.flatnonzero((obj.F == j).any(1))
            marks = np.stack([screen(q, s, so)[:, HEADS.index(k)][:, fan] for s in ids])
            counts = (marks == 0).sum((0, 2))
            names = list(EYES)
            indexes = list(dict.fromkeys([names.index("posterolateral"), int(counts.argmax())]))
            p["centroid_counts"] = dict(zip(names, counts.tolist(), strict=True))
            p["unknown"] = int((marks == 255).sum())
            center = np.mean([mm(q.source[s][k])[j] for s in ids], axis=0)
            points = np.vstack([mm(x) for s in ids for x in q.source[s].values()])
            p["views"] = {}
            for pos in indexes:
                eye = names[pos]
                basis = projection(EYES[eye])
                all_poses = points @ basis
                centers = {60: center @ basis, 480: (all_poses.max(0)+all_poses.min(0))/2}
                views = p["views"][eye] = {}
                for mode in ("C", "F32"):
                    versions = views[mode] = {}
                    tiles = {field: [] for field in FIELDS}
                    for s in ids:
                        scene = {**world(q, s), **q.states[s][mode]}
                        require(len(scene) == 31, "extra-scene")
                        meshes = list(prepare(scene, basis))
                        for field in FIELDS:
                            tiles[field].append(draw_view(render, meshes, centers[field], field))
                    for field in FIELDS:
                        results = versions[str(field)] = dict(center_mm=centers[field].tolist())
                        xy = np.stack([(mm(q.states[s][mode][k])[j] @ basis-centers[field])[:2]
                                       for s in ids])
                        pixels = (SIZE-1)/2+xy*SIZE/field
                        for role in ("pair", "sibling"):
                            n = ids.index(p[role][0])
                            x, y = tiles[field][n:n+2]
                            results[role] = spatial(x, y, pixels[n:n+2].mean(0))
    return selected
