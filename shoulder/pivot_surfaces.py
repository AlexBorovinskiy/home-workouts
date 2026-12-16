"""Fixed face subsets from #7784055323 and whole-mesh checks, no clinical labels."""
from collections import defaultdict

import numpy as np

from .audit import require
from .surfaces import gap, intersect, model


def masks(h, s):
    p, f = s
    seed = 63602
    centre = p[f[seed]].mean(axis=0)
    inside = np.linalg.norm(p-centre, axis=1) <= .010
    candidates = np.flatnonzero(inside[f].all(axis=1))
    # Only weld exact duplicates. Traverse shared edges, never vertex-only neighbours.
    _, inv = np.unique(p[f[candidates].ravel()], axis=0, return_inverse=True)
    neighbours, edges = defaultdict(set), defaultdict(list)
    for n, face in zip(candidates, inv.reshape(-1, 3), strict=True):
        for pair in zip(face, np.roll(face, 1), strict=True):
            edges[tuple(sorted(pair))].append(n)
    for ids in edges.values():
        for n in ids:
            neighbours[n].update(ids)
    kept, pending = set(), {seed}
    while pending:
        n = pending.pop()
        kept.add(n)
        pending.update(neighbours[n] - kept)
    require(len(kept) == 947, 'S subset')
    small_s = p[f[sorted(kept)]].reshape(-1, 3)
    ids = np.r_[10:16, 26:32, 42:48, 59:64]
    return (h[0], h[1][ids]), (small_s, np.arange(len(small_s), dtype=np.int32).reshape(-1, 3))


def runs(hits):
    changes = np.diff(np.r_[0, hits, 0])
    return np.column_stack((np.flatnonzero(changes == 1), np.flatnonzero(changes == -1)-1)).tolist()


def baseline(intervals, qa, probe):
    # QA #7784443698 ruled out a midpoint flip between equal endpoint flags.
    # Resolve only the four mixed brackets directly on the matched B data.
    hits = np.zeros(961, bool)
    for lo, hi in intervals:
        hits[2*lo:2*hi+1] = True
    mixed = np.flatnonzero(hits[:-2:2] != hits[2::2])
    require(len(mixed) == 4, 'baseline brackets')
    for k in mixed:
        hits[2*k+1] = probe(2*k+1)
    require((hits[::2].sum(), hits[1::2].sum()) == qa[:2], 'QA intersection counts')
    return hits


def relative(fixed, moving):
    # Invertible change of frame preserves hits. Bound distortion of unsigned distances.
    undo = fixed[0] @ np.linalg.inv(fixed)
    scale = np.linalg.svd(undo[:, :3, :3], compute_uv=False)
    require(np.max(abs(scale-1)) < 1e-8, 'reference metric')
    return undo @ moving


def sweep(geo, matrices, samples, prior=None, qa=None, original=None):
    H, S, C = geo
    h, s, c = matrices
    ph, ps = masks(H, S)
    scap, clav, subset = model(S, s[0]), model(C, c[0]), model(ps, s[0])
    hs, hc = relative(s, h), relative(c, h)
    hits = np.zeros(len(h), bool)
    if prior is not None:
        hits = baseline(prior['HSintersectionRuns'], qa, lambda n: intersect(model(H, hs[n]), scap))
        first = np.flatnonzero(hits)[0]
        moved = h[first].copy()
        moved[0, 3] += 2.
        moved = s[0] @ np.linalg.solve(s[first], moved)
        require(intersect(model(H, hs[first]), scap) and not intersect(model(H, moved), scap),
                'positive / displaced control')
    # New HC and fixed-subset distance spans. Reuse the existing full HS baseline.
    distances = np.full((len(h), 3), np.nan)
    local_hits = np.zeros(len(h), bool)
    for n in range(len(h)):
        arm = model(H, hs[n])
        if prior is None or n in samples:
            crossing = intersect(arm, scap)
            require(prior is None or crossing == hits[n], 'HS baseline sample')
            hits[n] = crossing
            distances[n, 0] = 0. if crossing else gap(arm, scap)
        if hits[n]:
            local_hits[n] = intersect(arm, subset)
        distances[n, 1] = gap(model(H, hc[n]), clav)
        distances[n, 2] = gap(model(ph, hs[n]), subset)
    if prior is not None:
        for p in prior['poses']:
            require(np.max(abs(distances[2*p['key'], :2]-[p['HSmm'], p['HCmm']])) < 1e-6,
                    'pinned whole-surface samples')
    result = {}
    for label, off in [('keys', 0), ('midpoints', 1)]:
        test, local, d = hits[off::2], local_hits[off::2], distances[off::2]
        base = test if original is None else original[off::2]
        require(not np.any((d[:, 2] == 0) & ~local), 'subset consistency')
        result[label] = dict(HS=int(test.sum()), HSruns=runs(test), newHS=int((test & ~base).sum()),
                             clearedHS=int((base & ~test).sum()), HwithS947=int(local.sum()),
                             HCzero=int((d[:, 1] == 0).sum()), HCminMm=d[:, 1].min(),
                             H23S947zero=int((d[:, 2] == 0).sum()),
                             H23S947minMm=d[:, 2].min(), H23S947maxMm=d[:, 2].max())
        if prior is None:
            result[label].update(HSminMm=d[:, 0].min(), HSmaxMm=d[:, 0].max(),
                                 HSfirstMin=int(d[:, 0].argmin()))
    return hits, result, distances[samples]
