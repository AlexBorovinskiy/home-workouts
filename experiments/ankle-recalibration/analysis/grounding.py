"""STANCE-TRIPOD-01 grounding G (whole-foot rigid transform of the planted forefoot frame, see standing_tripod.py).
GROUND_FILE=<results/standing_tripod*.json> [GROUND_STAGE=F_existing_dofs]: apply(C) sets C.L.Tcal = G @ T0 and returns
(G, record). G rotates about the ungrounded heel landmark HEEL0 and translates vertically only, so a STANCE transform built
about tf(C.L.Tcal, heel_local) equals the ungrounded one (yaw about a vertical line). Unset -> identity (control)."""
import os, json
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, '..')
def G_from(C, T0, g):
    from chain4 import rot_about, tf
    UP = np.array([0, 1.0, 0]); HEEL0 = tf(T0, C.heel_local)
    fh = C.fwd - (C.fwd @ UP) * UP; fh /= np.linalg.norm(fh); lh = np.cross(fh, UP)
    R = rot_about(UP, HEEL0, g['yaw_deg']) @ rot_about(lh, HEEL0, g['pitch_deg']) @ rot_about(fh, HEEL0, g['roll_deg']); R = R.copy(); R[1, 3] += g['h_mm'] / 1000
    return R
def apply(C):
    f = os.environ.get('GROUND_FILE')
    if not f: return np.eye(4), None
    D = json.load(open(os.path.join(ROOT, 'results', f))); st = os.environ.get('GROUND_STAGE', 'F_existing_dofs')
    rec = [r for r in D['rows'] if r['stage'] == st][0]; T0 = C.L.Tcal.copy(); G = G_from(C, T0, rec['grounding']); C.L.Tcal = G @ T0
    return G, dict(file=f, stage=st, grounding=rec['grounding'], floor=D['floor'], standing=rec['x'])
