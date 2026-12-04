import sys,os,json;sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import chain3
from chain3 import *
def run(s,cax):
    chain3.CJ_CHOICE[s]=cax
    C=Chain3(s); rot0=standing_sagittal(C,0.0); rows=sweep3(C,rot0)
    for tol in (0,0.5):
        i=limit(rows,tol,KEYS); r=rows[i]
        print(s,np.round(cax,3),'tol %.1f: +%2.0f° shank fwd %5.1f side %5.1f | STJ %5.1f Chopart %5.1f | knee lat %4.0f heel dy %.1f'%(tol,r['k'],r['shank_fwd'],r['shank_side'],r['phi'],r['psi'],r['knee_lat_mm'],r['heel_dy_mm']))
        if i+1<len(rows): q=rows[i+1]; print('     next',{k:round(q[k],2) for k in KEYS},'phi %.1f psi %.1f'%(q['phi'],q['psi']))
    return rows
if __name__=='__main__':
    from stance import Leg
    s=sys.argv[1]; L=Leg(s); C0=Chain3(s)
    heel=tf(C0.A0[3],L.lm['heel']); ax=unit(C0.sc-heel)
    rows=run(s,ax.tolist())
    json.dump(rows,open(f'results/chain3b_{s}.json','w'))
