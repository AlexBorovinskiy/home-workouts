"""Rebuild review masks from mesh geometry. These are search windows only."""
from collections import defaultdict
import json
import numpy as np

from geometry import BONES, ROOT, load, matrix, require, sha

# Stable patch codes. No clinical interpretation or approved contacts.
GROUPS = {
    "tibia": ("posterior", "posteromedial", "exclude", "uncertain"),
    "fibula": ("head", "posterior", "exclude", "uncertain"),
    "calcaneus": ("middle", "lower", "exclude", "uncertain"),
}


def groups(name):
    return ["R." + name + "." + code for code in GROUPS[name]]


def connected(tri, mask):
    """Drop speckles under 12 faces. Preserve original triangle numbering."""
    ids = np.flatnonzero(mask)
    _, vertices = np.unique(tri[ids].reshape(-1, 3), axis=0, return_inverse=True)
    adj = defaultdict(set)
    first = {}
    for idx, (a, b, c) in zip(ids.tolist(), vertices.reshape(-1, 3)):
        for pair in ((a, b), (b, c), (c, a)):
            other = first.setdefault(tuple(sorted(pair)), idx)
            adj[idx].add(other)
            adj[other].add(idx)
    kept = []
    while adj:
        todo = [next(iter(adj))]
        part = set()
        while todo:
            face = todo.pop()
            if face not in part:
                part.add(face)
                todo.extend(adj.pop(face) - part)
        if len(part) >= 12:
            kept.extend(part)
    return sorted(kept)


def shaft(name, p, n):
    # TA proximal convention. Recompute directions for each shaft in standing.
    up = np.linalg.eigh(np.cov(p.T))[1][:, -1]
    up *= np.sign(up[1])
    lateral = np.cross([1., 0., 0.], up)
    lateral /= np.linalg.norm(lateral)
    anterior = np.cross(up, lateral)
    require(up[1] > .9 and lateral[2] > .9 and anterior[0] > .9, "shaft orientation")
    depth = (p @ up).max() - p @ up
    d = depth / depth.max()
    posterior = -(n @ anterior)
    medial = -(n @ lateral)
    # Relative to the median centre of each 5 mm band, not global extrema.
    band = (depth / .005).astype(int)
    a, l = p @ anterior, p @ lateral
    back, inner = np.zeros_like(a), np.zeros_like(l)
    for k in np.unique(band):
        sel = band == k
        back[sel] = np.median(a[sel]) - a[sel]
        inner[sel] = np.median(l[sel]) - l[sel]
    limit = .06 if name == "tibia" else .025
    caution = (d < limit) | ((d < .13) & (n @ up > .50))
    valid = ~caution & (abs(n @ up) < .55) & (back > 0)
    if name == "tibia":
        shell = valid & (d < .36) & (inner > 0) & (posterior > .18) & (medial > .45)
        return valid & ~shell & (d < .245) & (posterior > .65), shell, caution
    wall = valid & (posterior > .55) & (medial < .55)
    return wall & (d < .085), wall & (d >= .085) & (d < .30), caution


def heel(p, n):
    # Separate posterior windows from the superior and plantar caution zones.
    x, y, _ = ((p - p.min(0)) / np.ptp(p, axis=0)).T
    posterior = (x < .24) & (n[:, 0] < -.58)
    caution = (x < .28) & ((y >= .54) | (y < .11) | (abs(n[:, 1]) > .72))
    return posterior & ~caution & (y >= .32), posterior & ~caution & (y < .32), caution


def generate(meta, triangles):
    masks = {}
    for name in BONES:
        tri = triangles[name]
        pose = matrix(meta["bones"][name]["localToStanding"])
        v = tri.astype(float) @ pose[:3, :3].T
        p = v.mean(1)
        n = np.cross(v[:, 1] - v[:, 0], v[:, 2] - v[:, 0])
        n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-18)
        require(np.mean(((p - p.mean(0)) * n).sum(1)) > 0, "winding")
        subsets = heel(p, n) if name == "calcaneus" else shaft(name, p, n)
        require(np.max(np.sum(subsets, axis=0)) == 1, "overlap")
        labels = groups(name)
        masks[name] = {key: connected(tri, mask) for key, mask in zip(labels, subsets)}
        require(all(masks[name].values()), "empty seed")
        masks[name][labels[-1]] = []
    return masks


def document(meta, masks):
    # Hash only deterministic initial face IDs, independently of reviewer edits.
    raw = json.dumps(masks, separators=(",", ":"), sort_keys=True).encode()
    return dict(meta=dict(meta, seedMasksSha256=sha(raw), subject="soleus",
                          protocol="INTEGRATION-01 / #7748827418",
                          areaPolicy="manual review only / no contact permission",
                          seedMethod="seeds.py v1 / geometric search windows",
                          reviewRoles={"tibia": "origin search", "fibula": "origin search",
                                       "calcaneus": "shared Achilles insertion search"}),
                patches=masks, landmarks={k: [] for k in BONES},
                notes={p: "" for k in BONES for p in groups(k)})


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="explicitly replace seeds.json")
    args = parser.parse_args()
    output = ROOT / "seeds.json"
    meta, triangles = load()
    masks = generate(meta, triangles)
    expected = document(meta, masks)
    if args.write:
        output.write_text(json.dumps(expected, separators=(",", ":"), sort_keys=True) + "\n")
    require(expected == json.loads(output.read_text()), "seed mismatch")
    for name, patches in masks.items():
        print(name, {k: len(v) for k, v in patches.items()})
