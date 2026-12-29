"""MUSCLE-06 EXPERIMENTAL-UNREGISTERED preview (Lead #8185738930): key -> candidate-mask manifest and converters.

Status of everything produced here: EXPERIMENTAL-UNREGISTERED, separate toggle, off by default, not part of
acceptance or registration. The private run (Lead) feeds existing candidates:
  - TP74 zones (#8153409068): per side and level L2-L4, four face sets 'upper', 'lower', 'MLF', 'psoas';
  - crest / rib XII seeds (#8156445288 Anatomy; #8162335899 Lead; #8162914454 Anatomy blind): sparse points.
The bands need ORDERED polylines (K >= 2) whose direction matches across the two ends of a band; this module
turns a face set or sparse seeds into such a polyline by a declared rule and records what it did. It never
invents a missing zone: a key without a candidate is listed as missing and its bands are skipped.
"""
import json, hashlib
import numpy as np
import ql_param as Q

# ONE ordering convention for every QL band end, so both ends of a band run the same way (the analytic checks in
# band_mesh reject a band whose ends run opposite ways; mixing conventions would make that systematic).
# QL fibres run roughly cranio-caudally, so ends are ordered ACROSS the fibres: medial -> lateral, expressed per
# side in each bone's local frame by the private run. MLF/psoas are neighbour zones only (not band ends).
ORDER_AXES = {r: 'medial_to_lateral' for r in ('crest', 'rib', 'upper', 'lower', 'MLF', 'psoas')}

def required_preview_keys(side, registry=None):
    """All keys the preview needs: band ends (shared region keys) + neighbour regions on each TP level."""
    d = registry or Q.load_lead(); ks = set()
    for name, ba, ra, bb, rb in Q.ql_bands(d, side):
        ks |= {Q.patch_key(ba, ra, side), Q.patch_key(bb, rb, side)}
    for nb in d['QL']['neighbors']:
        if nb['side'] == side: ks |= {Q.patch_key(nb['level'], r, side) for r in nb['separate']}
    return sorted(ks, key=str)

def candidate_source(key):
    bone, region = key[0], key[1]
    if region in ('upper', 'lower', 'MLF', 'psoas'):
        return dict(source='TP74 zone (#8153409068)', kind='face_set', zone=f'{bone}_{key[2]}.{region}')
    if region == 'crest':
        return dict(source='crest seeds (#8156445288 / #8162335899 / #8162914454)', kind='sparse_points', zone=f'{bone}.inner_superior_posteromedial_crest')
    if region == 'rib':
        return dict(source='rib XII seeds (#8156445288 / #8162335899 / #8162914454)', kind='sparse_points', zone=f'{bone}.inferior_anterior')
    return dict(source=None, kind=None, zone=None)

def faces_to_polyline(verts_local, faces, face_ids, axis_local, K=4):
    """Face set -> K points: face centroids (area-weighted) binned into K equal ranges along axis_local; each bin's
    weighted centroid is one point, ordered along +axis. Empty bins -> fewer points; < 2 points -> None."""
    F = np.asarray(faces)[sorted(face_ids)]; V = np.asarray(verts_local, float)
    a, b, c = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
    cen = (a + b + c) / 3; w = 0.5 * np.linalg.norm(np.cross(b - a, c - a), axis=1)
    ax = np.asarray(axis_local, float); ax /= np.linalg.norm(ax); x = cen @ ax
    if len(F) == 0 or x.max() - x.min() < 1e-12: return None
    edges = np.linspace(x.min(), x.max(), K + 1); k = np.clip(np.searchsorted(edges, x, 'right') - 1, 0, K - 1)
    pts = [np.average(cen[k == i], axis=0, weights=w[k == i]) for i in range(K) if (k == i).any() and w[k == i].sum() > 0]
    return np.array(pts) if len(pts) >= 2 else None

def seeds_to_polyline(points_local, axis_local, K=None):
    """Sparse seeds -> ordered polyline along +axis_local (no fitting, no smoothing; K=None keeps all seeds)."""
    P = np.asarray(points_local, float)
    if len(P) < 2: return None
    ax = np.asarray(axis_local, float); ax /= np.linalg.norm(ax)
    P = P[np.argsort(P @ ax)]
    if K is not None and K < len(P):
        P = P[np.round(np.linspace(0, len(P) - 1, K)).astype(int)]
    return P

def build_manifest(side, available=None, registry=None):
    """available: optional set of keys for which the private run actually has a candidate. Returns the manifest
    (JSON-serialisable): per key the candidate source, conversion rule and order axis; per band which ends are
    available and whether the band can be attempted; plus the lists of missing keys and skipped bands."""
    d = registry or Q.load_lead(); keys = required_preview_keys(side, d)
    entries = {}
    for k in keys:
        src = candidate_source(k)
        rule = 'faces_to_polyline(K=4, area-weighted bins)' if src['kind'] == 'face_set' else 'seeds_to_polyline(all seeds, no fit)' if src['kind'] else None
        entries[str(k)] = dict(key=list(k), **src, rule=rule, order_axis=ORDER_AXES.get(k[1]),
                               available=(None if available is None else (k in available)))
    bands, skipped = [], []
    for name, ba, ra, bb, rb in Q.ql_bands(d, side):
        ka, kb = Q.patch_key(ba, ra, side), Q.patch_key(bb, rb, side)
        ok = None if available is None else (ka in available and kb in available)
        bands.append(dict(band=name, ends=[list(ka), list(kb)], attemptable=ok,
                          note='per-band sub-patches not available from candidates: shared ends are used (Anatomy: do not copy seeds into every band as exact footprints)'))
        if ok is False: skipped.append(name)
    man = dict(status='EXPERIMENTAL-UNREGISTERED', toggle='off by default', acceptance='not part of acceptance or registration',
               side=side, registry_sha_names='01164078cc0134b900336dde6b02e32421f18eb6c5e803bef24ca482474de374',
               keys=entries, bands=bands, missing=[e['key'] for e in entries.values() if e['available'] is False], skipped_bands=skipped,
               neighbor_mode='built (only built bands; UNKNOWN without faces)',
               run=['convert each available candidate with its rule in its bone-local frame', 'build_ql(binding, patches, side)',
                    'neighbor_check(..., faces=TP74 face sets, built=set(bands))', 'span_profile(..., only=set(bands))',
                    'publish aggregates only: built/invalid/missing counts, neighbor problems/unknown/complete'])
    man['manifest_sha256'] = hashlib.sha256(json.dumps(man, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    return man

if __name__ == '__main__':
    for s in 'LR':
        m = build_manifest(s); print(s, len(m['keys']), 'keys', len(m['bands']), 'bands', m['manifest_sha256'][:12])
