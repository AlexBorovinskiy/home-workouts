import os
import sys, os, json, time, pickle, numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', 'muscle-06')); sys.path.insert(0, HERE)
import real_bones as RB, spine_param as S, fan_param as F, wrap_param as W, vol_muscles as VM
t0 = time.time(); H = float(os.environ.get('VOX', '0.002'))
B = RB.Bones2(os.environ['BONEHUB_DIR'], os.environ['VHM_MANIFEST'])
BONES = [f'C{i}' for i in range(1, 8)] + [f'T{i}' for i in range(1, 13)] + [f'L{i}' for i in range(1, 6)] + ['sacrum', 'skull', 'sternum'] + \
        [f'{b}_{s}' for s in 'LR' for b in [f'rib{i}' for i in range(1, 13)] + ['clavicle', 'scapula', 'humerus', 'hip']]
tris = lambda B_, b: RB._bone_tris(B_, b)[0]
allv = np.concatenate([tris(B, b).reshape(-1, 3) for b in BONES]); lo = allv.min(0) - 0.05; hi = allv.max(0) + 0.05
G = VM.Grid(lo, hi, H); print('grid', G.shape, 'voxels %.1fM' % (np.prod(G.shape) / 1e6), '%.0fs' % (time.time() - t0), flush=True)
occ, lab = VM.bone_occupancy(B, BONES, G, tris); bone_occ = occ.copy(); print('bones voxelised %.0fs' % (time.time() - t0), flush=True)
# intercostal layer: close the gaps between consecutive ribs (ball radius R_IC), never the thoracic cavity; real muscles
# (external/internal intercostals) and the smooth wall the superficial muscles lie on
R_IC = float(os.environ.get('R_IC', '0.011'))
cage_ids = [BONES.index(b) + 1 for b in BONES if b.startswith('rib') or b == 'sternum' or (b[0] == 'T' and b[1:].isdigit())]
cage = np.isin(lab, cage_ids); I = np.argwhere(cage); clo = np.maximum(I.min(0) - 8, 0); chi = np.minimum(I.max(0) + 9, G.shape)
csl = tuple(slice(a, b) for a, b in zip(clo, chi)); rr = int(round(R_IC / G.h)); zz, yy, xx = np.mgrid[-rr:rr + 1, -rr:rr + 1, -rr:rr + 1]
ball = (zz ** 2 + yy ** 2 + xx ** 2) <= rr ** 2
from scipy import ndimage as ndi
closed = ndi.binary_closing(cage[csl], structure=ball)
ic = np.zeros(G.shape, bool); ic[csl] = closed & ~occ[csl]; occ |= ic
print('intercostal vox', int(ic.sum()), '%.0fs' % (time.time() - t0), flush=True)

def fan_rows(side):
    P, _ = RB.make_patches_any(B, F.required_keys(side)); P = RB.orient_insertions(P, F.fan_specs(), side); out = {}
    lat_hull = RB.RIBCAGE + [f'T{i}' for i in range(1, 13)] + [f'L{i}' for i in range(1, 6)]
    for sp in F.fan_specs():
        S0 = RB.straight_rows(P, sp, side, 61); hb = lat_hull if sp['name'] == 'latissimus_dorsi' else RB.FAN_WRAP.get(sp['name'])
        out[sp['name']] = S0 if hb is None else RB.hull_rows(S0, *RB.thorax_hull(B, bones_=hb))
    return out
def cuff_rows(side):
    fr = RB.long_frame(B, f'humerus_{side}', side); axes = dict(superior_axis=-fr['ax'], posterior_axis=-fr['ant'], anterior_axis=fr['ant'], lateral_axis=fr['lat']); out = {}
    for sp in [W.DELTOID] + W.ROTATOR_CUFF:
        P = {S.key(b, r, side): RB.make_patch_any(B, S.key(b, r, side)) for b, r in sp['origins'] + [sp['insertion']]}
        P = RB.orient_insertions(P, [sp], side); P = RB.orient_fan_ends(B, P, sp, side)
        wk = sp.get('wrap_dir_key'); wd = None if wk is None else axes[wk[1]]
        out[sp['name']] = RB.cuff_rows(B, P, sp, side, RB.cuff_sphere(B, P, sp, side), wd)
    return out
