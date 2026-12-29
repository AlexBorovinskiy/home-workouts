"""MUSCLE-06 group 1: experimental parametric quadratus lumborum (Anatomy #8151386312 ACCEPT as experiment).

Reconstruction, attachments UNKNOWN / not_confirmed. No donor or third-party geometry, no sizes, PCSA or force.
Inputs are anchor patches supplied in each bone's LOCAL frame (metres) by Lead/Nord from their private masks;
this module never sees world data of the donor and is tested on synthetic anchors only.

Per Anatomy: three fascicle groups (iliocostal ilium<->rib XII, iliolumbar ilium<->TP, lumbocostal TP<->rib XII),
separate local anchor for every bone end (no common centre, no rigid pelvis skin), deformable span between them.
Each band is a closed slab: a ruled sheet between origin and insertion polylines, offset +-h(s)/2 along the
sheet normal with h(s) = h_end + (h_mid - h_end) * sin(pi s). h is an illustrative display thickness only; it does not
scale with span length, so enclosed volume changes with the span (display, not a volume model).
"""
import numpy as np
import geom_checks as GC

class BandInvalid(ValueError):
    pass

def _band_frame(PA, PB, ns):
    s = np.linspace(0, 1, ns)[:, None, None]
    return (1 - s) * PA[None] + s * PB[None]                 # (ns, K, 3) ruled sheet

def _normals(S, ref):
    du = np.gradient(S, axis=1); ds = np.gradient(S, axis=0)
    n = np.cross(du, ds); n /= np.linalg.norm(n, axis=-1, keepdims=True)
    if np.dot(n.reshape(-1, 3).mean(0), ref) < 0: n = -n     # consistent side
    return n

def band_mesh(binding, slot_a, local_a, slot_b, local_b, ns=12, h_end=0.002, h_mid=0.008, ref_dir=(1.0, 0.0, 0.0), min_width_m=5e-4):
    """Returns verts (T, V, 3) and faces (F, 3) of one closed band. local_a/local_b: (K, 3) local polylines.
    Raises BandInvalid if endpoint order disagrees or the ruled sheet collapses / flips anywhere on the span
    (checked analytically, all 271 frames). Order is never flipped silently."""
    la, lb = np.asarray(local_a, float), np.asarray(local_b, float)
    if la.shape != lb.shape or la.ndim != 2 or la.shape[1] != 3 or la.shape[0] < 2:
        raise ValueError('origin and insertion polylines must both be (K>=2, 3)')
    K = la.shape[0]
    PA = np.stack([binding.position(slot_a, p) for p in la], 1)   # (T, K, 3), each end follows its own bone
    PB = np.stack([binding.position(slot_b, p) for p in lb], 1)
    probs = GC.band_validity(PA, PB, list(range(PA.shape[0])), min_width_m)
    if probs: raise BandInvalid('; '.join(probs[:5]) + (f' (+{len(probs)-5} more)' if len(probs) > 5 else ''))
    s = np.linspace(0, 1, ns)
    h = (h_end + (h_mid - h_end) * np.sin(np.pi * s))[:, None, None]
    ref = np.asarray(ref_dir, float); prev = None; out = []
    for t in range(PA.shape[0]):
        S = _band_frame(PA[t], PB[t], ns)
        n = _normals(S, ref if prev is None else prev)
        prev = n.reshape(-1, 3).mean(0)                          # temporal continuity of the side
        top, bot = S + 0.5 * h * n, S - 0.5 * h * n
        out.append(np.concatenate([top.reshape(-1, 3), bot.reshape(-1, 3)]))
    verts = np.stack(out)
    faces = _slab_faces(ns, K)
    v0 = verts[0]; vol0 = np.einsum('fi,fi->f', v0[faces[:, 0]], np.cross(v0[faces[:, 1]], v0[faces[:, 2]])).sum()
    if vol0 < 0: faces = faces[:, ::-1].copy()                  # outward orientation, fixed for all frames
    return verts, faces

