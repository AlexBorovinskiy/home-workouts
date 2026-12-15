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
BODIES = ('tibia', 'fibula', 'talus', 'calcaneus')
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


def scan(R, frames, muscles, S, label):
    rows = []
    for f in frames:
        pose = {b: mat(v) for b, v in f['bones_right'].items()}
        T = {b: (S[b][0] @ pose[b][:3, :3].T + pose[b][:3, 3])[S[b][2]] for b in S}
        r = dict(t=f['t'], drop_mm=f.get('pelvis_drop_mm'), source=label, muscles={})
        for m in muscles:
            L, poly, eng = mtu.path_length(R, m, pose); items = R['muscles'][m]['path']
            o_body = R['points'][items[0]]['body']; i_body = R['points'][items[-1]]['body']; hits = []
            for k in range(len(poly) - 1):
                for b in S:
                    X = hits_on_segment(poly[k], poly[k + 1], T[b])
                    if b == o_body: X = X[np.linalg.norm(X - poly[0], axis=1) > TERM]      # declared origin contact
                    if b == i_body: X = X[np.linalg.norm(X - poly[-1], axis=1) > TERM]     # declared insertion contact
                    if len(X): hits.append(dict(segment=k, body=b, crossings=int(len(X)), nearest_to_endpoint_mm=float(min(np.linalg.norm(X - poly[0], axis=1).min(), np.linalg.norm(X - poly[-1], axis=1).min()) * 1000)))
            r['muscles'][m] = dict(length_m=L, wraps_engaged=eng, undeclared_crossings=hits)
        rows.append(r)
    return rows


if __name__ == '__main__':
    reg = os.environ.get('REGISTRY', os.path.join(HERE, 'registry.muscle01a.synthetic.json')); R = mtu.load_registry(reg)
    F = json.load(open(os.path.join(ROOT, 'results', os.environ.get('FRAMES', 'squat_frames_glideBs3.json'))))['frames']
    muscles = [m for m in os.environ.get('MUSCLES', ','.join(R['muscles'])).split(',') if m]
    S = {b: surf(b, 'r') for b in BODIES}
    rows = scan(R, unique_descent(F), muscles, S, 'keys')
    if os.environ.get('MID'):
        rows += scan(R, json.load(open(os.path.join(ROOT, 'results', os.environ['MID'])))['frames'], muscles, S, 'mid')
    summ = {}
    for m in muscles:
        bad = [(r['source'], r['t'], h) for r in rows for h in r['muscles'][m]['undeclared_crossings']]
        Ls = [r['muscles'][m]['length_m'] for r in rows]
        summ[m] = dict(poses=len(rows), poses_with_undeclared_crossing=len({(s, t) for s, t, _ in bad}), first=bad[0] if bad else None,
                       length_range_m=[min(Ls), max(Ls)], bodies_hit=sorted({h['body'] for _, _, h in bad}))
        print(m, {k: v for k, v in summ[m].items() if k != 'first'})
    status = R.get('status', 'unknown')
    json.dump(dict(registry=os.path.basename(reg), registry_status=status, frames=os.environ.get('FRAMES', 'squat_frames_glideBs3.json'), mid=os.environ.get('MID'),
                   declared_contact_rule='crossings with the origin (insertion) body within TERMINAL_MM of the origin (insertion) point are declared terminal contact and not counted', terminal_mm=TERM * 1000, summary=summ, rows=rows),
              open(os.path.join(HERE, os.environ.get('OUT', 'route_scan.json')), 'w'), indent=1)
