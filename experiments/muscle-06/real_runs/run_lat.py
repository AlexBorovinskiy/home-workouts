import os, sys, numpy as np, time, json
import os; sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import real_bones as RB, spine_param as S, fan_param as F, geom_checks as GC
B = RB.Bones2(os.environ['BONEHUB_DIR'], os.environ['VHM_MANIFEST']); t0 = time.time(); out = {}
def GB(s): return [f'C{i}' for i in range(1, 8)] + [f'T{i}' for i in range(1, 13)] + [f'L{i}' for i in range(1, 6)] + ['sacrum', f'hip_{s}', 'sternum', f'scapula_{s}', f'clavicle_{s}', f'humerus_{s}'] + [f'rib{i}_{s}' for i in range(1, 13)]
hulls = {'ribs+spine': RB.RIBCAGE + [f'T{i}' for i in range(1, 13)] + [f'L{i}' for i in range(1, 6)],
         'ribs+spine+scap': RB.RIBCAGE + [f'T{i}' for i in range(1, 13)] + [f'L{i}' for i in range(1, 6)] + ['scapula_L', 'scapula_R']}
for side in sys.argv[1]:
    P, _ = RB.make_patches_any(B, F.required_keys(side)); P = RB.orient_insertions(P, F.fan_specs(), side)
    sp = [x for x in F.fan_specs() if x['name'] == 'latissimus_dorsi'][0]
    own = {}
    for b_, r in sp['origins'] + [sp['insertion']]: own.setdefault(S.slot_of(b_, side), []).append(np.asarray(P[S.key(b_, r, side)], float).mean(0))
    S0 = RB.straight_rows(P, sp, side, 61); best = None; cands = []
    for hn, hb in hulls.items():
        S1 = RB.hull_rows(S0, *RB.thorax_hull(B, bones_=hb))
        V, Fc, vol = RB.display_volume(B, S1, RB.fan_thickness(*S1.shape[:2]), 0.004), GB(side), own, no_regress=True)
        S2 = RB.lift_surface(B, S1, GB(side), own, clear=vol['clear_mm'] / 1e3, rounds=vol['lift_rounds'], no_regress=True)
        pre = RB.row_states(B, S1, GB(side), own); post = RB.row_states(B, S2, GB(side), own)
        # private endpoint export (Anatomy #8225256512): 2 endpoints per row, roles from the source-level mapping
        ex_all = np.concatenate([np.array(v, float).reshape(-1, 3) for v in own.values()])
        roles = ['A-tendinous'] * 6 + ['B-fascial-TLF'] * 6 + ['A-crest-ambiguous']
        recs = []
        for i, (ob, orr) in enumerate(sp['origins']):
            for col, (bn, rg, role) in ((0, (S.slot_of(ob, side), orr, roles[i])), (S2.shape[1] - 1, (S.slot_of(*sp['insertion'][:1], side), sp['insertion'][1], 'A-humeral-groove-interpolated'))):
                cen_, nrm_, ar_ = B.get(bn); fid = int(np.argmin(np.linalg.norm(cen_ - S2[i, col], axis=1))); cf = RB.closest_face(B, bn, S2[i, col])
                recs.append(dict(row=i, col=col, flat=int(i * S2.shape[1] + col), side=side, bone=bn, region=rg, role=role,
                                 S0=S0[i, col].tolist(), S1=S1[i, col].tolist(), S2=S2[i, col].tolist(), inner_layer_equals_S2=True,
                                 mesh_sha256=B.sha.get(bn), nearest_centroid_face=fid, closest_face=cf['face'], closest_face_ties=cf['ties'],
                                 closest_point=cf['closest'], barycentric=cf['barycentric'], distance_to_closest_face_mm=cf['distance_m'] * 1e3,
                                 surface_residual_mm=float(RB.surface_dist(B, bn, S2[i, col][None])[0] * 1e3),
                                 transform='reference world = donorToReference(donor STL mm*1e-3); identity rig track in donor pose; units m',
                                 frozen=bool(np.min(np.linalg.norm(ex_all - S1[i, col], axis=1)) <= 0.006), disp_S1_S2_mm=float(np.linalg.norm(S2[i, col] - S1[i, col]) * 1e3)))
        json.dump(recs, open(os.environ.get('OUT_DIR', '.') + f'/lat_endpoints_{side}_{hn}.json', 'w'), indent=1)
        ep = dict(endpoints=len(recs), frozen=sum(r_['frozen'] for r_ in recs), max_disp_mm=round(max(r_['disp_S1_S2_mm'] for r_ in recs), 3),
                  max_disp_unfrozen_mm=round(max([r_['disp_S1_S2_mm'] for r_ in recs if not r_['frozen']] or [0.0]), 3), max_residual_mm=round(max(r_['surface_residual_mm'] for r_ in recs), 3))
        rep = dict(hull=hn, rows=len(S2), rows_pre_lift=pre, rows_post_lift=post, volume=vol, endpoints=ep); print(side, rep, '%.0fs' % (time.time() - t0), flush=True)
        sc = RB.candidate_score(vol, post)
        cands.append(rep)
        if best is None or sc < best[0]: best = (sc, rep)
    out[side] = dict(selected=best[1], candidates=cands)
json.dump(out, open(os.environ.get('OUT_DIR', '.') + f'/lat_{sys.argv[1]}.json', 'w'), indent=1)
