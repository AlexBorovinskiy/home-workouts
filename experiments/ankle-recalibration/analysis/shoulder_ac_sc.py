"""SHOULDER-01 (ANATOMY #7814114746): dense AC (clavicle-scapula) and SC (clavicle-sternum) signed proximity on ALL 481 keys,
control vs coupled rows, from the private deltas only. Signed nearest-vertex distance with area-weighted normals (viewer
winding incl. mirrorZ), both directions; crossing = vertices deeper than -0.1 mm (finer than the -1 mm screen, since AC is
near-contact). Closest-point migration: distance (mm) between the stance and the current closest vertex ON EACH BONE, in that
bone's own frame (no coordinates are written). Inter-key motion is NOT covered (keys are ~9 ms apart; viewer interpolation
not modelled). Not articular registration: no facet masks are used; all-bone proximity."""
import os, sys, json, hashlib
import numpy as np
from scipy.spatial import cKDTree
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..')); sys.path.insert(0, HERE)
os.environ.setdefault('BASE_DIR', '/tmp/bspriv/x')
import shoulder_contacts as C
SC_, Mb, tf, NF, ST = C.SC, C.Mb, C.tf, C.NF, C.ST
inv = np.linalg.inv; m4 = lambda v: np.array(v, float).reshape(4, 4).T

UB = 0.02    # search radius (m): proximity beyond 20 mm is not a contact question; reported as >= 20 mm

def _signed(X, S):
    d, i = S.K.query(X, distance_upper_bound=UB); ok = np.isfinite(d); s_ = np.full(len(X), np.inf)
    s_[ok] = np.where(np.einsum('ij,ij->i', X[ok] - S.V[i[ok]], S.N[i[ok]]) < 0, -d[ok], d[ok]); return s_, np.where(ok, i, -1)

def pair(A, B, P):
    """A (own frame) placed relative to B's frame by P: signed both ways; returns min mm, crossing count, closest vertex ids."""
    sa, ib = _signed(tf(P, A.V), B); sb, _ = _signed(tf(inv(P), B.V), A)
    k = int(np.argmin(sa)); m = min(sa.min(), sb.min())
    return (float(m * 1000) if np.isfinite(m) else float(UB * 1000)), int((sa < -1e-4).sum() + (sb < -1e-4).sum()), k, int(ib[k])

def main(paths):
    out = dict(note=__doc__, variants={})
    for s in 'LR':
        sl = SC_.SLOTS[s]; Scl, Ssc, Sst = C.Surf(C.soup(sl['C'])), C.Surf(C.soup(sl['S'])), C.Surf(C.soup(ST))
        tracks = dict(control=lambda fi: (Mb(fi, sl['C']), Mb(fi, sl['S']), Mb(fi, ST)))
        for p in paths:
            D = json.load(open(p))['frames']
            tracks[os.path.basename(p) + ' sha256=' + hashlib.sha256(open(p, 'rb').read()).hexdigest()[:16]] = (lambda D: lambda fi: (
                m4(D[fi]['delta'][s]['C']) @ Mb(fi, sl['C']), m4(D[fi]['delta'][s]['S']) @ Mb(fi, sl['S']), m4(D[fi]['delta']['T']) @ Mb(fi, ST)))(D)
        for name, f in tracks.items():
            rows = []; ref = None
            for fi in range(NF):
                Wc, Ws, Wt = f(fi)
                ac = pair(Scl, Ssc, inv(Ws) @ Wc); sc = pair(Scl, Sst, inv(Wt) @ Wc)
                if ref is None: ref = (ac[2], ac[3], sc[2], sc[3])
                mig = lambda S, a, b: float(np.linalg.norm(S.V[a] - S.V[b]) * 1000)
                rows.append(dict(row=fi, t=C.RP['frames'][fi]['t'], drop_mm=C.RP['frames'][fi]['pelvisDropMm'], ac_min_mm=ac[0], ac_cross=ac[1], sc_min_mm=sc[0], sc_cross=sc[1],
                                 ac_closest_migration_clavicle_mm=mig(Scl, ac[2], ref[0]), ac_closest_migration_scapula_mm=mig(Ssc, ac[3], ref[1]),
                                 sc_closest_migration_clavicle_mm=mig(Scl, sc[2], ref[2]), sc_closest_migration_sternum_mm=mig(Sst, sc[3], ref[3])))
            w = lambda k: min(rows, key=lambda r: r[k])
            agg = dict(ac_min_mm=w('ac_min_mm')['ac_min_mm'], ac_min_row=w('ac_min_mm')['row'], ac_cross_max=max(r['ac_cross'] for r in rows), ac_cross_keys=sum(r['ac_cross'] > 0 for r in rows),
                       sc_min_mm=w('sc_min_mm')['sc_min_mm'], sc_min_row=w('sc_min_mm')['row'], sc_cross_max=max(r['sc_cross'] for r in rows), sc_cross_keys=sum(r['sc_cross'] > 0 for r in rows),
                       ac_bottom_mm=rows[240]['ac_min_mm'], sc_bottom_mm=rows[240]['sc_min_mm'],
                       max_migration_mm={k: max(r[k] for r in rows) for k in rows[0] if 'migration' in k})
            out['variants'].setdefault(name, {})[s] = dict(summary=agg, rows=rows)
            print(s, name[:30], {k: (round(v, 3) if isinstance(v, float) else v) for k, v in agg.items() if k != 'max_migration_mm'}, {k[:20]: round(v, 1) for k, v in agg['max_migration_mm'].items()}, flush=True)
    return out

if __name__ == '__main__':
    o = main(sys.argv[1:]); json.dump(o, open(os.environ.get('OUT', os.path.join(ROOT, 'results', 'shoulder01_ac_sc_dense.json')), 'w'), indent=1, default=float)
