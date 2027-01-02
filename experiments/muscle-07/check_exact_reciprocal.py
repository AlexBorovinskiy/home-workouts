"""Reciprocal exact static audit (QA #8294559076, Nord #8294674514), complementing check_exact_edges.py (muscle edges vs
bone triangles) and check_exact_vertices.py (muscle vertices in bone):
  (a) BONE edges vs MUSCLE triangles (_segs_cross, strict vs boundary-only);
  (b) BONE vertices inside MUSCLE solids (_mesh_parity, UNKNOWN separate). (b) runs only when topology_gate.gate() says
      VALID (edge incidence 2, consistent orientation, no duplicate/degenerate faces, manifold vertex links, no
      self-contact, component nesting/orientation); otherwise the object's containment is not computed (UNKNOWN).
Synthetic controls (QA fixture type): a narrow closed box passing through the interior of a broad closed box's face with
no vertex of either inside the other -> forward 0, reverse > 0 must both be observed, plus a separated negative control."""
import sys, os, json, pickle, time, numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', 'muscle-06')); sys.path.insert(0, HERE); import real_bones as RB


def edges_of(f):
    E = np.sort(np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]]), 1); u, c = np.unique(E, axis=0, return_counts=True); return u, int((c == 1).sum())


def box(lo, hi):
    x0, y0, z0 = lo; x1, y1, z1 = hi
    V = np.array([[x0, y0, z0], [x1, y0, z0], [x1, y1, z0], [x0, y1, z0], [x0, y0, z1], [x1, y0, z1], [x1, y1, z1], [x0, y1, z1]], float)
    F = np.array([[0, 2, 1], [0, 3, 2], [4, 5, 6], [4, 6, 7], [0, 1, 5], [0, 5, 4], [2, 3, 7], [2, 7, 6], [1, 2, 6], [1, 6, 5], [0, 4, 7], [0, 7, 3]])
    return V, F


def cross_count(Va, Fa, Vb, Fb):
    """strict / boundary-only crossings of edges of A against triangles of B."""
    E, _ = edges_of(Fa); st, bd = RB._segs_cross(Va[E[:, 0]], Va[E[:, 1]], Vb[Fb], split=True); return int(st.sum()), int((bd & ~st).sum())


def controls():
    # narrow passes through both z faces of the broad box (no vertex of either inside the other); placed off the
    # face diagonals y=x and y=1-x so that no broad edge touches it
    broad = box((0, 0, 0), (1, 1, 1)); narrow = box((0.40, 0.70, -0.3), (0.46, 0.76, 1.3)); far = box((3, 3, 3), (3.1, 3.1, 3.6))
    fwd = cross_count(*broad, *narrow); rev = cross_count(*narrow, *broad); sep = cross_count(*far, *broad) + cross_count(*broad, *far)
    vin = RB._mesh_parity(broad[0][broad[1]], narrow[0]); return dict(broad_edges_vs_narrow=fwd, narrow_edges_vs_broad=rev, separated=sep,
        narrow_vertices_inside_broad=int(vin.sum()), ok=bool(fwd == (0, 0) and rev[0] > 0 and sum(sep) == 0 and int(vin.sum()) == 0))


if __name__ == '__main__':
    t0 = time.time(); ctl = controls(); print('controls', ctl, flush=True); assert ctl['ok']
    src = open(os.path.join(HERE, 'run_volumetric.py')).read(); exec(src[src.index('BONES ='):src.index('tris = lambda')])
    B = RB.Bones2(os.environ['BONEHUB_DIR'], os.environ['VHM_MANIFEST']); D = pickle.load(open(sys.argv[1], 'rb'))['res']
    bone = {}
    for b in BONES:
        T = RB._bone_tris(B, b)[0].reshape(-1, 3); V, inv = np.unique(T, axis=0, return_inverse=True); bone[b] = (V, inv.reshape(-1, 3))
    tot = dict(topology_valid=0, topology_not_valid=0, objects=0, bone_edges_tested=0, strict=0, boundary=0, bone_vertices_tested=0, inside=0, unknown=0, open_meshes=0); per = {}
    for k, m in D.items():
        if not len(m['f']) or m.get('hidden'): continue
        if os.environ.get('ONLY') and k not in os.environ['ONLY'].split(','): continue
        v = m['v'].astype(float); f = m['f'].astype(np.int64); _, nopen = edges_of(f); tri = v[f]; lo, hi = v.min(0), v.max(0)
        import topology_gate as TG; tg = TG.gate(v, f)   # (b) parity only on a VALID embedded closed oriented surface (QA #8297673003)
        s = bdy = ins = unk = ne = nv = 0; tot['objects'] += 1; tot['open_meshes'] += nopen > 0; tot['topology_valid' if tg['verdict'] == 'VALID' else 'topology_not_valid'] += 1
        for b, (BV, BF) in bone.items():
            E, _ = edges_of(BF); A0, A1 = BV[E[:, 0]], BV[E[:, 1]]; Mi = 0.5 * (A0 + A1); hl = 0.5 * np.linalg.norm(A1 - A0, axis=1)
            sel = np.all((Mi >= lo - hl[:, None]) & (Mi <= hi + hl[:, None]), 1)
            if sel.any():
                st, bd = RB._segs_cross(A0[sel], A1[sel], tri, split=True); s += int(st.sum()); bdy += int((bd & ~st).sum()); ne += int(sel.sum())
            if tg['verdict'] == 'VALID':
                pv = np.all((BV >= lo) & (BV <= hi), 1)
                if pv.any():
                    i = RB._mesh_parity(tri, BV[pv]); u = RB._mesh_parity.last_unknown; ins += int(i.sum()); unk += int((u & ~i).sum()); nv += int(pv.sum())
        per[k] = dict(topology=tg['verdict'], topology_failing=tg['failing'], open_edges=nopen, bone_edges=ne, strict=s, boundary=bdy, bone_vertices=nv, inside=ins, unknown=unk)
        for a, bb in (('bone_edges_tested', ne), ('strict', s), ('boundary', bdy), ('bone_vertices_tested', nv), ('inside', ins), ('unknown', unk)): tot[a] += bb
        print(k, per[k], '%.0fs' % (time.time() - t0), flush=True)
    json.dump(dict(controls=ctl, total=tot, per=per), open(os.environ.get('OUTJ', sys.argv[1] + '.reciprocal.json'), 'w'), indent=1); print(json.dumps(tot))
