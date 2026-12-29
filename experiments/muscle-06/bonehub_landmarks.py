"""Independent QL landmark candidates from the public BoneHub Visible Human Male meshes (CC BY 4.0), in the same
reference world frame as the project's donor data (donorToReference from data/vhm/manifest-world.json).
Code only: input STL files and the output coordinates stay private (outside the repo); only hashes and aggregates
are reported. Rule-based, no fitting to anyone else's landmarks; regions follow slots_group1.LANDMARKS (Anatomy
#8151386312). Not an attachment confirmation.

Frame check (done before use): +x anterior, +y superior, +z right (sacrum and rib XII posterior to the hip centre,
right hip at larger z). Usage: python3 bonehub_landmarks.py <stl_dir> <manifest-world.json> <out.json>"""
import sys, json, struct, hashlib, itertools, numpy as np

FILES = dict(L2='VERTEBRA_L2.stl', L3='VERTEBRA_L3.stl', L4='VERTEBRA_L4.stl', L1='VERTEBRA_L1.stl',
             hip_L='HIP_LEFT.stl', hip_R='HIP_RIGHT.stl', rib12_L='RIB_12_LEFT.stl', rib12_R='RIB_12_RIGHT.stl')
EX, EY = np.array([1.0, 0, 0]), np.array([0, 1.0, 0])

def load_tris(path, T):
    b = open(path, 'rb').read(); n = struct.unpack('<I', b[80:84])[0]
    v = np.frombuffer(b[84:84 + n * 50], dtype=np.dtype([('n', '<f4', 3), ('v', '<f4', (3, 3)), ('a', '<u2')]))['v'].astype(float)
    v = v * (1e-3 if np.abs(v).max() > 10 else 1.0)
    return v @ T[:3, :3].T + T[:3, 3], hashlib.sha256(b).hexdigest()

def facets(tris):
    a, b, c = tris[:, 0], tris[:, 1], tris[:, 2]; cr = np.cross(b - a, c - a); ar = 0.5 * np.linalg.norm(cr, axis=1)
    nrm = cr / np.maximum(2 * ar, 1e-300)[:, None]; return (a + b + c) / 3, nrm, ar

def wcentroid(cen, w, sel):
    return None if sel.sum() == 0 or w[sel].sum() <= 0 else np.average(cen[sel], axis=0, weights=w[sel])

def unit(v): v = np.asarray(v, float); return v / np.linalg.norm(v)

def tp_corner(cen, nrm, ar, centre, e_lat, which, tau, thr):
    d = (cen - centre) @ e_lat; zone = d >= d.max() - tau
    u = unit((EY if which == 'upper' else -EY) + e_lat)
    return wcentroid(cen, ar, zone & (nrm @ u > thr))

def rib_surface(cen, nrm, ar, e_lat, thr, K=4):
    sel = nrm @ unit(EX - EY) > thr
    if sel.sum() == 0: return None, None
    x = cen[sel] @ e_lat; edges = np.linspace(x.min(), x.max(), K + 1); k = np.clip(np.searchsorted(edges, x, 'right') - 1, 0, K - 1)
    pts = [np.average(cen[sel][k == i], axis=0, weights=ar[sel][k == i]) if (k == i).any() else None for i in range(K)]
    return wcentroid(cen, ar, sel), pts

def crest_inner_lip(cen, nrm, ar, e_lat, h, w, K=4, bin_deg=2.0):
    """Inner lip of the posterior iliac crest, as an edge rather than a surface patch. Around the hip centroid in the
    horizontal (x, lateral) plane, per angular bin: ridge = highest facet; crest top strip = facets within h below
    the ridge; inner lip = facets of that strip within w of the smallest horizontal distance to the hip centroid
    (the pelvic side). Posterior part = bins whose ridge lies behind the hip centroid (x < centroid x)."""
    c = np.average(cen, axis=0, weights=ar); dx = cen[:, 0] - c[0]; dl = (cen - c) @ e_lat
    th = np.degrees(np.arctan2(dx, dl)); b = np.floor(th / bin_deg).astype(int); r = np.hypot(dx, dl)
    lip_pts, lip_w, sel_all = [], [], np.zeros(len(cen), bool)
    for k in np.unique(b):
        m = b == k
        if m.sum() < 5: continue
        top = cen[m, 1].max(); strip = m & (cen[:, 1] >= top - h)
        if not strip.any() or cen[strip][np.argmax(cen[strip, 1]), 0] >= c[0]: continue
        lip = strip & (r <= r[strip].min() + w)
        if not lip.any(): continue
        sel_all |= lip
    if sel_all.sum() == 0: return None, None
    x = cen[sel_all] @ e_lat; edges = np.linspace(x.min(), x.max(), K + 1); kk = np.clip(np.searchsorted(edges, x, 'right') - 1, 0, K - 1)
    pts = [np.average(cen[sel_all][kk == i], axis=0, weights=ar[sel_all][kk == i]) if (kk == i).any() else None for i in range(K)]
    return wcentroid(cen, ar, sel_all), pts

