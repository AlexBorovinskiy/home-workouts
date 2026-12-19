"""Screen for completely enclosed connected components alongside the face-pair test."""
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

from cycle_io import HEADS, require
from run51 import producer
from scene_cycle import bone_world


def components(mesh):
    f = mesh.F
    i, j = f.ravel(), np.roll(f, -1, axis=1).ravel()
    n = len(mesh.V)
    links = coo_matrix((np.ones(len(i), np.uint8), (i, j)), shape=(n, n))
    count, group = connected_components(links, directed=False)
    require((group[f] == group[f[:, :1]]).all(), "face-component")
    return [(np.flatnonzero(group == c), f[group[f[:, 0]] == c]) for c in range(count)]


def envelops(lo, hi, x, y):
    """A necessary condition, including coincident extrema."""
    return bool((lo <= x).all() and (y <= hi).all())


def check(study, bones, skins, evidence):
    meshes = {**skins["k000"], **{k: item[1] for k, item in bones.items()}}
    parts = {k: components(s) for k, s in meshes.items()}
    stats = {**evidence["scene"]["bones"], **evidence["scene"]["skins"]}
    for k in HEADS:
        require(len(components(study.states["k000"]["C"][k])) == 1, "head-connected")
    unavailable = [k for k, item in stats.items() if item["unpaired_edges"] or item["unbalanced_edges"]
                   or any(not len(f) for ids, f in parts[k])]
    result = dict(components={k: len(rows) for k, rows in parts.items()}, unsupported=unavailable,
                  disjoint_pairs=0, ruled_out_by_bounds=0, touching_or_crossing=[], winding=[], nested=[])
    with producer(study.batch) as tc:
        for sid in study.selected:
            extras = {**skins[sid], **{k: bone_world(x, study.poses[sid]) for k, x in bones.items()}}
            for name, obj in extras.items():
                if name in unavailable:
                    continue
                cases = evidence["neighbours"][sid][name]["heads"]
                for k in HEADS:
                    for mode in ("C", "F64", "F32"):
                        key = [sid, name, k, mode]
                        if cases[k][mode]["total"] or cases[k][mode]["strict"]:
                            result["touching_or_crossing"].append(key)
                            continue
                        head = study.states[sid][mode][k]
                        a, b = head.V.min(0), head.V.max(0)
                        for c, (ids, f) in enumerate(parts[name]):
                            cloud = obj.V[ids]
                            l, r = cloud.min(0), cloud.max(0)
                            result["disjoint_pairs"] += 1
                            trials = []
                            if envelops(a, b, l, r):
                                trials.append((name, tc.winding(cloud[:1], head.V, head.F)))
                            if envelops(l, r, a, b):
                                trials.append((k, tc.winding(head.V[:1], obj.V, f)))
                            result["ruled_out_by_bounds"] += int(not trials)
                            for inner, value in trials:
                                require(np.isfinite(value[0]), "containment-number")
                                witness = key + [c, inner, float(value[0])]
                                result["winding"].append(witness)
                                if value[0] > .5:
                                    result["nested"].append(witness)
    return result
