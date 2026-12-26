"""Diagnostic: re-run export_frames.py unchanged while counting Patella fallbacks: seat() brentq ValueError -> 0.0 and rel() length-branch no-sign-change -> grid argmin; also max |length| and |gap| residuals and alpha range. Replies to Nord #8090881044 / #8091835121. Env as recipe_glideBs3par.sh lines 9-16 plus SRC/OUT/TIMING/REVISION; writes SEAT_STATS."""
import sys,os,runpy,json
import numpy as np
A=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,A)
import patella as P
from scipy.optimize import brentq
st=dict(seat_calls=0,seat_fb=0,rel_calls=0,len_fb=0,wide_grid=0,max_abs_len_res=0.0,max_abs_gap_res=0.0,alpha=[])
def seat(s_,a):
    st['seat_calls']+=1
    h=lambda dl: s_.FT.query(P.tf_(s_.pose(a,dl),s_.sub))[0].min()-s_.g0
    try: return brentq(h,-0.045,0.03)
    except ValueError: st['seat_fb']+=1; return 0.0
def rel(s_,f,Rf,a0=None):
    st['rel_calls']+=1
    tub_f=(np.linalg.inv(Rf)@np.r_[s_.tub,1])[:3]
    def g(a):
        M=s_.pose(a,s_.seat(a)); return np.linalg.norm((M@np.r_[s_.pole,1])[:3]-tub_f)-s_.L0
    if a0 is not None:
        grid=np.linspace(a0-6,a0+6,13); vals=[g(a) for a in grid]
        if all(np.sign(vals[i])==np.sign(vals[i+1]) for i in range(len(grid)-1)): st['wide_grid']+=1; grid=np.linspace(-10,140,76); vals=[g(a) for a in grid]
    else:
        grid=np.linspace(-10,140,76); vals=[g(a) for a in grid]
    a=None
    for i in range(len(grid)-1):
        if np.sign(vals[i])!=np.sign(vals[i+1]): a=brentq(g,grid[i],grid[i+1]); break
    if a is None: st['len_fb']+=1; a=grid[int(np.argmin(np.abs(vals)))]
    dl=s_.seat(a); M=s_.pose(a,dl)
    st['max_abs_len_res']=max(st['max_abs_len_res'],abs(np.linalg.norm((M@np.r_[s_.pole,1])[:3]-tub_f)-s_.L0))
    st['max_abs_gap_res']=max(st['max_abs_gap_res'],abs(s_.FT.query(P.tf_(M,s_.sub))[0].min()-s_.g0))
    st['alpha'].append(float(a))
    return M,float(a),float(dl)
P.Patella.seat=seat; P.Patella.rel=rel
sys.argv=[A+'/export_frames.py']
try: runpy.run_path(A+'/export_frames.py',run_name='__main__')
finally:
    al=st.pop('alpha'); st['alpha_min']=min(al) if al else None; st['alpha_max']=max(al) if al else None
    json.dump(st,open(os.environ.get('SEAT_STATS','/tmp/patella_seat_stats.json'),'w'))
