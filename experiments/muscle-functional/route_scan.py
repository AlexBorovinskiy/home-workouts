"""Route scan of registered MTU paths over a whole exported cycle (and optional intermediate poses), ready for the ANATOMY
registration (#7705396473 / #7715489576 ask Claude to "test route outside tibia/talus and continuous sampled/intermediate
poses, allowing only declared terminal surface contact").

For every unique descent pose (ascent = exact mirror) and every muscle in the registry: path length, wrap engagement, and
segment-triangle crossings with the bone meshes. Contact that is DECLARED is not counted: crossings with the origin/insertion body
near the attachment point (terminal surface contact, within TERMINAL_MM = 5 mm of the attachment point). Any other crossing is reported
with its frame, body and segment index. Results are geometric flags, not forces.

Usage (from experiments/muscle-functional):
  REGISTRY=registry.json FRAMES=squat_frames_glideBs3.json [MID=squat_frames_glideBs3_mid.json] [MUSCLES=ta,tp] \
  OUT=route_scan_<tag>.json python3 route_scan.py
With the MUSCLE-01A synthetic fixture the output is a harness test only (fixture points are a grid, not anatomy)."""
import os, sys, json
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', 'ankle-recalibration'))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(ROOT, 'analysis')); os.environ.setdefault('ANKLE_DATA', os.path.join(ROOT, 'data_sym'))
import mtu
from geom import surf
mat = lambda v: np.array(v, float).reshape(4, 4).T
FOOT = ('navicular', 'cuboid', 'medial_cuneiform', 'intermediate_cuneiform', 'lateral_cuneiform', 'metatarsal_1', 'metatarsal_2', 'metatarsal_3',
        'metatarsal_4', 'metatarsal_5', 'phalange_foot_1', 'phalange_foot_2', 'phalange_foot_3', 'phalange_foot_4', 'phalange_foot_5')
MESHES = {'tibia': 'tibia', 'fibula': 'fibula', 'talus': 'talus', 'calcaneus': 'calcaneus', **{m: 'forefoot' for m in FOOT}}   # mesh -> frames body
NOT_SCANNED = ['femur', 'patella', 'pelvis']   # separate buffers; reported as not checked, never as 0 crossings
TERM = float(os.environ.get('TERMINAL_MM', '5')) / 1000   # declared terminal contact: crossings within this distance of the attachment point


def hits_on_segment(P0, P1, tris):
    """Moller-Trumbore (same arithmetic as mtu.segment_mesh_crossings); returns the intersection points."""
    d = P1 - P0; e1 = tris[:, 1] - tris[:, 0]; e2 = tris[:, 2] - tris[:, 0]; h = np.cross(d, e2); a = (e1 * h).sum(1)
    ok = np.abs(a) > 1e-24; f = np.where(ok, 1 / np.where(ok, a, 1), 0); s = P0 - tris[:, 0]; u = f * (s * h).sum(1); q = np.cross(s, e1)
    v = f * (d * q).sum(1); t = f * (e2 * q).sum(1); m = ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (t >= 0) & (t <= 1)
    return P0 + t[m][:, None] * d


def unique_descent(F):
    out, last = [], None
    for f in F:
        if f.get('direction') not in ('descent', None) and f.get('hold_until') is None: continue
        k = json.dumps(f['bones_right'], sort_keys=True)
        if k != last: out.append(f); last = k
    return out


def declared(R, pid):
    """Declared terminal contact of a path endpoint: registry point may carry declared_contact = {meshes: [...], radius_mm: r};
    default: every mesh of the point's body, radius TERMINAL_MM. Applied ONLY to the terminal segment of that endpoint."""
    p = R['points'][pid]; d = p.get('declared_contact') or {}
    return set(d.get('meshes') or [m for m, b in MESHES.items() if b == p['body']]), float(d.get('radius_mm', TERM * 1000)) / 1000


def scan(R, frames, muscles, S, label):
    rows = []
    for f in frames:
        pose = {b: mat(v) for b, v in f['bones_right'].items()}
        T = {m: (S[m][0] @ pose[MESHES[m]][:3, :3].T + pose[MESHES[m]][:3, 3])[S[m][2]] for m in S}
        r = dict(t=f['t'], drop_mm=f.get('pelvis_drop_mm'), source=label, muscles={})
        for mu in muscles:
            L, poly, eng = mtu.path_length(R, mu, pose); items = R['muscles'][mu]['path']
            (om, orad), (im, irad) = declared(R, items[0]), declared(R, items[-1]); last = len(poly) - 2; hits = []
            for k in range(len(poly) - 1):
                for m in S:
                    X = hits_on_segment(poly[k], poly[k + 1], T[m])
                    if k == 0 and m in om: X = X[np.linalg.norm(X - poly[0], axis=1) > orad]          # declared origin contact (terminal segment only)
                    if k == last and m in im: X = X[np.linalg.norm(X - poly[-1], axis=1) > irad]      # declared insertion contact (terminal segment only)
                    if len(X): hits.append(dict(segment=k, mesh=m, body=MESHES[m], crossings=int(len(X)),
                                                nearest_to_endpoint_mm=float(min(np.linalg.norm(X - poly[0], axis=1).min(), np.linalg.norm(X - poly[-1], axis=1).min()) * 1000)))
            r['muscles'][mu] = dict(length_m=L, wraps_engaged=eng, undeclared_crossings=hits)
        rows.append(r)
    return rows


