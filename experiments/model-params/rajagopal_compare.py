"""MASTER-PLAN-01 §08 (Claude): applicability of Rajagopal2016 vs RajagopalLaiUhlrich2023 to the project's deep squat.
Reads the two original .osim files from a local checkout of opensim-org/opensim-models (not copied into this repo) and writes
rajagopal_compare.json: coordinate ranges, knee/patella function domains, and per-muscle parameter / path / wrap differences for
the MUSCLE-05 first queue + calf. Usage: python3 rajagopal_compare.py /path/to/opensim-models/Models/Rajagopal"""
import json, math, os, sys, hashlib
import xml.etree.ElementTree as ET

# par B bottom angles (Claude #7862518457, from squat_frames_glideBs3par / lumbopelvic): knee 126.4, hip (pelvis-femur) 110.6, ankle DF 22.5
OURS = {'knee_angle_r': 126.4, 'hip_flexion_r': 110.6, 'ankle_angle_r': 22.5}
QUEUE = ['recfem_r', 'vaslat_r', 'vasmed_r', 'vasint_r', 'bflh_r', 'bfsh_r', 'semiten_r', 'semimem_r', 'glmax1_r', 'glmax2_r',
         'glmax3_r', 'glmed1_r', 'glmed2_r', 'glmed3_r', 'glmin1_r', 'glmin2_r', 'glmin3_r', 'addmagDist_r', 'addmagIsch_r',
         'addmagMid_r', 'addmagProx_r', 'soleus_r', 'gasmed_r', 'gaslat_r', 'tibant_r']
FILES = ('Rajagopal2016.osim', 'RajagopalLaiUhlrich2023.osim')


def load(path):
    raw = open(path, 'rb').read(); r = ET.fromstring(raw)
    coords = {c.get('name'): [round(math.degrees(float(x)), 3) for x in c.find('range').text.split()]
              for c in r.iter('Coordinate') if c.find('range') is not None}
    funcs = {}
    for j in r.iter('CustomJoint'):
        if j.get('name') not in ('walker_knee_r', 'patellofemoral_r'): continue
        for ta in j.iter('TransformAxis'):
            for c in ta:
                if c.get('name') == 'function':
                    x = c.find('x'); dom = None
                    if x is not None:
                        v = [math.degrees(float(t)) for t in x.text.split()]; dom = [round(min(v), 3), round(max(v), 3)]
                    funcs[f"{j.get('name')}.{ta.get('name')}"] = dict(kind=c.tag, domain_deg=dom)
    mus = {}
    for m in r.find('.//ForceSet/objects'):
        n = m.get('name')
        if n not in QUEUE: continue
        g = lambda t: float(m.find(t).text)
        pts = [dict(kind=p.tag, body=p.find('socket_parent_frame').text.split('/')[-1],
                    location=[float(v) for v in p.find('location').text.split()] if p.find('location') is not None else None)
               for p in m.find('.//PathPointSet/objects')]
        mus[n] = dict(F_max=g('max_isometric_force'), l_opt=g('optimal_fiber_length'), l_ts=g('tendon_slack_length'),
                      pennation_deg=math.degrees(g('pennation_angle_at_optimal')), points=pts,
                      wraps=[w.find('wrap_object').text for w in m.iter('PathWrap')])
    return dict(sha256=hashlib.sha256(raw).hexdigest(), coords=coords, functions=funcs, muscles=mus)


def main(d):
    A, B = (load(os.path.join(d, f)) for f in FILES)
    cover = {}
    for k, v in OURS.items():
        cover[k] = {f: dict(range=X['coords'][k], inside=X['coords'][k][0] <= v <= X['coords'][k][1]) for f, X in zip(FILES, (A, B))}
        cover[k]['ours_bottom_deg'] = v
    fdom = {}
    for k in sorted(set(A['functions']) | set(B['functions'])):
        fdom[k] = {f: X['functions'].get(k) for f, X in zip(FILES, (A, B))}
        dom = B['functions'].get(k, {}).get('domain_deg')
        fdom[k]['ours_knee_beyond_2023_domain'] = (dom is not None and OURS['knee_angle_r'] > dom[1])
    diff = {}
    for n in QUEUE:
        a, b = A['muscles'][n], B['muscles'][n]
        rel = lambda k: (b[k] - a[k]) / a[k]
        moved = [i for i, (p, q) in enumerate(zip(a['points'], b['points'])) if p['location'] != q['location'] or p['body'] != q['body']]
        diff[n] = dict(l_opt=[a['l_opt'], b['l_opt']], l_ts=[a['l_ts'], b['l_ts']], F_max=[a['F_max'], b['F_max']],
                       l_opt_rel=round(rel('l_opt'), 4), l_ts_rel=round(rel('l_ts'), 4),
                       points_moved=moved, wraps=[a['wraps'], b['wraps']])
    return dict(source='opensim-org/opensim-models Models/Rajagopal', sha256={f: X['sha256'] for f, X in zip(FILES, (A, B))},
                coordinate_coverage=cover, knee_patella_functions=fdom, muscles=diff,
                note='Generic unscaled models; values are not donor parameters. Path/parameter numbers are for comparison only.')


if __name__ == '__main__':
    out = main(sys.argv[1])
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'rajagopal_compare.json')
    json.dump(out, open(p, 'w'), indent=1); print(p)
