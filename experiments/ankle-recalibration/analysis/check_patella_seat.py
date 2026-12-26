"""Diagnostic: re-run export_frames.py unchanged while counting Patella.seat brentq fallbacks (return 0.0). Reply to Nord #8090881044. Env as in recipe_glideBs3par.sh lines 9-16 plus SRC/OUT/TIMING/REVISION; writes counts to SEAT_STATS."""
import sys,os,runpy,json
A=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,A)
import patella as P
from scipy.optimize import brentq
st=dict(calls=0,fallback=0,fb_angles=[],bracket_min=[])
orig=P.Patella.seat
def seat(s_,a):
    st['calls']+=1
    h=lambda dl: s_.FT.query(P.tf_(s_.pose(a,dl),s_.sub))[0].min()-s_.g0
    try: return brentq(h,-0.045,0.03)
    except ValueError:
        st['fallback']+=1; st['fb_angles'].append(float(a)); return 0.0
P.Patella.seat=seat
sys.argv=[A+'/export_frames.py']
try: runpy.run_path(A+'/export_frames.py',run_name='__main__')
finally:
    json.dump(dict(calls=st['calls'],fallback=st['fallback'],fb_min=min(st['fb_angles']) if st['fb_angles'] else None,fb_max=max(st['fb_angles']) if st['fb_angles'] else None),open(os.environ.get('SEAT_STATS','/tmp/patella_seat_stats.json'),'w'))
