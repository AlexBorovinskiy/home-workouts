"""Check producer femur factors against the public B frames (ENGINE-01 A, Nord #7934013302).
Factors come from export_frames.py with FACTORS_OUT=<local path> (donor frame, stays local, not committed).
Checks for all 571 frames: STANCE @ W[k] @ Rf[k] == bones_right.femur (column-major 4x4 in the frames file),
plus orthonormality and det=+1 of each rotation block. Prints only residuals and hashes.
Usage: python3 -I analysis/verify_factors.py FACTORS.json results/squat_frames_glideBs3par.json"""
import sys, json, hashlib
import numpy as np

fp, bp = sys.argv[1], sys.argv[2]
F = json.load(open(fp)); B = json.load(open(bp))
S = np.array(F['STANCE']); fr = B['frames']; idx = F['frame_to_key']
if len(idx) != len(fr): raise SystemExit('FAIL: frame count %d vs map %d' % (len(fr), len(idx)))
em = eo = 0.0
for f, k in zip(fr, idx):
    W = np.array(F['keys'][k]['W']); R = np.array(F['keys'][k]['Rf'])
    M = np.array(f['bones_right']['femur'], dtype=float).reshape(4, 4).T
    em = max(em, float(abs(S @ W @ R - M).max()))
    for X in (S, W, R):
        Q = X[:3, :3]
        eo = max(eo, float(abs(Q.T @ Q - np.eye(3)).max()), float(abs(np.linalg.det(Q) - 1)))
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
print('factors sha256', sha(fp)); print('frames  sha256', sha(bp))
print('frames %d keys %d  max|STANCE W Rf - femur| %.3e  rotation residual %.3e' % (len(fr), len(F['keys']), em, eo))
if em > 1e-12 or eo > 1e-9: raise SystemExit('FAIL')
print('FACTORS OK')
