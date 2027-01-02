"""BodyParts3D 4.0 OBJ loader. BP3D frame: mm, x = left, y = posterior, z = superior (LPS, right-handed).
Project frame: metres, +x anterior, +y superior, +z right (right-handed). Mapping is a pure rotation (no mirror):
  X = -y/1000, Y = z/1000, Z = -x/1000."""
import numpy as np, os, collections
ROOT = os.environ.get('BP3D_DIR', 'bp3d/obj')


def load_obj(fj):
    for sub in ('isa_BP3D_4.0_obj_99', 'partof_BP3D_4.0_obj_99'):
        p = os.path.join(ROOT, sub, fj + '.obj')
        if os.path.exists(p): break
    V = []; F = []
    for l in open(p):
        if l.startswith('v '): V.append(l.split()[1:4])
        elif l.startswith('f '): F.append([int(t.split('/')[0]) - 1 for t in l.split()[1:4]])
    V = np.asarray(V, float); F = np.asarray(F, np.int64)
    # BP3D OBJ vertices are duplicated at polygon-group seams: weld exact duplicates (1e-4 mm) -> closed 2-manifold
    q = np.round(V / 1e-4).astype(np.int64); u, first, inv = np.unique(q, axis=0, return_index=True, return_inverse=True); V = V[first]; F = inv.reshape(-1)[F]
    F = F[(F[:, 0] != F[:, 1]) & (F[:, 1] != F[:, 2]) & (F[:, 0] != F[:, 2])]
    return np.stack([-V[:, 1], V[:, 2], -V[:, 0]], 1) / 1000.0, F


def names(path=os.environ.get('BP3D_LIST', 'bp3d/raw/isa_element_parts.txt')):
    d = collections.defaultdict(list)
    for l in open(path).read().splitlines()[1:]:
        c, n, fj = l.split('\t'); d[n].append(fj)
    return d