def point_spreads_mm(variants):
    """Per polyline point (same K bins in every variant): max distance from the per-point median, and how many
    variants left that bin empty (Lead #8192332974: a stable centre does not make each point stable)."""
    K = max(len(v) for v in variants); out = []
    for i in range(K):
        P = [v[i] for v in variants if i < len(v) and v[i] is not None]; miss = len(variants) - len(P)
        if not P: out.append(dict(spread_mm=None, empty=miss)); continue
        P = np.array(P); med = np.median(P, 0); out.append(dict(spread_mm=round(float(np.linalg.norm(P - med, axis=1).max() * 1e3), 2), empty=miss))
    return out

def spread_mm(pts):
    P = np.array([p for p in pts if p is not None]); med = np.median(P, 0)
    return float(np.linalg.norm(P - med, axis=1).max() * 1e3), med

def run(stl_dir, manifest_path):
    T = np.array(json.load(open(manifest_path))['donorToReference']); F, sha = {}, {}
    for k, f in FILES.items():
        t, sha[k] = load_tris(f'{stl_dir}/{f}', T); F[k] = facets(t)
    mid_z = 0.5 * (F['hip_L'][0][:, 2].mean() + F['hip_R'][0][:, 2].mean())
    out, agg, mids = {}, {}, {}
    for side, sg in (('L', -1.0), ('R', 1.0)):
        e_lat = np.array([0, 0, sg])
        for L in ('L1', 'L2', 'L3', 'L4'):
            cen, nrm, ar = F[L]; centre = np.average(cen, axis=0, weights=ar); mids[L] = centre[2]
            for which in ('upper', 'lower'):
                vals = [tp_corner(cen, nrm, ar, centre, e_lat, which, tau, thr) for tau, thr in itertools.product((0.004, 0.006, 0.008), (0.3, 0.5, 0.7))]
                s, med = spread_mm(vals); key = f'{L}.{which}.{side}'; out[key] = med.tolist(); agg[key] = dict(spread_mm=round(s, 2), variants=len([v for v in vals if v is not None]))
        cen, nrm, ar = F[f'rib12_{side}']
        res = [rib_surface(cen, nrm, ar, e_lat, thr) for thr in (0.3, 0.5, 0.7)]
        s, med = spread_mm([r[0] for r in res]); pl = [p.tolist() if p is not None else None for p in res[1][1]]
        out[f'rib12.rib.{side}'] = dict(centroid=med.tolist(), polyline=pl)
        agg[f'rib12.rib.{side}'] = dict(spread_mm=round(s, 2), points=point_spreads_mm([r[1] for r in res]))
        cen, nrm, ar = F[f'hip_{side}']
        res = [crest_inner_lip(cen, nrm, ar, e_lat, h, w) for h, w in itertools.product((0.002, 0.003, 0.004), (0.001, 0.002, 0.003))]
        s, med = spread_mm([r[0] for r in res]); mid = res[4]
        out[f'hip.crest.{side}'] = dict(centroid=med.tolist(), polyline=[p.tolist() if p is not None else None for p in mid[1]])
        agg[f'hip.crest.{side}'] = dict(spread_mm=round(s, 2), points=point_spreads_mm([r[1] for r in res]))
    # bilateral self-consistency: mirror R across the mid-sagittal plane z = mid_z and compare with L (aggregate only)
    sym = {}
    for k in out:
        if k.endswith('.R'):
            r = np.array(out[k]['centroid'] if isinstance(out[k], dict) else out[k]); l = np.array(out[k[:-1] + 'L']['centroid'] if isinstance(out[k[:-1] + 'L'], dict) else out[k[:-1] + 'L'])
            mz = mids.get(k.split('.')[0], mid_z); r[2] = 2 * mz - r[2]; sym[k[:-2]] = round(float(np.linalg.norm(r - l) * 1e3), 1)
    return dict(frame='reference world (donor zero), metres', stl_sha256=sha, landmarks=out), dict(spread=agg, mirror_LR_mm=sym)

if __name__ == '__main__':
    priv, agg = run(sys.argv[1], sys.argv[2])
    s = json.dumps(priv, indent=1, sort_keys=True); open(sys.argv[3], 'w').write(s)
    print(json.dumps(dict(private_sha256=hashlib.sha256(s.encode()).hexdigest(), stl_sha256=priv['stl_sha256'], **agg), indent=1))
