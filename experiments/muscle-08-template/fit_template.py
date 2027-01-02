"""Fit BodyParts3D template muscles to the donor CT skeleton (PRIVATE output: donor-derived).
A  global similarity from paired bone centroids (Umeyama);
B  per-bone similarity ICP: donor points -> nearest transformed template points (donor may be partial), trimmed 90 %;
C  muscle vertices: blend of per-bone similarities, weights exp(-(d_b/sigma)^2), d_b = distance to template bone b;
D  residual: template bone surface -> donor surface offsets (only where donor within 8 mm), Gaussian-interpolated."""
import os, sys, json, time, pickle, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import bp3d_io as IO
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'muscle-06')); import real_bones as RB
from scipy.spatial import cKDTree
t0 = time.time(); N = IO.names()
ORD = ['first', 'second', 'third', 'fourth', 'fifth', 'sixth', 'seventh', 'eighth', 'ninth', 'tenth', 'eleventh', 'twelfth']
PAIRS = {}
for s, S in (('L', 'left'), ('R', 'right')):
    for b in ('scapula', 'clavicle', 'humerus'): PAIRS[f'{b}_{s}'] = [f'{S} {b}']
    for i, o in enumerate(ORD): PAIRS[f'rib{i + 1}_{s}'] = [f'{S} {o} rib']
