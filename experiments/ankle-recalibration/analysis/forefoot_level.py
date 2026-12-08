"""Forefoot levelling at stance (owner-approved 2026-12-08): the v5d standing forefoot is inverted (MT5 head on the floor,
MT1 head 14 mm above it). Pronate the whole midfoot+forefoot block (navicular, cuboid, cuneiforms, metatarsals,
phalanges) relative to the rearfoot at the midtarsal (Chopart) joint, about the foot long axis (2nd metatarsal direction)
through the navicular centroid, by THETA so that the plantar points of heads 1 and 5 lie at the same height.
The rearfoot, midfoot, leg and the squat motion are unchanged (in the squat the forefoot block is planted, so the
correction is one constant world matrix for the whole forefoot block). Checks: TMT pair signed gaps (cuneiforms/cuboid vs
MT bases), MT head heights, toe heights, inter-metatarsal gaps. Writes results/forefoot_level.json."""
import os, sys, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); ROOT = os.path.join(HERE, '..')
os.environ.setdefault('ANKLE_DATA', os.path.join(ROOT, 'data_sym'))
import numpy as np
from scipy.optimize import brentq
from scipy.spatial import cKDTree
import calf_raise as CR            # reuses STANCE, FF, MT, PH, HD, surf helpers (runs the calf raise once, ~12 s)
FOOT = CR.FOOT; FF = CR.FF; tf = CR.tf
ld = lambda n: np.load(os.path.join(FOOT, n + '_r.npy')).astype(float)
W = {n: tf(FF, ld(n).reshape(-1, 3)) for n in ['medial_cuneiform', 'intermediate_cuneiform', 'lateral_cuneiform', 'cuboid', 'navicular'] + ['metatarsal_%d' % i for i in range(1, 6)] + ['phalange_foot_%d' % i for i in range(1, 6)]}
V = W['metatarsal_2']; c = V.mean(0); ax = np.linalg.svd(V - c, full_matrices=False)[2][0]
fwd = CR.HD[2][:3] - c; ax = ax if ax @ fwd > 0 else -ax; base = V[(V - c) @ ax < ((V - c) @ ax).min() + 0.015].mean(0)
PIVOT = W['navicular'].mean(0)     # midtarsal (Chopart) pronation: whole midfoot+forefoot about the foot long axis through the navicular
def R_of(th): return CR.rot_about(PIVOT, ax, th)
def heights(th):
    T = R_of(th); return [tf(T, W['metatarsal_%d' % i])[:, 1].min() for i in range(1, 6)], [tf(T, W['phalange_foot_%d' % i])[:, 1].min() for i in range(1, 6)]
f = lambda th: heights(th)[0][0] - heights(th)[0][4]
THETA = brentq(f, -30, 30)
def sgap_pair(a, b, Ta, Tb):
    Va, Na = CR.surf(ld(a).reshape(-1, 3)); Vb, Nb = CR.surf(ld(b).reshape(-1, 3))
    A = Ta @ FF; B = Tb @ FF
    Vaw = Va @ A[:3, :3].T + A[:3, 3]; Naw = Na @ A[:3, :3].T; Vbw = Vb @ B[:3, :3].T + B[:3, 3]; Nbw = Nb @ B[:3, :3].T
    d, j = cKDTree(Vbw).query(Vaw); s1 = np.einsum('ij,ij->i', Vaw - Vbw[j], Nbw[j]); g1 = np.where(s1 < 0, -d, d)
    d2, j2 = cKDTree(Vaw).query(Vbw); s2 = np.einsum('ij,ij->i', Vbw - Vaw[j2], Naw[j2]); g2 = np.where(s2 < 0, -d2, d2)
    return float(min(g1.min(), g2.min()) * 1000)