def _slab_faces(ns, K):
    idx = lambda layer, i, j: layer * ns * K + i * K + j
    f = []
    for i in range(ns - 1):
        for j in range(K - 1):
            a, b, c, d = idx(0, i, j), idx(0, i, j + 1), idx(0, i + 1, j + 1), idx(0, i + 1, j)
            f += [(a, b, c), (a, c, d)]
            a, b, c, d = idx(1, i, j), idx(1, i, j + 1), idx(1, i + 1, j + 1), idx(1, i + 1, j)
            f += [(a, c, b), (a, d, c)]
    def wall(pairs):   # pairs: ordered list of (top, bottom) along a boundary loop segment
        for (t0, b0), (t1, b1) in zip(pairs[:-1], pairs[1:]):
            f.extend([(t0, b0, b1), (t0, b1, t1)])
    wall([(idx(0, 0, j), idx(1, 0, j)) for j in range(K)])                 # origin cap
    wall([(idx(0, ns - 1, j), idx(1, ns - 1, j)) for j in range(K)][::-1])  # insertion cap
    wall([(idx(0, i, 0), idx(1, i, 0)) for i in range(ns)][::-1])           # side j=0
    wall([(idx(0, i, K - 1), idx(1, i, K - 1)) for i in range(ns)])         # side j=K-1
    return np.array(f, dtype=np.int64)

def mesh_checks(verts, faces):
    """Closed 2-manifold (each directed edge once, reversed once), finite, signed volume per frame."""
    e = np.concatenate([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]])
    directed = {tuple(x) for x in e.tolist()}
    closed = len(directed) == len(e) and all((b, a) in directed for a, b in directed)
    v = verts; a, b, c = v[:, faces[:, 0]], v[:, faces[:, 1]], v[:, faces[:, 2]]
    vol = np.einsum('tfi,tfi->tf', a, np.cross(b, c)).sum(1) / 6.0
    return dict(closed=closed, finite=bool(np.isfinite(v).all()), vol_min=float(vol.min()), vol_max=float(vol.max()),
                vol_rel_range=float((vol.max() - vol.min()) / abs(vol.mean())), outward=bool((vol > 0).all()))

# Pairs and regions come from Codex Lead's candidate registry (codex/muscle-06-ql-candidates, blob 515b8c47, #8151553061).
import json, os
LEAD_REGISTRY = os.path.join(os.path.dirname(__file__), 'group1_candidates_lead.json')
NAMES_FILE_SHA = '01164078cc0134b900336dde6b02e32421f18eb6c5e803bef24ca482474de374'    # slots.json file (Lead/Anatomy)
NAMES_JOINED_SHA = '3a68d71fa4f5e08a1e3e3879de7ee1413955a368499a1c662ad1d71941958c75'  # sha256_names() of the same order (Nord #8151827076)

def load_lead(path=LEAD_REGISTRY):
    with open(path, encoding='utf-8') as fh: d = json.load(fh)
    assert d['slot_names_sha256'] == NAMES_FILE_SHA and d['attachment'] == 'not_confirmed'
    return d

def ql_bands(d, side):
    """[(name, bone_a, region_a, bone_b, region_b)] for one side, names like 'iliolumbar_L3'."""
    out = []
    for p in d['QL']['pairs']:
        if p['side'] != side: continue
        (ba, ra), (bb, rb) = p['from'], p['to']
        lvl = next((b for b in (ba, bb) if b in ('L1', 'L2', 'L3', 'L4', 'L5')), None)
        out.append((p['kind'] + (f'_{lvl}' if lvl else ''), ba, ra, bb, rb))
    return out

def patch_key(bone, region, side):
    """TP regions are per side on a shared vertebra slot: key (bone, region, side); paired bones: (bone, region)."""
    return (bone, region, side) if bone in ('L1', 'L2', 'L3', 'L4', 'L5') else (bone, region)

