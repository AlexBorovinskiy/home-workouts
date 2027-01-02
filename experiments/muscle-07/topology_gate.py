"""Topology precondition for ray-parity containment (QA #8297673003, Nord #8297820206).
Parity is only meaningful on an embedded closed oriented surface. A mesh is VALID only if ALL hold:
  T1 no degenerate faces (repeated index or zero area);
  T2 no duplicate faces: same index set, or same geometric triangle through separate vertex indices (coincident shells);
  T3 every undirected edge has incidence exactly 2, and every directed edge occurs exactly once (consistent orientation);
  T4 vertex-link manifoldness: the faces around each vertex form ONE edge-connected fan (no pinched vertices);
  T5 no self-intersection: no edge meets the interior of a non-incident face of the same mesh (exact _pair_hits),
     and no edge touches the boundary of a non-incident face (undecidable contact -> UNKNOWN, not VALID);
  T6 per connected component signed volume != 0; containment tree by parity: nesting depth even -> must be outward
     (V>0), odd -> must be inward (V<0) (alternating oriented solid, e.g. outward/inward/outward islands allowed);
     a host test with UNKNOWN parity -> UNKNOWN (QA #8299677467).
Verdict VALID / INVALID / UNKNOWN with the failing tests; callers must not run parity unless VALID."""
import os, sys, numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', 'muscle-06')); import real_bones as RB
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components


def _components(f, nv):
    E = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]]); m = coo_matrix((np.ones(len(E)), (E[:, 0], E[:, 1])), shape=(nv, nv))
    n, lab = connected_components(m, directed=False); return n, lab


def self_cross(v, f, chunk=20000):
    """strict / boundary-only contacts of each edge with NON-incident faces (pair level)."""
    E = np.unique(np.sort(np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]]), 1), axis=0)
    T = v[f]; c = T.mean(1); rk = RB._RadKD(c, np.linalg.norm(T - c[:, None], axis=-1).max(1))
    A0, A1 = v[E[:, 0]], v[E[:, 1]]; mid = 0.5 * (A0 + A1); hl = 0.5 * np.linalg.norm(A1 - A0, axis=1); st = bd = 0
    for k0 in range(0, len(E), chunk):
        si, ti = rk.pairs(mid[k0:k0 + chunk], hl[k0:k0 + chunk])
        if not len(si): continue
        g = si + k0; inc = (f[ti] == E[g, 0:1]).any(1) | (f[ti] == E[g, 1:2]).any(1); g, ti = g[~inc], ti[~inc]
        if not len(g): continue
        hit, _ = RB._pair_hits(A0[g], A1[g] - A0[g], T[ti]); bnd = RB._pair_hits.last_boundary
        st += int((hit & ~bnd).sum()); bd += int(bnd.sum())
    return st, bd


def gate(v, f, self_test=True):
    v = np.asarray(v, float); f = np.asarray(f, np.int64); r = {}; bad = []; unk = []
    T = v[f]; area2 = np.linalg.norm(np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]), axis=1)
    r['T1_degenerate'] = int(((f[:, 0] == f[:, 1]) | (f[:, 1] == f[:, 2]) | (f[:, 0] == f[:, 2]) | (area2 == 0)).sum())
    fs = np.sort(f, 1); _, c1 = np.unique(fs, axis=0, return_counts=True)
    o = np.lexsort((T[:, :, 2], T[:, :, 1], T[:, :, 0]), axis=-1); Ts = np.take_along_axis(T, o[:, :, None], 1).reshape(len(f), 9)
    _, c2 = np.unique(Ts, axis=0, return_counts=True)   # same triangle by exact coordinates, whatever the vertex indices
    r['T2_duplicate_index_faces'] = int((c1 > 1).sum()); r['T2_duplicate_geometric_faces'] = int((c2 > 1).sum())
    Ed = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]]); Eu, cu = np.unique(np.sort(Ed, 1), axis=0, return_counts=True); _, cd = np.unique(Ed, axis=0, return_counts=True)
    r['T3_edges_incidence_ne_2'] = int((cu != 2).sum()); r['T3_directed_edges_repeated'] = int((cd > 1).sum())
    # T4: around each vertex, faces connected through shared edges containing that vertex must form one fan
    nv = len(v); inc = np.repeat(np.arange(len(f)), 3); vv = f.ravel(); order = np.argsort(vv, kind='stable'); vv, inc = vv[order], inc[order]
    starts = np.searchsorted(vv, np.arange(nv + 1)); pinched = 0
    # edge -> faces map via directed edges (a,b) in face fi
    key = {}
    for fi, (a, b, c) in enumerate(f.tolist()):
        for p, q in ((a, b), (b, c), (c, a)): key.setdefault((min(p, q), max(p, q)), []).append(fi)
    for x in range(nv):
        F = inc[starts[x]:starts[x + 1]]
        if len(F) == 0: continue
        Fs = set(F.tolist()); seen = {int(F[0])}; stack = [int(F[0])]
        while stack:
            fi = stack.pop()
            for y in f[fi].tolist():
                if y == x: continue
                for nb in key.get((min(x, y), max(x, y)), []):
                    if nb in Fs and nb not in seen: seen.add(nb); stack.append(nb)
        pinched += len(seen) != len(Fs)
    r['T4_nonmanifold_vertices'] = int(pinched)
    if self_test: r['T5_self_strict'], r['T5_self_boundary'] = self_cross(v, f)
    n, lab = _components(f, nv); fl = lab[f[:, 0]]; vol = np.zeros(n)
    np.add.at(vol, fl, np.einsum('ij,ij->i', T[:, 0], np.cross(T[:, 1], T[:, 2])) / 6.0); r['components'] = int(n)
    r['T6_zero_volume_components'] = int((vol == 0).sum())
    # containment tree (QA #8299677467): depth = number of OTHER components containing a vertex of this one; a valid
    # oriented solid alternates orientation with depth (even -> outward, odd -> inward). Any UNKNOWN parity -> UNKNOWN.
    rep = {k: v[lab == k][0] for k in range(n)}; depth = np.zeros(n, int); unk_host = 0
    for k in range(n):
        for j in range(n):
            if j == k: continue
            ins = RB._mesh_parity(T[fl == j], rep[k][None]); u = bool(RB._mesh_parity.last_unknown[0])
            if u: unk_host += 1
            elif ins[0]: depth[k] += 1
    bad_orient = int(((depth % 2 == 0) & (vol < 0)).sum() + ((depth % 2 == 1) & (vol > 0)).sum())
    r['T6_orientation_vs_depth'] = bad_orient; r['T6_unknown_host'] = unk_host; r['T6_max_depth'] = int(depth.max()) if n else 0
    r['T6_cavities'] = int(((depth % 2 == 1) & (vol < 0)).sum())
    for k in ('T1_degenerate', 'T2_duplicate_index_faces', 'T2_duplicate_geometric_faces', 'T3_edges_incidence_ne_2', 'T3_directed_edges_repeated',
              'T4_nonmanifold_vertices', 'T5_self_strict', 'T6_zero_volume_components', 'T6_orientation_vs_depth'):
        if r.get(k, 0): bad.append(k)
    if r.get('T5_self_boundary', 0): unk.append('T5_self_boundary')
    if r.get('T6_unknown_host', 0): unk.append('T6_unknown_host')
    if not self_test: unk.append('T5_not_run')
    r['verdict'] = 'INVALID' if bad else ('UNKNOWN' if unk else 'VALID'); r['failing'] = bad + unk; return r