for i, o in enumerate(ORD): PAIRS[f'T{i + 1}'] = [f'{o} thoracic vertebra']
for i, o in enumerate(ORD[:7]): PAIRS[f'C{i + 1}'] = [f'{o} cervical vertebra']
PAIRS['sternum'] = ['manubrium', 'body of sternum', 'xiphoid process']
MUSCLES = {}; ATT = {}; FJ = {}
C_ = [f'C{i}' for i in range(3, 8)]; T_ = [f'T{i}' for i in range(1, 13)]; L_ = [f'L{i}' for i in range(1, 6)]
for s, S in (('L', 'left'), ('R', 'right')):
    rib = lambda a, b: [f'rib{i}_{s}' for i in range(a, b + 1)]; sc, cl, hu = f'scapula_{s}', f'clavicle_{s}', f'humerus_{s}'
    spec = {
      'pectoralis_major.clavicular': (['clavicular part of {S} pectoralis major'], ['sternum', cl, hu]),
      'pectoralis_major.sternocostal': (['sternocostal part of {S} pectoralis major'], ['sternum', cl, hu] + rib(1, 7)),
      'pectoralis_major.abdominal': (['abdominal part of {S} pectoralis major'], ['sternum', hu] + rib(5, 8)),
      'pectoralis_minor': (['{S} pectoralis minor'], [sc] + rib(2, 6)), 'subclavius': (['{S} subclavius'], [cl, f'rib1_{s}']),
      'deltoid.clavicular': (['clavicular part of {S} deltoid'], [cl, sc, hu]), 'deltoid.acromial': (['acromial part of {S} deltoid'], [cl, sc, hu]),
      'deltoid.spinal': (['spinal part of {S} deltoid'], [cl, sc, hu]),
      'trapezius.descending': (['descending part of {S} trapezius'], [cl, sc] + C_ + T_[:2]), 'trapezius.transverse': (['transverse part of {S} trapezius'], [cl, sc] + C_[-1:] + T_[:6]),
      'trapezius.ascending': (['ascending part of {S} trapezius'], [sc] + T_),
      'serratus_anterior': (['{S} serratus anterior'], [sc] + rib(1, 10)),
      'supraspinatus': (['{S} supraspinatus'], [sc, hu]), 'infraspinatus': (['{S} infraspinatus muscle'], [sc, hu]), 'subscapularis': (['{S} subscapularis'], [sc, hu]),
      'teres_major': (['{S} teres major'], [sc, hu]), 'teres_minor': (['{S} teres minor'], [sc, hu]),
      'rhomboid_major': (['{S} rhomboid major'], [sc] + T_[:6]), 'rhomboid_minor': (['{S} rhomboid minor'], [sc] + C_[-1:] + T_[:2]),
      'levator_scapulae': (['{S} levator scapulae'], [sc] + C_), 'sternocleidomastoid': (['{S} sternocleidomastoid'], ['sternum', cl] + C_),
      'scalenus_anterior': (['{S} scalenus anterior'], C_ + rib(1, 1)), 'scalenus_medius': (['{S} scalenus medius'], C_ + rib(1, 1)), 'scalenus_posterior': (['{S} scalenus posterior'], C_ + rib(1, 2)),
      'splenius_capitis': (['{S} splenius capitis'], C_ + T_[:4]), 'splenius_cervicis': (['{S} splenius cervicis'], C_ + T_[:6]),
      'serratus_posterior_superior': (['{S} serratus posterior superior'], C_[-1:] + T_[:3] + rib(2, 5)), 'serratus_posterior_inferior': (['{S} serratus posterior inferior'], T_[-3:] + L_[:3] + rib(9, 12)),
      'semispinalis_capitis': (['{S} semispinalis capitis'], C_ + T_[:6]), 'semispinalis_cervicis': (['{S} semispinalis cervicis'], C_ + T_[:6]), 'semispinalis_thoracis': (['{S} semispinalis thoracis'], C_[-2:] + T_),
      'iliocostalis_cervicis': (['{S} iliocostalis cervicis'], C_ + rib(1, 6)), 'iliocostalis_thoracis': (['{S} iliocostalis thoracis'], rib(1, 12)),
      'iliocostalis_lumborum': (['{S} iliocostalis lumborum'], rib(5, 12) + L_ + ['sacrum', f'hip_{s}']),
      'longissimus_capitis': (['{S} longissimus capitis'], C_ + T_[:5]), 'longissimus_cervicis': (['{S} longissimus cervicis'], C_ + T_[:6]),
      'longissimus_thoracis': (['{S} longissimus thoracis'], T_ + L_ + rib(2, 12) + ['sacrum', f'hip_{s}']), 'spinalis_thoracis': (['{S} spinalis thoracis'], T_ + L_[:2]),
      'biceps_brachii.long': (['long head of {S} biceps brachii'], [sc, hu]), 'biceps_brachii.short': (['short head of {S} biceps brachii'], [sc, hu]),
      'coracobrachialis': (['{S} coracobrachialis'], [sc, hu]), 'brachialis': (['{S} brachialis'], [hu]),
      'triceps_brachii.long': (['long head of {S} triceps brachii'], [sc, hu]), 'triceps_brachii.lateral': (['lateral head of {S} triceps brachii'], [hu]),
      'triceps_brachii.medial': (['medial head of {S} triceps brachii'], [hu]),
    }
    for nm, (parts, att) in spec.items(): MUSCLES[f'{s}:{nm}'] = [p.format(S=S) for p in parts]; ATT[f'{s}:{nm}'] = att
    for nm, fj in (('intercostales_externi', 'FJ1451'), ('intercostales_interni', 'FJ1455')):
        k = f'{s}:{nm}'; FJ[k] = fj + ('M' if s == 'L' else ''); MUSCLES[k] = []; ATT[k] = rib(1, 12) + ['sternum'] + T_
PAIRS['sacrum'] = ['sacrum']; PAIRS['hip_L'] = ['left hip bone']; PAIRS['hip_R'] = ['right hip bone']
for i, o in enumerate(['first', 'second', 'third', 'fourth', 'fifth']): PAIRS[f'L{i + 1}'] = [f'{o} lumbar vertebra']

def tpl(names_, fjs=None):
    V = []; F = []; n = 0
    for fj in (fjs or [fj for nm in names_ for fj in N.get(nm, [])]):
        if True:
            v, f = IO.load_obj(fj); V.append(v); F.append(f + n); n += len(v)
    return (np.concatenate(V), np.concatenate(F)) if V else (None, None)

def umeyama(P, Q, w=None):
    w = np.ones(len(P)) if w is None else w; w = w / w.sum(); mp = w @ P; mq = w @ Q; Pc = P - mp; Qc = Q - mq
    C = (Qc * w[:, None]).T @ Pc; U, S, Vt = np.linalg.svd(C); D = np.eye(3); D[2, 2] = np.sign(np.linalg.det(U @ Vt))
    R = U @ D @ Vt; s = (S * np.diag(D)).sum() / (w @ (Pc ** 2).sum(1)); return s, R, mq - s * R @ mp

