import sys,os,json;sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from final import *
from clinical import tibia_axis_local
def run(s):
    J,ax,c,R,rms=build(s)
    dist,prox,pc=tibia_axis_local(s); t=unit(tf(J.A0[0],prox)-tf(J.A0[0],dist))
    post=unit(np.cross(t,ax)); 
    if post[0]>0: post=-post    # posterior = -X-ish
    off=-J.clinical(J.A0[2]); st=atlas['standing']['ankleDeg'][s]
    res={}
    for mm_per10 in (-1.0,-0.5,0.5):
        lim=None
        for d in np.arange(0,70.1,1.0):
            beyond=max(0,d-(off-10))   # glide starts at clinical -10 (standing)
            M=rot_about(ax,c,d); M[:3,3]+=post*(mm_per10*beyond/10)/1000
            T=M@J.A0[2]; gt,gf,_=J.gap(T)
            if min(gt,gf)<0: lim=J.clinical(rot_about(ax,c,d-1)@J.A0[2]); break
        # posterior side check at standing-30 (PF) unchanged since glide only beyond standing
        res[mm_per10]=lim
        print(s,'glide %.1f mm/10deg -> DF limit clin %.1f'%(mm_per10,lim if lim is not None else 99),flush=True)
    return res
if __name__=='__main__':
    out={s:run(s) for s in 'rl'}
    json.dump(out,open('results/glide.json','w'))