import neck_param as N
from fan_param import _interp_polyline
def neck_rows(side):
    out = {}
    for sp in N.FANS:
        P = {S.key(b, r, side): RB.make_patch_any(B, S.key(b, r, side)) for b, r in sp['origins'] + [sp['insertion']]}
        P = RB.orient_insertions(P, [sp], side); P = RB.orient_fan_ends(B, P, sp, side)
        if sp.get('per_point'):
            O = P[S.key(*sp['origins'][0], side)]; I = P[S.key(*sp['insertion'], side)]; K = len(O); u = np.linspace(0, 1, 61)[:, None]
            out[sp['name']] = np.array([(1 - u) * O[kk] + u * _interp_polyline(I[None], kk / (K - 1))[0] for kk in range(K)])
        else: out[sp['name']] = RB.straight_rows(P, sp, side, 61)
    return out
def spine_rows(side):
    SPB = [f'T{i}' for i in range(1, 13)] + [f'L{i}' for i in range(1, 6)] + ['sacrum', f'hip_{side}'] + [f'rib{i}_{side}' for i in range(6, 13)]
    keys = list(S.required_keys(side)) + [S.key(f'rib{r}', 'angle', side) for r in range(1, 13)] + [S.key(t, 'tp', side) for t in ('T2', 'T4', 'T6', 'T8')]
    P, _ = RB.make_patches_any(B, sorted(set(keys))); out = {}
    specs = S.multifidus_deep_laminar() + [x for x in S.multifidus_specs() if x['layer'] == 'superficial'] + S.erector_specs()
    # PROPOSED upper thoracic erector (not in MUSCLE-06 specs; for Anatomy review): longissimus thoracis from TP T2/T4 down
    # the column, iliocostalis thoracis from the angles of ribs 1-6 to the angles of ribs 7-12
    for t in ('T2', 'T4'):
        cau = [v for v in S.COLUMN[S.COLUMN.index(t) + 1:] if v in ('T6', 'T8', 'T10', 'T12', 'L2', 'L4')]
        specs.append(dict(name=f'longissimus.thoracic.{t}', path=[(t, 'tp')] + [(v, 'tp') for v in cau] + [('sacrum', 'dorsal')]))
    for r in (1, 2, 3, 4, 5, 6):
        specs.append(dict(name=f'iliocostalis.thoracic.rib{r}', path=[(f'rib{r}', 'angle'), (f'rib{r + 6}', 'angle')]))
    for sp in specs:
        out[sp['name']] = np.transpose(RB.band_midsurface_adaptive(B, P, sp['path'], side, SPB), (1, 0, 2))   # (across, along, 3)
    return out
SPINE_T = {'multifidus.deep': 10.0, 'multifidus.sup': 15.0, 'spinalis': 8.0, 'longissimus.lumborum': 18.0, 'longissimus.thoracic': 10.0,
           'iliocostalis.lumborum': 15.0, 'iliocostalis.thoracic': 8.0}          # provisional (MUSCLE-07 spine), see module notes
def spine_T(name): return next(v for k, v in SPINE_T.items() if name.startswith(k))
SPINE_ORDER = ['multifidus.deep', 'multifidus.sup', 'spinalis', 'longissimus', 'iliocostalis']
LAYERS = [['subscapularis', 'supraspinatus', 'infraspinatus', 'teres_minor', 'teres_major', 'scalenus_anterior', 'scalenus_medius', 'scalenus_posterior'],
          ['serratus_anterior', 'pectoralis_minor', 'rhomboid_minor', 'rhomboid_major', 'levator_scapulae', 'splenius_cervicis', 'splenius_capitis'],
          ['latissimus_dorsi', 'deltoid', 'pectoralis_major.sternocostal', 'pectoralis_major.clavicular',
           'trapezius.descending', 'trapezius.transverse', 'trapezius.ascending', 'sternocleidomastoid.clavicular', 'sternocleidomastoid.sternal']]
SUPERFICIAL = ['latissimus_dorsi', 'trapezius', 'pectoralis_major', 'deltoid', 'serratus_anterior']   # outer sheets placed on a closed envelope
FLESHY = ['supraspinatus', 'infraspinatus', 'subscapularis', 'teres_minor', 'teres_major', 'deltoid', 'pectoralis_major.sternocostal',
          'pectoralis_major.clavicular', 'serratus_anterior', 'pectoralis_minor']        # fleshy origins (standard anatomy texts)
