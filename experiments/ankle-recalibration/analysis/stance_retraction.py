"""MVP-12 sagittal, shoulder-girdle part: scapular retraction + posterior tilt at stance (moves the GH centre back),
fading with smoothstep by S_FADE of the descent into the unchanged ghfit girdle at depth.
Input: REPLAY = current candidate replay (50cd302), ANGLES = right ghfit angles (shoulder_girdle_11403d5.json).
Output: results/stance_retraction_R.json (right package) -> girdle_mirror_left.py -> both sides."""
import os, sys, json
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); RES = os.path.join(HERE, '..', 'results'); sys.path.insert(0, HERE)
import shoulder_girdle as G
RET = float(os.environ.get('RET', '12')); TILT = float(os.environ.get('TILT', '5')); S_FADE = float(os.environ.get('S_FADE', '0.6'))
src = json.load(open(os.path.join(RES, os.environ.get('ANGLES', 'shoulder_girdle_11403d5.json'))))
Dmax = max(f['pelvisDropMm'] for f in G.RP['frames'])
sm = lambda x: (lambda y: y * y * (3 - 2 * y))(min(max(x, 0.0), 1.0))
rows = src['sides']['R']['modes']['ghfit']
for fi, r in enumerate(rows):
    w = 1 - sm(G.RP['frames'][fi]['pelvisDropMm'] / Dmax / S_FADE)
    r['angles']['ret'] += RET * w; r['angles']['tilt'] += TILT * w
json.dump(src, open(os.path.join(RES, 'stance_retraction_angles.json'), 'w'))
os.environ['ANGLES'] = 'stance_retraction_angles.json'
G.export_world('ghfit', 'stance_retraction_R.json')
sd = G.Side('R'); c = sd.chain(rows[0]['angles']); print('stance GH shift (thorax frame) dx %.1f dy %.1f dz %.1f mm' % tuple((c['GH'] - sd.GH0) * 1000))
