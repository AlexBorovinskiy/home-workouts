import sys,os,json;sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from tcn_search import *
from stj_frame import *
def pron_sign(J,ax,c,lm):
    def nf(M):
        w={k:tf(M,v) for k,v in lm.items()}; return foot_frame(w)
    f0,n0=nf(J.C); f1,n1=nf(rot_about(ax,c,3)@J.C)
    med=np.cross([0,1.,0],f0) if J.s=='r' else np.cross(f0,[0,1.,0]); med=unit(med)
    # pronation: dorsum normal tilts medially (sole faces laterally) and forefoot abducts (yaw lateral)
    ev=(n1-n0)@med; ab=-(f1-f0)@med
    return (1 if ev>0 else -1), ev, ab
if __name__=='__main__':
    s=sys.argv[1]; J=TCN(s); R=json.load(open(f'results/tcn_search_{s}.json'))
    L=Leg(s); st=solve_standing(L)
    cands=[r for r in R['results'] if r['range']>=24]
    out=[]
    for r in cands:
        ax=np.array(r['axis']); sg,ev,ab=pron_sign(J,ax,J.hc,L.lm)
        pr=r['hi'] if sg>0 else -r['lo']; sup=-r['lo'] if sg>0 else r['hi']
        if pr<18: continue
        seats=[max(map(abs,J.seat(rot_about(ax,J.hc,sg*a)))) for a in (6,12,18)]
        incl,dev=orient(L,st,ax)
        out.append(dict(axis=(ax*sg).tolist(),pronation=float(pr),supination=float(sup),seat_mm=float(max(seats)),incl=float(incl),dev=float(dev),couple=float(ab/ev) if ev else None))
    out.sort(key=lambda r:(r['seat_mm'],-r['pronation']))
    json.dump(out,open(f'results/tcn_select_{s}.json','w'),indent=1)
    for r in out[:10]: print(s,np.round(r['axis'],3),'pron %.0f sup %.0f seat %.2f incl %.1f dev %.1f'%(r['pronation'],r['supination'],r['seat_mm'],r['incl'],r['dev']))
