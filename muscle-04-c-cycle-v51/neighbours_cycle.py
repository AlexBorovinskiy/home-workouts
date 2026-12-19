"""Screen the two changed heads against synchronized, actually exported C neighbours."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import multiprocessing as mp

import numpy as np

from cycle_io import HEADS, ci, require, sha
from capture_cycle import EXTRA_SKINS
from geometry import box_pairs, mm
from inclusive import POSITIVE, classify_pairs, strict
from neighbours5 import Mesh, distance, locator
from scene_cycle import bone_world

SAMPLED = ("tibialis_post", "tibia", "fibula", "fibularis_longus", "fibularis_brevis")


def candidates(obj, lo, hi):
    v = obj.V.astype(float)
    if (v.max(0) < lo).any() or (v.min(0) > hi).any():
        return np.empty(0, dtype=int)
    tri = v[obj.F]
    return np.flatnonzero(((tri.max(1) >= lo) & (tri.min(1) <= hi)).all(1))


def reduced(obj, ids):
    """Only used after conservative box culling. Preserve indices for the report."""
    faces, back = np.unique(ids, return_inverse=True)
    take, inverse = np.unique(obj.F[faces], return_inverse=True)
    return Mesh(obj.V[take], inverse.reshape(-1, 3)), faces, back.ravel()


def crossings(a, b, subset):
    v, u = a.V.astype(float), b.V.astype(float)
    gap = np.maximum(0., np.maximum(v.min(0)-u.max(0), u.min(0)-v.max(0)))
    pairs = box_pairs(v[a.F], u[b.F[subset]]) if len(subset) else np.empty((0, 2), dtype=np.intp)
    witness = {}
    if len(pairs):
        aa, ii, x = reduced(a, pairs[:, 0])
        bb, jj, y = reduced(b, subset[pairs[:, 1]])
        pairs = np.column_stack((x, y))
        exact = classify_pairs(aa, bb, pairs)
        proper = strict(aa, bb, pairs)
        for (i, j), (kind, value, _) in exact.items():
            witness[int(ii[i]), int(jj[j])] = [kind, value, (i, j) in proper]
        unpaired = [[int(ii[i]), int(jj[j])] for i, j in sorted(proper - set(exact))]
    else:
        unpaired = []
    return dict(box_lower_mm=float(np.linalg.norm(gap)*1000), candidates=len(pairs),
                kinds=dict(Counter(e[0] for e in witness.values())),
                pairs=[[i, j, *v] for (i, j), v in sorted(witness.items())],
                total=len(witness), strict=sum(int(e[2]) for e in witness.values())+len(unpaired),
                strict_only=unpaired, positive=sum(e[0] in POSITIVE for e in witness.values()))


def sample_patch(tree, s, patch):
    """Vertices, unique edge midpoints and face centres on one frozen set of IDs."""
    f = s.F[patch]
    if not len(f):
        return dict(faces=0, samples=0, min_sample_mm=None)
    edges = np.unique(np.sort(np.stack([f, np.roll(f, -1, 1)], axis=2).reshape(-1, 2), 1), axis=0)
    v = mm(s)
    p = np.vstack([v[np.unique(f)], v[edges].mean(1), v[f].mean(1)])
    d = distance(tree, p)
    return dict(faces=len(f), samples=len(p), min_sample_mm=float(d.min()))


def same_frame(sid, pose, states, extra, bones):
    worlds = {**extra, **{k: bone_world(pair, pose) for k, pair in bones.items()}}
    require(set(worlds) == set(bones) | set(EXTRA_SKINS) and len(worlds) == 27, "scene-count")
    rows = {}
    for name, obj in worlds.items():
        info = rows[name] = dict(V_sha256=sha(obj.V.tobytes()), F_sha256=sha(obj.F.tobytes()), heads={})
        tree = None
        for k in HEADS:
            raw = states["C"][k]
            idx = np.flatnonzero((raw.ids[:, 1] > 0) & (raw.ids[:, 1] < raw.count-1))
            expanded = np.zeros(len(raw.V), bool)
            c = raw.C[raw.ids[idx, 1]]
            expanded[idx] = (np.linalg.norm(states["F64"][k].V[idx]-c, axis=1)
                             > np.linalg.norm(raw.V[idx].astype(float)-c, axis=1))
            patch = expanded[raw.F].any(1)
            cloud = np.vstack([s[k].V for s in states.values()])
            subset = candidates(obj, cloud.min(0), cloud.max(0))
            scores = info["heads"][k] = {}
            for mode in ("C", "F64", "F32"):
                s = states[mode][k]
                rec = scores[mode] = crossings(s, obj, subset)
                if name in SAMPLED:
                    if tree is None and patch.any():
                        tree = locator(obj)
                    rec["patch"] = sample_patch(tree, s, patch)
                positive = {(i, j) for i, j, kind, *_ in rec["pairs"] if kind in POSITIVE}
                if mode == "C":
                    before = positive
                rec["new_pairs"] = len(positive-before)
                rec["lost_pairs"] = len(before-positive)
                rec["retained_pairs"] = len(positive & before)
                rec["outward_pairs"] = sum(bool(patch[i]) for i, j in positive)
    print("synchronized", sid, "targets", len(rows), "affected",
          [k for k, value in rows.items() if any(x["total"] for h in value["heads"].values()
                                                for x in h.values())], flush=True)
    return rows


def work(sid):
    poses, surfaces, extra, bones = _inputs
    return same_frame(sid, poses[sid], surfaces[sid], extra[sid], bones)


def screen(poses, surfaces, extra, bones, workers=3):
    global _inputs
    _inputs = poses, surfaces, extra, bones
    try:
        with ProcessPoolExecutor(max_workers=workers, mp_context=mp.get_context("fork")) as pool:
            out = dict(zip(extra, pool.map(work, extra), strict=True))
    finally:
        _inputs = None
    return out
