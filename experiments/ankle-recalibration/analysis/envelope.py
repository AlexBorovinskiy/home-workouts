"""Closed-chain limit without the redundant degree of freedom being fixed by the solver start.
With the forefoot planted and the heel on the midtarsal axis, the heel-height condition is identically
satisfied, so each talocrural step leaves one free parameter (subtalar phi; midtarsal psi follows from the
knee-lateral condition). Here phi is scanned on a grid, psi solved per phi, and two answers are reported:
  envelope  - last contiguous talocrural step reachable by any phi path with |dphi| <= DPHI per step
              and all monitored gaps >= 0 (dynamic programming over the grid);
  maxmin    - the selection rule 'maximise the minimum monitored gap' (most congruent configuration),
              followed greedily with the same continuity limit.
Also measures the contact-free subtalar supination at standing (talus-calcaneus gap = 0).
Usage: python3 analysis/envelope.py r|l [phi_standing=6]"""
import sys,os,json
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import numpy as np, chain3
from chain4 import *
from stance import Leg
from scipy.optimize import brentq, least_squares
KEYS=('tibia','fibula','talus_calc','talus_nav','calc_fibula')
GRID=np.arange(-4.0,24.01,1.0); DPHI=2.0; KMAX=40
s=sys.argv[1]; phi_st=float(sys.argv[2]) if len(sys.argv)>2 else 6.0
L=Leg(s); C0=chain3.Chain3(s); chain3.CJ_CHOICE[s]=unit(C0.sc-tf(C0.A0[3],L.lm['heel'])).tolist(); C=chain3.Chain3(s)
rot0,psi0=standing_with(C,phi_st)
Tt0,_,Tc0,_=C.world3(rot0,phi_st,psi0); k0=tf(Tt0,C.prox); h0=tf(Tc0,C.heel_local)
# contact-free supination at standing
f=lambda p: C.gaps3(rot0,p,psi0)['talus_calc']
sup=brentq(f,-8,phi_st)
def solve_psi(rot,phi,guess):
    r=least_squares(lambda v:[(tf(C.world3(rot,phi,v[0])[0],C.prox)-k0)@C.lat*1000],[guess],bounds=([-30],[30]))
    return r.x[0],abs(r.fun[0])
table=[]   # table[k][i] = (psi, mingap, gaps, res)
psi_guess={p:psi0 for p in GRID}
for k in range(KMAX+1):
    rot=rot0+k; row=[]
    for p in GRID:
        psi,res=solve_psi(rot,p,psi_guess[p]); psi_guess[p]=psi
        g=C.gaps3(rot,p,psi); mg=min(g[x] for x in KEYS)
        heel=(tf(C.world3(rot,p,psi)[2],C.heel_local)-h0)[1]*1000
        row.append(dict(phi=float(p),psi=float(psi),min_gap=float(mg),knee_res_mm=float(res),heel_mm=float(heel),
                        shank=shank(C,C.world3(rot,p,psi)[0]),gaps={x:float(g[x]) for x in g}))
    table.append(row)
    print(s,'k',k,'best phi %.0f min gap %.3f'%(GRID[int(np.argmax([r['min_gap'] for r in row]))],max(r['min_gap'] for r in row)),flush=True)
    if max(r['min_gap'] for r in row)<-0.5: break
ok=lambda r: r['min_gap']>=0 and r['knee_res_mm']<0.01
# envelope by DP from the standing phi (nearest grid point)
i0=int(np.argmin(abs(GRID-phi_st)))
reach=[{i0} if ok(table[0][i0]) else set()]
for k in range(1,len(table)):
    nxt={j for j in range(len(GRID)) if ok(table[k][j]) and any(abs(GRID[j]-GRID[i])<=DPHI+1e-9 for i in reach[-1])}
    if not nxt: break
    reach.append(nxt)
kenv=len(reach)-1
best_env=max(reach[-1],key=lambda j:table[kenv][j]['shank'][0])
# greedy max-min rule
path=[i0]
for k in range(1,len(table)):
    cand=[j for j in range(len(GRID)) if abs(GRID[j]-GRID[path[-1]])<=DPHI+1e-9]
    j=max(cand,key=lambda j:table[k][j]['min_gap'])
    if not ok(table[k][j]): break
    path.append(j)
kmm=len(path)-1
out=dict(side=s,phi_standing=phi_st,rot0=float(rot0),psi0=float(psi0),contact_free_supination_deg=float(sup),
    grid=GRID.tolist(),dphi=DPHI,
    envelope=dict(k=kenv,phi=float(GRID[best_env]),row=table[kenv][best_env],reachable_phi_at_limit=[float(GRID[j]) for j in sorted(reach[-1])]),
    maxmin=dict(k=kmm,phi_path=[float(GRID[j]) for j in path],row=table[kmm][path[-1]]),
    heel_invariance_mm=float(max(abs(r['heel_mm']) for row in table for r in row)))
os.makedirs('results',exist_ok=True)
json.dump(out,open(f'results/envelope_{s}.json','w'),indent=1)
print('SUMMARY',s,'sup %.2f | envelope k%d shank %.2f phi %.0f | maxmin k%d shank %.2f | heel invariance %.2e mm'%(sup,kenv,out['envelope']['row']['shank'][0],out['envelope']['phi'],kmm,out['maxmin']['row']['shank'][0],out['heel_invariance_mm']))
