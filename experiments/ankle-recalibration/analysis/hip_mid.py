"""PHYSICS-07c: femur-pelvis contact (lumbopelvic.femur_pelvis_gap: articular signed gap + extra-articular neck/trochanter
clearance) on ALL B-s3 descent keys and on player-style midpoints, with the pelvis pitch from lumbopelvic (candidate);
at midpoints the pitch is linear in u (as a player would interpolate the pelvis channel). Right side (left = mirror)."""
import os, sys, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); ROOT = os.path.join(HERE, '..')
os.environ.setdefault('ANKLE_DATA', os.path.join(ROOT, 'data_sym'))
import lumbopelvic as LP, squat_sym as Q
FR_ = os.environ.get('FRAMES', 'squat_frames_glideBs3.json'); MID = os.environ.get('MID', 'squat_frames_glideBs3_mid.json'); LPF = os.environ.get('LP', 'lumbopelvic_glideBs3.json')
F = json.load(open(os.path.join(ROOT, 'results', FR_)))['frames']; L = json.load(open(os.path.join(ROOT, 'results', LPF)))['rows']['candidate']
pel = {r['t']: r['pelvis_pitch_deg'] for r in L}; out = {}
PART = os.environ.get('PART', 'keys,mid').split(',')   # run halves in parallel; default both (unchanged)
keys = [f for f in F if f['direction'] == 'descent' or f.get('hold_until') is not None] if 'keys' in PART else []
seen, rows = set(), []
for f in keys:
    k = json.dumps(f['bones_right']['femur']) + str(pel[f['t']])
    if k in seen: continue
    seen.add(k); rows.append(dict(t=f['t'], drop_mm=f['pelvis_drop_mm'], pelvis_pitch_deg=pel[f['t']], **LP.femur_pelvis_gap(f, pel[f['t']], Q.H0)))
out['keys'] = rows; print('keys', len(rows), flush=True)
M = json.load(open(os.path.join(ROOT, 'results', MID)))['frames'] if 'mid' in PART else []; rows = []
for g in M:
    u = g['interp']['u']; p = (1 - u) * pel[g['interp']['t0']] + u * pel[g['interp']['t1']]
    rows.append(dict(t=g['t'], u=u, drop_mm=g['pelvis_drop_mm'], pelvis_pitch_deg=p, **LP.femur_pelvis_gap(g, p, Q.H0)))
out['mid'] = rows
for k in ('keys', 'mid'):
    R = out[k]
    if not R: continue
    out[k + '_min'] = {q: min(r[q] for r in R if r[q] is not None) for q in ('articular_min_gap_mm', 'extra_articular_clearance_mm')}
    print(k, out[k + '_min'], flush=True)
json.dump(out, open(os.path.join(ROOT, 'results', os.environ.get('OUT', 'hip_mid.json')), 'w'), indent=1)
