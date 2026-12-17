"""SHOULDER-01 contact diagnostic for the coupled rows (private JSON) against the control: signed nearest distances
scapula-ribs, clavicle-ribs and humerus-scapula, plus the humeral-head sphere (candidate) to the scapula surface.
Everything is evaluated in the sternum frame of each key, where the ribs are rigid; candidate poses are reconstructed
from the private deltas only (M_new = D @ M_base), not from the generator internals (independent of its code path).
Signed distance: nearest vertex of the target surface + its area-weighted normal (outward from winding; mirrorZ meshes
re-wound as the viewer does). Penetration = vertices with signed distance < -1 mm. Coarse AAH humerus (309 vertices):
its numbers are a screening value, not a contact criterion. Output: summary only (no coordinates).
Usage: BASE_DIR=... python3 shoulder_contacts.py coupled_g1.json [coupled_g0.json ...]"""
import os, sys, json, base64, glob, hashlib
import numpy as np
from scipy.spatial import cKDTree
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..')); sys.path.insert(0, HERE)
os.environ.setdefault('BASE_DIR', '/tmp/bspriv/x')
import shoulder_coupled as SC
RP, GEO, Mb, tf = SC.RP, SC.GEO, SC.Mb, SC.tf
ST = SC.ST; NF = SC.NF
_ID = lambda m: json.loads(m['id']) if m['id'].startswith('[') else [m['id']] * 3
RIBS = {s: [i for i, m in enumerate(RP['meshes']) if _ID(m)[0] == 'CTThorax' and _ID(m)[2].endswith('_' + s)] + [ST] for s in 'LR'}

def soup(i):
    g = GEO[RP['meshes'][i]['geometry']]; P = np.frombuffer(base64.b64decode(g['positionsF32LE']), '<f4').reshape(-1, 3).astype(float)
    if 'indicesLE' in g: P = P[np.frombuffer(base64.b64decode(g['indicesLE']), '<u4' if int(g['indexBits']) == 32 else '<u2').astype(int)]
    T = P.reshape(-1, 3, 3)
    if RP['meshes'][i]['mirrorZ']: T = T * np.array([1, 1, -1.0]); T = T[:, [0, 2, 1]]       # reflect + rewind (viewer)
    return T

def surface(T):
    """unique vertices + area-weighted vertex normals of a triangle soup (n,3,3)."""
    q = np.round(T.reshape(-1, 3) * 1e6).astype(np.int64); u, inv = np.unique(q, axis=0, return_inverse=True); inv = inv.ravel(); V = u / 1e6
    fn = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]); N = np.zeros_like(V)
    for j in range(3): np.add.at(N, inv[j::3], fn)
    return V, N / (np.linalg.norm(N, axis=1, keepdims=True) + 1e-15)

class Surf:
    def __init__(s, T): s.V, s.N = surface(T); s.K = cKDTree(s.V)
    def signed(s, X):
        d, i = s.K.query(X); return np.where(np.einsum('ij,ij->i', X - s.V[i], s.N[i]) < 0, -d, d)

def gap(A, P, B):
    """signed min gap (mm) and penetrating-vertex count, both directions, between surface A placed by 4x4 P and static B.
    No per-key tree build: A->B queries B's tree with placed A vertices; B->A queries A's own tree with B mapped into A's frame."""
    ga = B.signed(tf(P, A.V)); gb = A.signed(tf(np.linalg.inv(P), B.V))
    return float(min(ga.min(), gb.min()) * 1000), int((ga < -1e-3).sum() + (gb < -1e-3).sum())

class Cropped(Surf):
    def __init__(s, V, N): s.V, s.N = V, N; s.K = cKDTree(V)