B = RB.Bones2(os.environ['BONEHUB_DIR'], os.environ['VHM_MANIFEST'])
TB = {}; DB = {}
for b, nms in PAIRS.items():
    v, f = tpl(nms)
    if v is None: print('missing template', b, nms); continue
    try:
        Dp = B.get(b)[0]; rs = np.random.default_rng(0); DB[b] = Dp[rs.choice(len(Dp), min(len(Dp), 30000), replace=False)]   # memory: <=30k points per bone
    except Exception as e: print('missing donor', b, e); continue
    if len(v) > 30000: v = v[np.random.default_rng(1).choice(len(v), 30000, replace=False)]
    TB[b] = (v, f)
keys = sorted(TB); P = np.array([TB[b][0].mean(0) for b in keys]); Q = np.array([DB[b].mean(0) for b in keys])
s0, R0, t0g = umeyama(P, Q); G = lambda X: s0 * X @ R0.T + t0g
print('global scale %.3f' % s0, 'centroid rms mm %.1f' % (1e3 * np.sqrt(((G(P) - Q) ** 2).sum(1).mean())), flush=True)
TR = {}; REP = {}
for b in keys:
    X = G(TB[b][0]); D = DB[b]; s, R, t = 1.0, np.eye(3), np.zeros(3)
    for it in range(40):
        Y = s * X @ R.T + t; kd = cKDTree(Y); dd, ii = kd.query(D); keep = dd <= np.quantile(dd, 0.9)
        ds, dR, dt = umeyama(Y[ii[keep]], D[keep]); s, R, t = ds * s, dR @ R, ds * dR @ t + dt
    Y = s * X @ R.T + t; dd, _ = cKDTree(Y).query(D); d2, _ = cKDTree(D).query(Y)
    TR[b] = (s, R, t); REP[b] = dict(scale=round(s, 3), donor_to_tpl_mm_median=round(1e3 * np.median(dd), 2), donor_to_tpl_mm_p95=round(1e3 * np.quantile(dd, 0.95), 2), tpl_to_donor_mm_median=round(1e3 * np.median(d2), 2))
print(json.dumps(REP)[:1500], flush=True)
# bone surface samples (template, globally aligned) and per-bone mapped positions + residual to donor
SMP = {}; allP = []; allR = []
for b in keys:
    X = G(TB[b][0]); s, R, t = TR[b]; Y = s * X @ R.T + t; dd, ii = cKDTree(DB[b]).query(Y); ok = dd < 0.008
    r = np.where(ok[:, None], DB[b][ii] - Y, 0.0); SMP[b] = (cKDTree(X), X)
    if b.startswith('scapula') and os.environ.get('SCAP_NONRIGID', '1') == '1': continue   # handled by the non-rigid scapula field
    allP.append(Y[ok]); allR.append(r[ok])
allP = np.concatenate(allP); allR = np.concatenate(allR); kdr = cKDTree(allP)

