"""Shoulder-girdle / chest-wall fans (fan_param) on the donor's real bones, donor pose: region candidates, build,
and straight-row bone penetration. Aggregates only. Usage: python3 real_girdle_check.py <stl_dir> <manifest>"""
import sys, json
import real_bones as RB, fan_param as F

def bones(s):
    return ([f'C{i}' for i in range(1, 8)] + [f'T{i}' for i in range(1, 13)] + [f'L{i}' for i in range(1, 6)] +
            ['sacrum', f'hip_{s}', 'sternum', f'scapula_{s}', f'clavicle_{s}', f'humerus_{s}'] + [f'rib{i}_{s}' for i in range(1, 13)])

def run(stl_dir, manifest):
    B = RB.Bones(stl_dir, manifest); bind = RB.identity_binding(); rep = {}
    for side in 'LR':
        P, fail = RB.make_patches_any(B, F.required_keys(side)); P = RB.orient_insertions(P, F.fan_specs(), side)
        out, missing = F.build_fans(bind, P, side)
        rep[side] = dict(keys=len(P), key_failures=len(fail), built=len(out), invalid=[m[:120] for m in missing],
                         rows_through_bone={sp['name']: '%d/%d' % RB.fan_rows_through_bone(B, P, sp, side, bones(side)) for sp in F.fan_specs()})
    return rep

if __name__ == '__main__':
    print(json.dumps(run(sys.argv[1], sys.argv[2]), indent=1))
