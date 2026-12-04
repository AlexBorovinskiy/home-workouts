import sys,json;import os;sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from stance import *
def planted_sweep(s,step=1.0,maxd=45):
    L=Leg(s); st=solve_standing(L); J=L.J
    phi=st['phi']; Rs=rot_about(L.sax,L.spv,phi)
    cal=surf('calcaneus',s)
    f,n=foot_frame({k:tf(L.Tcal,v) for k,v in L.lm.items()})
    up=np.array([0,1.,0]); fwd=unit(f-up*(f@up)); lat=np.cross(fwd,up)  # lat: to foot's right
    dist,prox,pc=tibia_axis_local(s)
    rows=[]
    for k in np.arange(0,maxd+0.01,step):
        rot=st['rot']+k
        calc_ref=rot_about(L.ax,L.c,rot)@Rs@L.A0[3]; tal_ref=rot_about(L.ax,L.c,rot)@L.A0[2]
        Wn=L.Tcal@np.linalg.inv(calc_ref)   # reference->world
        Ttib=Wn@L.A0[0]
        gt,gf,_=J.gap(tal_ref)
        gc1,_,_=signed_gap(cal,Rs@L.A0[3] if False else calc_ref,surf('tibia',s),L.A0[0],maskB=J.mt)
        gc2,_,_=signed_gap(cal,calc_ref,surf('fibula',s),L.A0[1],maskB=J.mf)
        d=tib_dir(s,Ttib); knee=tf(Ttib,prox)
        rows.append(dict(k=float(k),rot=float(rot),clin=float(J.clinical(tal_ref)),
            shank_fwd_deg=float(np.degrees(np.arctan2(d@fwd,d@up))),shank_side_deg=float(np.degrees(np.arctan2(d@lat,d@up))),
            knee=knee.tolist(),gap_tibia=float(gt),gap_fibula=float(gf),gap_calc=float(min(gc1.min(),gc2.min())*1e3)))
    return L,st,rows
if __name__=='__main__':
    res={}
    for s in 'rl':
        L,st,rows=planted_sweep(s)
        k0=np.array(rows[0]['knee'])
        for r in rows:
            r['knee_shift_mm']=((np.array(r['knee'])-k0)*1000).tolist()
        res[s]=dict(standing=dict(rot=st['rot'],phi=st['phi'],clin=st['clin'],axial_twist_deg=st['axial_twist_deg'],old_subtalar=L.old_subtalar_twist),rows=rows)
        for tol in (0,0.5,1.0):
            k=0
            while k+1<len(rows) and min(rows[k+1]['gap_tibia'],rows[k+1]['gap_fibula'],rows[k+1]['gap_calc'])>=-tol: k+=1
            r=rows[k]
            res[s][f'limit_tol_{tol}']=r
            print(s,'tol %.1f: +%.0f deg from standing, clin %.1f, shank fwd %.1f deg, side %.1f deg, knee shift (x,y,z) mm %s'%(tol,r['k'],r['clin'],r['shank_fwd_deg'],r['shank_side_deg'],np.round(r['knee_shift_mm'],0)))
        print(s,'standing shank fwd %.1f side %.1f'%(rows[0]['shank_fwd_deg'],rows[0]['shank_side_deg']))
    json.dump(res,open('results/planted.json','w'),default=float,indent=1)