# --- scapular blade pilot (Nord #8304753418): NON-RIGID refinement of the template scapula with side-consistent
# correspondences (template normal . donor normal > 0.3), so the anterior (costal) and posterior faces of the thin
# blade never cross-match; displacement smoothed over the template surface (Gaussian, kNN); per-side residuals.
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'muscle-07')); import vol_muscles as VM
SCAP = {}; SCAP_REP = {}
for side, S in (('L', 'left'), ('R', 'right')):
    b = f'scapula_{side}'
    if b not in TR: continue
    v, f = tpl([f'{S} scapula']); s_, R_, t_ = TR[b]; Y0 = s_ * G(v) @ R_.T + t_; Y = Y0.copy()
    Tq = Y0[f]; vol = np.einsum('ij,ij->i', Tq[:, 0], np.cross(Tq[:, 1], Tq[:, 2])).sum() / 6
    if vol < 0: f = f[:, ::-1]   # outward winding so template normals are comparable with the donor STL facet normals
    Dc, Dn = B.get(b)[0], B.get(b)[1]; kd = cKDTree(Dc)
    for it in range(20):
        Nn = VM.vertex_normals(Y, f); dd, ii = kd.query(Y, k=12); ok = (np.einsum('nk,nkd->nk', np.ones_like(dd), Dn[ii] * Nn[:, None, :]) > 0.3) & (dd < 0.015)
        j = np.argmax(ok, 1); has = ok[np.arange(len(Y)), j]; tgt = Dc[ii[np.arange(len(Y)), j]]
        disp = np.where(has[:, None], tgt - Y, 0.0); kt = cKDTree(Y); d2, i2 = kt.query(Y, k=48); w = np.exp(-(d2 / 0.006) ** 2) * has[i2]
        ds = np.einsum('nk,nkd->nd', w, disp[i2]) / np.maximum(w.sum(1), 1e-12)[:, None]; Y = Y + 0.5 * ds
    # per-side report: scapular plane normal by PCA of donor blade; side by sign of template normal along it
    c0 = Dc.mean(0); _, _, Vt = np.linalg.svd(Dc - c0, full_matrices=False); pn = Vt[2]; Nn = VM.vertex_normals(Y, f); sgn = Nn @ pn
    dfin, _ = kd.query(Y); d0, _ = kd.query(Y0); dd2, _ = cKDTree(Y).query(Dc)
    SCAP_REP[b] = dict(tpl_to_donor_mm_median_before=round(1e3 * np.median(d0), 2), tpl_to_donor_mm_median_after=round(1e3 * np.median(dfin), 2),
                       sideA_mm_median=round(1e3 * np.median(dfin[sgn > 0.3]), 2), sideB_mm_median=round(1e3 * np.median(dfin[sgn < -0.3]), 2),
                       donor_to_tpl_mm_p95_after=round(1e3 * np.quantile(dd2, 0.95), 2), max_shift_mm=round(1e3 * np.linalg.norm(Y - Y0, axis=1).max(), 1))
    SCAP[b] = (cKDTree(Y0), Y - Y0)
print('scapula nonrigid', SCAP_REP, flush=True)
# residual term must not double-count the scapulae
def _scap_field(b, Ysim, sig=0.008):
    kt, dl = SCAP[b]; d, i = kt.query(Ysim, k=32); w = np.exp(-(d / sig) ** 2); ws = w.sum(1)
    return np.einsum('nk,nkd->nd', w, dl[i]) / np.maximum(ws, 1e-12)[:, None] * np.minimum(1.0, ws)[:, None]

RIBS = lambda s, a, b: [f'rib{i}_{s}' for i in range(a, b + 1)]
def attach(k):
    s = k[0]; n = k.split(':')[1]; C = [f'C{i}' for i in range(3, 8)]; Tv = [f'T{i}' for i in range(1, 13)]
    if n.startswith('pectoralis_major'): return ['sternum', f'clavicle_{s}', f'humerus_{s}'] + RIBS(s, 1, 7)
    if n.startswith('pectoralis_minor'): return [f'scapula_{s}'] + RIBS(s, 2, 6)
    if n.startswith('deltoid'): return [f'clavicle_{s}', f'scapula_{s}', f'humerus_{s}']
    if n.startswith('trapezius'): return [f'clavicle_{s}', f'scapula_{s}'] + C + Tv
    if n.startswith('serratus'): return [f'scapula_{s}'] + RIBS(s, 1, 10)
    return keys

def warp(V, sigma=0.015, sig_r=0.012, bones=None, p=3.0):
    """Inverse-distance (power p) blend of the per-bone similarities of the muscle's OWN attachment bones: a belly
    vertex between origin and insertion interpolates smoothly between their transforms (handles arm-pose difference)."""
    X = G(V); W = []; M = []; bones = [b for b in (bones or keys) if b in TR]
    for b in bones:
        d, _ = SMP[b][0].query(X); W.append(1.0 / np.maximum(d, 1e-4) ** p); s, R, t = TR[b]; Ms = s * X @ R.T + t
        if b in SCAP and os.environ.get('SCAP_NONRIGID', '1') == '1': Ms = Ms + _scap_field(b, Ms)
        M.append(Ms)
    W = np.array(W); W = W / W.sum(0); Y = np.einsum('bn,bnk->nk', W, np.array(M))
    dd, js = kdr.query(Y, k=48)   # memory-bounded: 48 nearest residual samples (Gaussian weights; far samples ~0)
    w = np.exp(-(dd / sig_r) ** 2); ws = w.sum(1); res = np.einsum('nk,nkd->nd', w, allR[js]) / np.maximum(ws, 1e-12)[:, None] * np.minimum(1.0, ws)[:, None]
    return Y + res