def band_ends(name, ba, ra, bb, rb, side, patches):
    """ONE choice of both ends per band, shared by mesh building and measuring (Lead #8166908240): a per-band
    sub-patch (bone, region[, side], band_name) is preferred over the shared region key, for each end separately.
    Returns (key_a, key_b, source) with source in {'shared', 'subpatch', 'mixed'} or None if an end is missing."""
    ka, kb = patch_key(ba, ra, side), patch_key(bb, rb, side)
    sa, sb = (*ka, name) in patches, (*kb, name) in patches
    ka = (*ka, name) if sa else ka; kb = (*kb, name) if sb else kb
    if ka not in patches or kb not in patches: return None
    return ka, kb, ('subpatch' if sa and sb else 'mixed' if (sa or sb) else 'shared')

def build_ql(binding, patches, side, registry=None, **kw):
    """patches[key] -> (K,3) local polyline in the bone frame, key from patch_key() or a per-band sub-patch.
    Returns (bands, missing, invalid). Ends are chosen by band_ends(), the same as in span_profile()."""
    d = registry or load_lead()
    bands, missing, invalid = {}, [], {}
    for name, ba, ra, bb, rb in ql_bands(d, side):
        e = band_ends(name, ba, ra, bb, rb, side, patches)
        if e is None: missing.append(name); continue
        ka, kb, _ = e
        pa, pb = np.asarray(patches[ka], float), np.asarray(patches[kb], float)
        if pa.ndim != 2 or pb.ndim != 2 or pa.shape[1:] != (3,) or pb.shape[1:] != (3,) or len(pa) < 2 or len(pb) < 2:
            invalid[name] = f'malformed end polyline {pa.shape} / {pb.shape}'; continue
        if len(pa) != len(pb): invalid[name] = f'point count mismatch {len(pa)} vs {len(pb)} (use match_k)'; continue
        if not (np.all(np.isfinite(pa)) and np.all(np.isfinite(pb))): invalid[name] = 'non-finite end point'; continue
        try: bands[name] = band_mesh(binding, ba, pa, bb, pb, **kw)
        except BandInvalid as ex: invalid[name] = str(ex)
    return bands, missing, invalid

def mesh_quality(bands, frames, min_area_m2=1e-10):
    """Per band: min triangle area and self-intersections at the given frames; pairwise band intersections."""
    rep = {}
    for n, (v, f) in bands.items():
        rep[n] = dict(min_area=float(min(GC.tri_areas(v[t], f).min() for t in frames)),
                      self_hits=int(sum(GC.self_intersections(v[t], f) for t in frames)))
        rep[n]['area_ok'] = rep[n]['min_area'] > min_area_m2
    names = sorted(bands); pairs = {}
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            h = sum(GC.mutual_intersections(bands[a][0][t], bands[a][1], bands[b][0][t], bands[b][1]) for t in frames)
            if h: pairs[f'{a}|{b}'] = int(h)
    return rep, pairs

def span_profile(binding, patches, side, frames, registry=None, only=None):
    """Deformation between bony ends: distance between mid-points of the SAME ends that build_ql uses (band_ends),
    per frame relative to frame 0, and max/min - 1 over all frames. Geometric descriptor only, not a muscle length.
    only: optional set of band names to measure (e.g. the bands build_ql actually built). Returns
    dict(measured={name: ...}, missing=[...], skipped=[...]); 'missing' = an end absent, 'skipped' = not in `only`."""
    d = registry or load_lead(); out = dict(measured={}, missing=[], skipped=[])
    for name, ba, ra, bb, rb in ql_bands(d, side):
        if only is not None and name not in only: out['skipped'].append(name); continue
        e = band_ends(name, ba, ra, bb, rb, side, patches)
        if e is None: out['missing'].append(name); continue
        ka, kb, src = e
        pa = binding.position(ba, np.asarray(patches[ka]).mean(0)); pb = binding.position(bb, np.asarray(patches[kb]).mean(0))
        L = np.linalg.norm(pb - pa, axis=1)
        out['measured'][name] = dict(rel={int(f): float(L[f] / L[0] - 1) for f in frames}, rel_range_all=float(L.max() / L.min() - 1), ends=src)
    return out