I = np.eye(4); out = {}
for name, th in (('before', 0.0), ('after', THETA)):
    T = R_of(th); mh, ph = heights(th); fl = min(min(mh), min(ph))
    tmt = {'%s-%s' % (a, b): sgap_pair(a, b, T, T) for a, b in [('medial_cuneiform', 'metatarsal_1'), ('intermediate_cuneiform', 'metatarsal_2'), ('lateral_cuneiform', 'metatarsal_3'), ('cuboid', 'metatarsal_4'), ('cuboid', 'metatarsal_5'), ('medial_cuneiform', 'metatarsal_2'), ('lateral_cuneiform', 'metatarsal_4')]}
    from squat_sym import mesh
    Bt = np.array(CR.rows[0]['bones_right']['talus']).reshape(4, 4).T; Bc = np.array(CR.rows[0]['bones_right']['calcaneus']).reshape(4, 4).T
    def gw(P, M, n2, T2):
        Va, Na = CR.surf(P.reshape(-1, 3)); Va = Va @ M[:3, :3].T + M[:3, 3]; Na = Na @ M[:3, :3].T
        Vb, Nb = CR.surf(ld(n2).reshape(-1, 3)); A = T2 @ FF; Vb = Vb @ A[:3, :3].T + A[:3, 3]; Nb = Nb @ A[:3, :3].T
        d, j = cKDTree(Vb).query(Va); s1 = np.einsum('ij,ij->i', Va - Vb[j], Nb[j]); d2, j2 = cKDTree(Va).query(Vb); s2 = np.einsum('ij,ij->i', Vb - Va[j2], Na[j2])
        return float(min(np.where(s1 < 0, -d, d).min(), np.where(s2 < 0, -d2, d2).min()) * 1000)
    mid = dict(talus_navicular=gw(mesh('talus', 'r'), Bt, 'navicular', T), calcaneus_cuboid=gw(mesh('calcaneus', 'r'), Bc, 'cuboid', T))
    cal_min = (mesh('calcaneus', 'r').reshape(-1, 3) @ Bc[:3, :3].T + Bc[:3, 3])[:, 1].min()
    out[name] = dict(theta_deg=th, midtarsal_signed_gap_mm=mid, heel_bone_above_floor_mm=(cal_min - min(min(mh), min(ph))) * 1000, mt_plantar_above_floor_mm=[(h - fl) * 1000 for h in mh], toe_above_floor_mm=[(h - fl) * 1000 for h in ph], floor_y=fl,
                     floor_shift_mm=(fl - out['before']['floor_y']) * 1000 if name == 'after' else 0.0, tmt_signed_gap_mm=tmt)
out['tmt_axis'] = dict(point=base.tolist(), direction=ax.tolist())
out['matrix_world_correction'] = [float(x) for x in R_of(THETA).T.reshape(-1)]
out['contract'] = 'whole forefoot block (navicular, cuboid, cuneiforms, metatarsals, phalanges): M_new = Corr @ M_forefoot (world; constant over the squat because the forefoot is planted); talus/calcaneus/leg unchanged. Corr = rotation about the foot long axis through the navicular centroid by theta. The lowest forefoot point moves by floor_shift_mm: raise floorY by that amount (or lower the model).'
json.dump(out, open(os.path.join(ROOT, 'results', 'forefoot_level.json'), 'w'), indent=1)
for k in ('before', 'after'):
    o = out[k]; print(k, 'theta %.2f | MT heads above floor %s | toes %s | floor shift %.1f mm' % (o['theta_deg'], np.round(o['mt_plantar_above_floor_mm'], 1).tolist(), np.round(o['toe_above_floor_mm'], 1).tolist(), o['floor_shift_mm']))
    print('   midtarsal gaps', {kk: round(v, 2) for kk, v in o['midtarsal_signed_gap_mm'].items()}, 'heel bone above floor %.1f mm' % o['heel_bone_above_floor_mm'])
    print('   TMT gaps', {kk: round(v, 2) for kk, v in o['tmt_signed_gap_mm'].items()})