def warp_old(V, sigma=0.015, sig_r=0.012):
    X = G(V); W = []; M = []
    for b in keys:
        d, _ = SMP[b][0].query(X); W.append(d); s, R, t = TR[b]; M.append(s * X @ R.T + t)
    Dm = np.array(W); W = np.exp(-(Dm ** 2 - Dm.min(0) ** 2) / sigma ** 2)   # soft-min: far vertices follow their NEAREST bones (no underflow to 0)
    W = np.array(W); W = W / np.maximum(W.sum(0), 1e-300); Y = np.einsum('bn,bnk->nk', W, np.array(M))
    dd, js = kdr.query(Y, k=48)   # memory-bounded: 48 nearest residual samples (Gaussian weights; far samples ~0)
    w = np.exp(-(dd / sig_r) ** 2); ws = w.sum(1); res = np.einsum('nk,nkd->nd', w, allR[js]) / np.maximum(ws, 1e-12)[:, None] * np.minimum(1.0, ws)[:, None]
    return Y + res

from scipy import ndimage as ndi
from scipy.interpolate import RegularGridInterpolator
JAC = {}
def warp_field(V, bones, h=0.005, sig=1.2):
    """The per-vertex blend can fold thin sheets (the two faces of an intercostal or of a tendon plate get different
    bone weights; raw template 151 -> 9180 self-crossings). Evaluate the same deformation on a 5 mm grid, smooth the
    displacement (Gaussian sigma = sig cells), check det(I + grad D) > 0 on the grid, interpolate trilinearly."""
    X = G(V); lo = X.min(0) - 6 * h; hi = X.max(0) + 6 * h; axes = [np.arange(a, b + h, h) for a, b in zip(lo, hi)]
    P = np.stack(np.meshgrid(*axes, indexing='ij'), -1).reshape(-1, 3); shp = tuple(len(a) for a in axes)
    Gi = lambda Y: (Y - t0g) @ R0 / s0   # inverse of the global similarity (warp() applies G itself)
    D = (warp(Gi(P), bones=bones) - P).reshape(shp + (3,))
    for c in range(3): D[..., c] = ndi.gaussian_filter(D[..., c], sig)
    J = np.stack([np.stack(np.gradient(D[..., c], h), -1) for c in range(3)], -2) + np.eye(3); det = np.linalg.det(J)
    jmin = float(det.min()); itp = [RegularGridInterpolator(axes, D[..., c]) for c in range(3)]
    return X + np.stack([f(X) for f in itp], 1), jmin

OUT = {}
for k, nms in MUSCLES.items():
    v, f = tpl(nms, [FJ[k]] if k in FJ else None)
    if v is None: print('missing muscle', k, nms); continue
    for sg in (1.2, 2.0, 3.0, 4.5):   # smooth more until the field is orientation preserving (det J > 0.05 on the grid)
        vw, jmin = warp_field(v, ATT[k], sig=sg)
        if jmin > 0.05: break
    JAC[k] = (round(jmin, 3), sg)
    OUT[k] = dict(v=vw.astype(np.float32), jac_min=jmin, f=f.astype(np.int32), src='BodyParts3D 4.0 (CC BY 4.0) template, fitted to donor skeleton', parts=nms)
    print(k, len(v), len(f), 'detJ_min %.3f' % jmin, '%.0fs' % (time.time() - t0), flush=True)
pickle.dump(dict(res=OUT, report=REP, global_scale=s0, jac_min=JAC, scap=SCAP_REP), open(sys.argv[1], 'wb')); print('done %.0fs' % (time.time() - t0))