def effective_tp_keys(patches, side, registry=None, built=None):
    """For each TP level, the patch keys of the band ENDS, per region: 'upper' from lumbocostal_<L> (origin), 'lower'
    from iliolumbar_<L> (insertion). built=None: every band whose both ends are present (declared/candidate view);
    built=set of band names: only those bands (e.g. what build_ql actually built). A region with no qualifying end
    gets an empty set. Lead #8176720244 / #8177435834."""
    d = registry or load_lead(); eff = {}
    for name, ba, ra, bb, rb in ql_bands(d, side):
        e = band_ends(name, ba, ra, bb, rb, side, patches)
        use = e is not None and (built is None or name in built)
        for bone, reg, k in ((ba, ra, e[0] if e else None), (bb, rb, e[1] if e else None)):
            if bone in ('L1', 'L2', 'L3', 'L4', 'L5') and reg in ('upper', 'lower'):
                eff.setdefault((bone, reg), set())
                if use: eff[(bone, reg)].add(k)
    return eff

def neighbor_check(patches, side, registry=None, faces=None, tol_m=1e-9, effective=True, built=None):
    """On each TP level the four regions (upper, lower, MLF, psoas) must be separate.
    Modes:
      effective=False: shared region keys only (legacy, 'declared regions').
      effective=True, built=None ('candidate'): upper/lower on the ends of every band whose both ends exist; if a
        region has no such end, its shared key is used and the result says so in notes.
      effective=True, built=set(...) ('built object'): upper/lower ONLY on ends of the given built bands; a region
        without a built end is UNKNOWN (no fallback to shared zones), so complete=False. Use the bands from build_ql.
    MLF/psoas are not band ends and stay on their shared keys. Point mode uses segment-segment distance with tol_m
    (default 1e-9 only detects exact contact; set it to the mask resolution / registration uncertainty), face mode
    uses shared face ids; a missing or empty face set is UNKNOWN. Missing regions go to 'missing' (not 'problems').
    Returns dict(mode, problems, notes, unknown, missing, complete); complete=False whenever anything is UNKNOWN or
    missing: the problem list is then a lower bound (confirmed conflicts are kept), never a total."""
    d = registry or load_lead()
    mode = 'declared' if not effective else ('built' if built is not None else 'candidate')
    out = dict(mode=mode, problems=[], notes=[], unknown=[], missing=[], complete=True)
    eff = effective_tp_keys(patches, side, d, built) if effective else {}
    for nb in d['QL']['neighbors']:
        if nb['side'] != side: continue
        lvl, regs = nb['level'], nb['separate']
        keys = {}
        for r in regs:
            if effective and r in ('upper', 'lower'):
                ks = sorted(eff.get((lvl, r), set()), key=str)
                if not ks:
                    if mode == 'built':
                        out['unknown'].append(f'{side} {lvl}: {r} has no built band end'); out['complete'] = False; keys[r] = []; continue
                    ks = [patch_key(lvl, r, side)]; out['notes'].append(f'{side} {lvl}: {r} checked on its shared region (no band end)')
            else:
                ks = [patch_key(lvl, r, side)]
            keys[r] = [k for k in ks if k in patches]
            if not keys[r]: out['missing'].append(f'{side} {lvl}: {r}'); out['complete'] = False
        for i, a in enumerate(regs):
            for b in regs[i + 1:]:
                for ka in keys[a]:
                    for kb in keys[b]:
                        sub = lambda k: k[-1] if len(k) == 4 else 'shared'
                        tag = f'{side} {lvl}: {a}/{b}' + ('' if len(ka) < 4 and len(kb) < 4 else f' [{sub(ka)}|{sub(kb)}]')
                        if faces is not None:
                            fa, fb = faces.get(ka), faces.get(kb)
                            if not fa or not fb: out['unknown'].append(tag + ' face set missing/empty'); out['complete'] = False; continue
                            if fa & fb: out['problems'].append(f'{tag} share {len(fa & fb)} faces')
                            continue
                        dist, kind = GC.polyline_separation(np.asarray(patches[ka], float), np.asarray(patches[kb], float), tol_m)
                        if kind == 'interior_cross': out['problems'].append(f'{tag} cross')
                        elif kind == 'boundary_touch': out['notes'].append(f'{tag} touch at boundary')
    return out