def selftest(S, F):
    """Controls on the real tibia mesh at the first frame: (1) terminal-segment crossing within 1 mm of the origin -> not counted;
    (2) NON-terminal segment crossing ~1 mm from the origin (inside the 5 mm radius) -> must be counted; (3) straight chord through
    the tibia shaft from a tibia origin -> counted."""
    f = F[0]; M = mat(f['bones_right']['tibia']); V, N, _ = S['tibia']; i = int(np.argmax(V[:, 0])); v, n = V[i], N[i]
    t1 = np.cross(n, [0, 1, 0.]); t1 /= np.linalg.norm(t1); loc = lambda x: x                               # points are tibia-local already
    ins = v + 0.15 * np.array([0, -1, 0.]) + 0.03 * n
    def reg(path_pts):
        P = {('p%d' % k): dict(body='tibia', xyz=list(map(float, x))) for k, x in enumerate(path_pts)}; return dict(points=P, wraps={}, muscles={'c': dict(path=list(P))})
    cases = {'terminal_within_radius_not_counted': (reg([v - 0.0005 * n, v + 0.02 * n, ins]), False),
             'nonterminal_near_origin_counted': (reg([v + 0.002 * n, v + 0.02 * n, v - 0.004 * n + 0.001 * t1, v + 0.03 * n + 0.001 * t1, ins]), True),
             'shaft_chord_counted': (reg([v + 0.001 * n, v - 0.2 * n]), True)}
    out = {}
    for k, (Rr, expect) in cases.items():
        hit = bool(scan(Rr, [f], ['c'], {'tibia': S['tibia']}, 'selftest')[0]['muscles']['c']['undeclared_crossings'])
        out[k] = dict(expected=expect, flagged=hit, ok=hit == expect)
    return out


if __name__ == '__main__':
    reg = os.environ.get('REGISTRY', os.path.join(HERE, 'registry.muscle01a.synthetic.json')); R = mtu.load_registry(reg)
    F = json.load(open(os.path.join(ROOT, 'results', os.environ.get('FRAMES', 'squat_frames_glideBs3.json'))))['frames']
    muscles = [m for m in os.environ.get('MUSCLES', ','.join(R['muscles'])).split(',') if m]
    S = {m: surf(m, 'r') for m in MESHES}
    ST = selftest(S, F); print('selftest', ST); assert all(v['ok'] for v in ST.values())
    rows = scan(R, unique_descent(F), muscles, S, 'keys')
    if os.environ.get('MID'):
        rows += scan(R, json.load(open(os.path.join(ROOT, 'results', os.environ['MID'])))['frames'], muscles, S, 'mid')
    summ = {}
    for m in muscles:
        bad = [(r['source'], r['t'], h) for r in rows for h in r['muscles'][m]['undeclared_crossings']]
        Ls = [r['muscles'][m]['length_m'] for r in rows]
        summ[m] = dict(poses=len(rows), poses_with_undeclared_crossing=len({(s, t) for s, t, _ in bad}), first=bad[0] if bad else None,
                       length_range_m=[min(Ls), max(Ls)], meshes_hit=sorted({h['mesh'] for _, _, h in bad}))
        print(m, {k: v for k, v in summ[m].items() if k != 'first'})
    status = R.get('status', 'unknown')
    json.dump(dict(registry=os.path.basename(reg), registry_status=status, frames=os.environ.get('FRAMES', 'squat_frames_glideBs3.json'), mid=os.environ.get('MID'),
                   declared_contact_rule='only on the terminal segment of an endpoint: crossings with its declared meshes (default: meshes of its body) within its declared radius (default TERMINAL_MM) are not counted', terminal_mm=TERM * 1000, coverage=dict(scanned_meshes=MESHES, not_scanned=NOT_SCANNED), selftest=ST, summary=summ, rows=rows),
              open(os.path.join(HERE, os.environ.get('OUT', 'route_scan.json')), 'w'), indent=1)