def main(paths):
    rows_sel = sorted(set([0, 240, 480] + list(range(0, NF, 24)) + [min(range(241), key=lambda i: abs(RP['frames'][i]['pelvisDropMm'] - d)) for d in (250, 310, 325)]))
    inv = np.linalg.inv; S_T = {fi: Mb(fi, ST) for fi in range(NF)}
    loc = lambda fi, i, T: tf(inv(S_T[fi]) @ Mb(fi, i), T.reshape(-1, 3)).reshape(-1, 3, 3)          # control, sternum frame of key fi
    out = dict(rows=rows_sel, variants={})
    for s in os.environ.get('SIDES', 'LR'):
        sl = SC.SLOTS[s]
        ribs_full = Surf(np.vstack([loc(0, i, soup(i)) for i in RIBS[s]]))                           # rigid in the sternum frame
        Tsc, Tcl, Thu = soup(sl['S']), soup(sl['C']), soup(sl['H'])
        side = SC.Side(s, Mb(0, ST)); r_head = side.head_r
        Ssc, Scl = Surf(Tsc), Surf(Tcl); Vhu = np.unique(np.round(Thu.reshape(-1, 3), 9), axis=0)
        # crop the ribs to the girdle region (control placement +-80 mm; candidates move the girdle by far less)
        box = np.vstack([tf(inv(S_T[0]) @ Mb(0, sl['S']), Ssc.V), tf(inv(S_T[0]) @ Mb(0, sl['C']), Scl.V)])
        keep = np.all((ribs_full.V > box.min(0) - 0.08) & (ribs_full.V < box.max(0) + 0.08), axis=1); ribs = Cropped(ribs_full.V[keep], ribs_full.N[keep])
        def evaluate(Wsc, Wcl, Whu, WT):
            A = inv(WT); Psc, Pcl, Phu = A @ Wsc, A @ Wcl, A @ Whu
            g_sr = gap(Ssc, Psc, ribs); g_cr = gap(Scl, Pcl, ribs)
            Q = inv(Psc) @ Phu; hs = Ssc.signed(tf(Q, Vhu)); hd = Ssc.signed(tf(Q, side.gh_local[None]))[0]
            return dict(scapula_rib_min_mm=g_sr[0], scapula_rib_pen=g_sr[1], clavicle_rib_min_mm=g_cr[0], clavicle_rib_pen=g_cr[1],
                        humerus_scapula_min_mm=float(hs.min() * 1000), humerus_scapula_pen=int((hs < -1e-3).sum()),
                        head_centre_to_scapula_mm=float(hd * 1000), head_gap_proxy_mm=float((hd - r_head) * 1000))
        variants = dict(control=lambda fi: (Mb(fi, sl['S']), Mb(fi, sl['C']), Mb(fi, sl['H']), S_T[fi]))
        for p in paths:
            D = json.load(open(p)); tag = os.path.basename(p)
            def mk(D):
                def f(fi):
                    d = D['frames'][fi]['delta']; m = lambda v: np.array(v, float).reshape(4, 4).T
                    return m(d[s]['S']) @ Mb(fi, sl['S']), m(d[s]['C']) @ Mb(fi, sl['C']), m(d[s]['H']) @ Mb(fi, sl['H']), m(d['T']) @ S_T[fi]
                return f
            variants[tag + ' sha256=' + hashlib.sha256(open(p, 'rb').read()).hexdigest()[:16]] = mk(D)
        for name, f in variants.items():
            res = [dict(row=fi, t=RP['frames'][fi]['t'], drop_mm=RP['frames'][fi]['pelvisDropMm'], **evaluate(*f(fi))) for fi in rows_sel]
            agg = {k: (min(r[k] for r in res) if not k.endswith('_pen') else max(r[k] for r in res)) for k in res[0] if k not in ('row', 't', 'drop_mm')}
            out['variants'].setdefault(name, {})[s] = dict(worst=agg, per_row=res)
            print(s, name[:40], {k: round(v, 2) if isinstance(v, float) else v for k, v in agg.items()})
    return out

if __name__ == '__main__':
    o = main(sys.argv[1:]); json.dump(o, open(os.environ.get('OUT', os.path.join(ROOT, 'results', 'shoulder01_contacts_summary.json')), 'w'), indent=1, default=float)
