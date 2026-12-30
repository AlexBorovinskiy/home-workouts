"""Shoulder-girdle / chest-wall fans (fan_param) on the donor's real bones, donor pose: region candidates, build,
and straight-row bone penetration. Aggregates only. Usage: python3 real_girdle_check.py <stl_dir> <manifest>"""
import sys, json
import numpy as np
import real_bones as RB, fan_param as F, spine_param as S_

def bones(s):
    return ([f'C{i}' for i in range(1, 8)] + [f'T{i}' for i in range(1, 13)] + [f'L{i}' for i in range(1, 6)] +
            ['sacrum', f'hip_{s}', 'sternum', f'scapula_{s}', f'clavicle_{s}', f'humerus_{s}'] + [f'rib{i}_{s}' for i in range(1, 13)])

def run(stl_dir, manifest):
    B = RB.Bones(stl_dir, manifest); bind = RB.identity_binding(); rep = {}
    for side in 'LR':
        P, fail = RB.make_patches_any(B, F.required_keys(side)); P = RB.orient_insertions(P, F.fan_specs(), side)
        out, missing = F.build_fans(bind, P, side)
        rep[side] = dict(keys=len(P), key_failures=len(fail), built=len(out), invalid=[m[:120] for m in missing],
                         rows_through_bone={sp['name']: 'deep %d, unknown %d / %d' % RB.fan_rows_through_bone(B, P, sp, side, bones(side)) for sp in F.fan_specs()})
        wr = {}
        for sp in F.fan_specs():
            if sp['name'] not in RB.FAN_WRAP: continue
            try:
                v, f, S1 = RB.wrapped_fan_static(B, P, sp, side)
                import ql_param as Q
                c = Q.mesh_checks(v, f)
                own = {}
                for b_, r_ in sp['origins'] + [sp['insertion']]: own.setdefault(S_.slot_of(b_, side), []).append(np.asarray(P[S_.key(b_, r_, side)], float).mean(0))
                res = [RB.polyline_deep(B, row, bones(side), own) for row in S1]
                wr[sp['name']] = dict(rows_through_bone='deep %d, unknown %d / %d' % (sum(x['deep_len_mm'] > 0 for x in res), sum(x['deep_len_mm'] == 0 and x['unknown_len_mm'] > 0 for x in res), len(S1)),
                                      closed=bool(c['closed']), outward=bool(c['outward']))
            except Exception as ex: wr[sp['name']] = f'INVALID: {str(ex)[:120]}'
        rep[side]['wrapped'] = wr
    return rep

if __name__ == '__main__':
    print(json.dumps(run(sys.argv[1], sys.argv[2]), indent=1))