PROF = {'deltoid': dict(p_along=0.6, edge=0.5, tend_o=0.03, tend_i=0.2),
        'pectoralis_major.sternocostal': dict(p_along=0.4, edge=0.7, tend_o=0.0, tend_i=0.15), 'pectoralis_major.clavicular': dict(p_along=0.4, edge=0.7, tend_o=0.0, tend_i=0.15), 'supraspinatus': dict(p_along=0.7, edge=0.6, tend_i=0.2), 'infraspinatus': dict(p_along=0.7, edge=0.6, tend_i=0.2),
        'teres_minor': dict(p_along=0.8, edge=0.6, tend_i=0.2), 'subscapularis': dict(p_along=0.7, edge=0.6, tend_i=0.2), 'teres_major': dict(p_along=0.8, edge=0.6),
        'latissimus_dorsi': dict(p_along=0.5, edge=0.6, tend_o=0.15, tend_i=0.12, tendon=0.0022), 'trapezius.transverse': dict(p_along=0.5, edge=0.6, tend_o=0.12),
        'trapezius.ascending': dict(p_along=0.5, edge=0.6, tend_o=0.1), 'trapezius.descending': dict(p_along=0.6, edge=0.6)}
sides = sys.argv[1] if len(sys.argv) > 1 else 'L'
TOVR = json.load(open(os.environ['TOVR'])) if os.environ.get('TOVR') else {}
res = {}
SPMASK = {s_: np.zeros(G.shape, bool) for s_ in sides}; STATS = {}
SHEETS = {}
def build(side, name, rows_, T, src, prof):
    m, lo_, hi_, Sh, r = VM.build_muscle(rows_, T, occ, G, stats_nearest=True, occ_ends=bone_occ, **prof)
    S0_, _, _ = VM.densify(np.asarray(rows_, float), G.h * 1.5)
    endshift = float(max(np.linalg.norm(Sh[:, 0] - S0_[:, 0], axis=1).max(), np.linalg.norm(Sh[:, -1] - S0_[:, -1], axis=1).max()))
    STATS[f'{side}:{name}'] = dict(VM.build_muscle.last_stats, end_shift_max_mm=round(endshift * 1e3, 3), T_mm=T)
    if name == 'deltoid': SHEETS[f'{side}:{name}'] = dict(pre=S0_.astype(np.float32), post=Sh.astype(np.float32), r=r.astype(np.float32), lo=lo_, hi=hi_, mask=m)
    sl = tuple(slice(a, b) for a, b in zip(lo_, hi_)); occ[sl] |= m
    if any(name.startswith(g) for g in SPINE_ORDER): SPMASK[side][sl] |= m
    v, f, _ = VM.mesh_of(m, lo_, G, clear=bone_occ)
    res[f'{side}:{name}'] = dict(v=v.astype(np.float32), f=f.astype(np.int32), vox=int(m.sum()), T=T, src=src)
    STATS[f'{side}:{name}']['mesh_faces'] = int(len(f))
    return m
v_, f_, _ = VM.mesh_of(ic[csl], clo, G); res['intercostales'] = dict(v=v_.astype(np.float32), f=f_.astype(np.int32), vox=int(ic.sum()), T=None, src='morphological closing of the rib cage, R_IC')
ROWS = {side: {**fan_rows(side), **cuff_rows(side), **spine_rows(side), **neck_rows(side)} for side in sides}; print('rows ready %.0fs' % (time.time() - t0), flush=True)
for grp in SPINE_ORDER:                       # layer 0: paravertebral columns, both sides
    for side in sides:
        for name in [n for n in ROWS[side] if n.startswith(grp)]:
            build(side, name, ROWS[side][name], spine_T(name), 'provisional', dict(p_along=0.5, edge=1.0, tend_o=0.05, tend_i=0.05))
    print('spine', grp, '%.0fs' % (time.time() - t0), flush=True)
