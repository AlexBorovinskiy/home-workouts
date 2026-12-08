"""v4h: subtalar axis candidates (results/tcn_search_r.json, axes through the talar-head centre) expressed in the
v2 standing world frame (floor horizontal): inclination to the floor and medial deviation of the anterior end from the
foot line, joined with the congruence metrics of results/tcn_select_r.json (pronation range, facet seat over 18 deg).
Writes results/stj_reselect_r.json."""
import sys,os,json; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import numpy as np, chain3
from chain4 import *
from stance import Leg
s='r'; L=Leg(s); C0=chain3.Chain3(s); chain3.CJ_CHOICE[s]=unit(C0.sc-tf(C0.A0[3],L.lm['heel'])).tolist(); C=chain3.Chain3(s)
rot0,psi0=standing_with(C,6.0); W=C.world3(rot0,6.0,psi0)[3]
def orient(ax):
    a=W[:3,:3]@np.array(ax); a=a if a[1]>0 else -a; h=np.array([a[0],0,a[2]]); n=np.linalg.norm(h)
    if n<1e-9: return None
    h/=n
    if h@C.fwd<0: return None
    return float(np.degrees(np.arcsin(a[1]))),float(np.degrees(np.arctan2(-(h@C.lat),h@C.fwd)))
T=json.load(open('results/tcn_select_r.json')); rows=[]
for t in T:
    o=orient(t['axis'])
    if o: rows.append(dict(axis_signed=t['axis'],standing_inclination=o[0],standing_medial_deviation=o[1],pronation=t['pronation'],supination=t['supination'],seat_mm=t['seat_mm'],couple=t['couple']))
cur=orient(C.sax)
json.dump(dict(current=dict(axis=list(map(float,C.sax)),standing_inclination=cur[0],standing_medial_deviation=cur[1]),candidates=sorted(rows,key=lambda r:r['seat_mm'])),open('results/stj_reselect_r.json','w'),indent=1)
win=[r for r in rows if 35<=r['standing_inclination']<=47 and 10<=r['standing_medial_deviation']<=27]
print('current incl %.1f dev %.1f; %d candidates, %d in window'%(cur[0],cur[1],len(rows),len(win)))
for r in sorted(win,key=lambda r:r['seat_mm']): print(' incl %.1f dev %.1f pron %.0f seat %.2f'%(r['standing_inclination'],r['standing_medial_deviation'],r['pronation'],r['seat_mm']),np.round(r['axis_signed'],3))
