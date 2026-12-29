"""Run the back group (multifidus, erector spinae) on the donor's real bones in the donor pose and report only
aggregates: straight centerlines deeper than 2 mm inside a bone, display via points added by real_bones.route, bands
built. Private inputs: BoneHub STL dir and data/vhm/manifest-world.json. Usage: python3 real_spine_check.py <stl_dir> <manifest>"""
import sys, json, numpy as np
import real_bones as RB, spine_param as S

def run(stl_dir, manifest):
    B = RB.Bones(stl_dir, manifest); bind = RB.identity_binding(); rep = {}
    ALL = lambda s: [f'T{i}' for i in range(1, 13)] + [f'L{i}' for i in range(1, 6)] + ['sacrum', f'hip_{s}'] + [f'rib{i}_{s}' for i in range(6, 13)]
    for side in 'LR':
        e = np.array([0, 0, 1.0 if side == 'R' else -1.0]); P, fail = RB.make_patches(B, S.required_keys(side))
        r = dict(keys=len(P), key_failures=len(fail), paths=0, through_bone_before=0, through_bone_after=0, via_points=0, bands_built=0, remaining={})
        for sp in S.multifidus_specs() + S.erector_specs():
            push = -RB.EX + (0.7 * e if sp['name'].startswith('spinalis') else 0 * e)    # posterior; spinalis also lateral
            h0, _ = RB.path_penetration(B, P, sp['path'], side, ALL(side)); r['paths'] += 1; r['through_bone_before'] += bool(h0)
            np_, add, n, rem = RB.route(B, P, sp['path'], side, ALL(side), push); r['via_points'] += n
            if rem: r['through_bone_after'] += 1; r['remaining'][sp['name']] = rem
            Q = dict(P); Q.update(add)
            try: S.path_band(bind, np_, side, Q); r['bands_built'] += 1
            except Exception as ex: r.setdefault('invalid', {})[sp['name']] = str(ex)[:200]
            # exact metric (surface crossings, inside-intervals deeper than 2 mm), search and score from one source
            W0 = RB.scoring_nodes(P, sp['path'], side)[2]
            h0 = RB.deep_interval_list(B, W0, ALL(side), RB.anchor_mask_points(P, sp['path'], side))
            xp, xadd, xn, xrem = RB.route_exact(B, P, sp['path'], side, ALL(side), push)
            r.setdefault('exact', dict(straight=0, routed=0, via=0, remaining={}))
            r['exact']['straight'] += bool(h0); r['exact']['routed'] += bool(xrem); r['exact']['via'] += xn
            if xrem: r['exact']['remaining'][sp['name']] = xrem
        rep[side] = r
    rep['stl_sha256'] = {k: v[:16] for k, v in sorted(B.sha.items())}
    return rep

if __name__ == '__main__':
    print(json.dumps(run(sys.argv[1], sys.argv[2]), indent=1))