from scipy import ndimage as ndi
BONE_D1 = ndi.binary_dilation(bone_occ)   # 1-voxel (6-neighbour) dilation: display-mesh clearance around process tips
for side in sides:   # the bands sample one fascia-bound mass: close the gaps between them (ball R_SP) into a group fill
    keys = [k for k in res if k.startswith(side + ':') and any(k.split(':')[1].startswith(g) for g in SPINE_ORDER)]
    V_ = np.concatenate([res[k]['v'] for k in keys]); I = G.clip(G.idx(V_)); slo = np.maximum(I.min(0) - 6, 0); shi = np.minimum(I.max(0) + 7, G.shape)
    ssl = tuple(slice(a, b) for a, b in zip(slo, shi)); spm = SPMASK[side][ssl]; rr = int(round(0.024 / G.h)); zz, yy, xx = np.mgrid[-rr:rr + 1, -rr:rr + 1, -rr:rr + 1]
    fill = ndi.binary_closing(spm, structure=(zz ** 2 + yy ** 2 + xx ** 2) <= rr ** 2) & ~occ[ssl]; occ[ssl] |= fill
    v, f, _ = VM.mesh_of(fill, slo, G); res[f'{side}:paravertebral_group_fill'] = dict(v=v.astype(np.float32), f=f.astype(np.int32), vox=int(fill.sum()), T=None, src='closing of the paravertebral bands (same group)')
    # display: ONE smooth mesh of the whole paravertebral group (bands + fill); per-band meshes kept but flagged hidden
    grp = spm | fill; v, f, _ = VM.mesh_of(grp, slo, G, sigma=1.4, smooth=30, clear=BONE_D1)
    res[f'{side}:paravertebral_group_display'] = dict(v=v.astype(np.float32), f=f.astype(np.int32), vox=int(grp.sum()), T=None, src='display union of the paravertebral group')
    for k in keys: res[k]['hidden'] = True
    res[f'{side}:paravertebral_group_fill']['hidden'] = True
for layer in LAYERS:
    for side in sides:
        for name in layer:
            T, src = VM.THICKNESS[name]; T = TOVR.get(f'{side}:{name}', T)
            prof = dict(PROF.get(name, {})); prof.update(fleshy_o=True) if name in FLESHY else None
            prof.update(env_close=(0.03 if name == 'latissimus_dorsi' else 0.012), close_vox=3) if name.split('.')[0] in SUPERFICIAL else None
            m = build(side, name, ROWS[side][name], T, src, prof)
            print(side, name, 'vol %.0f cm3' % (m.sum() * G.h ** 3 * 1e6), '%.0fs' % (time.time() - t0), flush=True)
PUSHED = {}
for k_, m_ in res.items():   # vertices pulled into bone by mesh smoothing -> back out to 0.5 mm (voxel SDF)
    if len(m_['f']): v_, n_, fl_ = VM.push_out(m_['v'], bone_occ, G, f=m_['f']); m_['v'] = v_.astype(np.float32); PUSHED[k_] = (n_, fl_)
print('push_out vertices', sum(a for a, b in PUSHED.values()), 'flipped faces', sum(b for a, b in PUSHED.values()), flush=True)
CLEAN = {}
for k_, m_ in res.items():   # topology gate precondition: no degenerate faces / specks, every component outward
    if len(m_['f']): v_, f_, rp_ = VM.clean_mesh(m_['v'], m_['f']); m_['v'] = v_.astype(np.float32); m_['f'] = f_; CLEAN[k_] = rp_
print('clean', {a: sum(r[a] for r in CLEAN.values()) for a in ('degenerate', 'components_dropped', 'faces_dropped', 'components_flipped')}, flush=True)
pickle.dump(dict(STATS=STATS, SHEETS=SHEETS), open(os.environ.get('OUT', os.path.join(os.environ.get('OUT_DIR', '.'), 'muscles.pkl')) + '.stats.pkl', 'wb'))
pickle.dump(dict(res=res, G=(G.lo, G.shape, G.h), T=TOVR), open(os.environ.get('OUT', os.path.join(os.environ.get('OUT_DIR', '.'), f'muscles_{sides}.pkl')), 'wb'))
json.dump({k: dict(vol_cm3=v['vox'] * G.h ** 3 * 1e6, T=v['T']) for k, v in res.items()}, open(os.environ.get('OUT', os.path.join(os.environ.get('OUT_DIR', '.'), f'muscles_{sides}.pkl')) + '.vol.json', 'w'), indent=1)
np.save(os.path.join(os.environ.get('OUT_DIR', '.'), 'bone_occ.npy'), bone_occ); np.save(os.path.join(os.environ.get('OUT_DIR', '.'), 'grid.npy'), np.r_[G.lo, G.h])
print('done %.0fs' % (time.time() - t0))
