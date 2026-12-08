import sys,os,json;sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from final import *
from midfoot_gaps import Pair
def run(s,max_mm):
    J,ax,c,R,rms=build(s)
    lat_dir=ax if (ax[2]>0)==(s=='r') else -ax      # along axis toward lateral (+Z for right, -Z for left)
    tf_=Pair('tibia',s,'fibula',s,Ma0=J.A0[0],Mb0=J.A0[1])
    tib=surf('tibia',s); fib=surf('fibula',s); tal=surf('talus',s)
    off=-J.clinical(J.A0[2]); d_st=off-10
    g_tf0=tf_.gap(J.A0[0],J.A0[1])
    out=[]
    for d in np.arange(0,70.1,1.0):
        beyond=max(0.0,d-d_st)
        sh=min(max_mm,max_mm*beyond/25.0)/1000     # linear to max over 25 deg beyond standing
        Mt=rot_about(ax,c,d); Mt[:3,3]+=lat_dir*sh; Tt=Mt@J.A0[2]
        Mf=J.A0[1].copy(); Mf[:3,3]+=lat_dir*sh
        gt,_,_=signed_gap(tal,Tt,tib,J.A0[0],maskB=J.mt); gt2,_,_=signed_gap(tib,J.A0[0],tal,Tt,maskA=J.mt)
        gf,_,_=signed_gap(tal,Tt,fib,Mf,maskB=J.mf); gf2,_,_=signed_gap(fib,Mf,tal,Tt,maskA=J.mf)
        out.append(dict(rot=float(d),clin=float(J.clinical(Tt)),shift_mm=sh*1000,tibia=float(min(gt.min(),gt2.min())*1000),fibula=float(min(gf.min(),gf2.min())*1000),tib_fib=float(tf_.gap(J.A0[0],Mf))))
    i=[k for k,r in enumerate(out) if r['rot']==0][0]
    while i+1<len(out) and min(out[i+1]['tibia'],out[i+1]['fibula'])>=0: i+=1
    return out,i,g_tf0
if __name__=='__main__':
    res={}
    for s in 'rl':
        for m in (0.0,0.5,1.0):
            out,i,g0=run(s,m); r=out[i]
            print(s,'max shift %.1f mm: DF limit clin %.1f (shift %.2f mm) tib-fib gap %.2f (donor %.2f)'%(m,r['clin'],r['shift_mm'],r['tib_fib'],g0),flush=True)
            res[f'{s}_{m}']=dict(rows=out,limit=i)
    json.dump(res,open('results/mortise.json','w'))
