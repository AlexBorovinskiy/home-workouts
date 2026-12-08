import sys,json;import os;sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from stance import *
from scipy.optimize import brentq
def sweep(s,step=1.0,maxd=50,couple=True):
    L=Leg(s); st=solve_standing(L); J=L.J
    f,n=foot_frame({k:tf(L.Tcal,v) for k,v in L.lm.items()})
    up=np.array([0,1.,0]); fwd=unit(f-up*(f@up)); lat=np.cross(fwd,up)
    dist,prox,pc=tibia_axis_local(s)
    tal=surf('talus',s); cal=surf('calcaneus',s); tib=surf('tibia',s); fib=surf('fibula',s)
    def pose(k,phi):
        rot=st['rot']+k
        Rn=rot_about(L.ax,L.c,rot); Rs=rot_about(L.sax,L.spv,phi)
        calc_ref=Rn@Rs@L.A0[3]; tal_ref=Rn@L.A0[2]
        Ttib=L.Tcal@np.linalg.inv(calc_ref)@L.A0[0]
        return tal_ref,calc_ref,Ttib
    k0=tf(pose(0,st['phi'])[2],prox)
    rows=[]; phi=st['phi']
    for k in np.arange(0,maxd+0.01,step):
        if couple and k>0:
            g=lambda p:(tf(pose(k,p)[2],prox)-k0)@lat
            try: phi=brentq(g,-30,25)
            except ValueError: pass
        tal_ref,calc_ref,Ttib=pose(k,phi)
        gt,gf,_=J.gap(tal_ref)
        gc1,_,_=signed_gap(cal,calc_ref,tib,L.A0[0],maskB=J.mt); gc2,_,_=signed_gap(cal,calc_ref,fib,L.A0[1],maskB=J.mf)
        gs1,_,_=signed_gap(cal,calc_ref,tal,tal_ref); gs2,_,_=signed_gap(tal,tal_ref,cal,calc_ref)
        d=tib_dir(s,Ttib); knee=tf(Ttib,prox)
        rows.append(dict(k=float(k),phi=float(phi),clin=float(J.clinical(tal_ref)),
            shank_fwd_deg=float(np.degrees(np.arctan2(d@fwd,d@up))),shank_side_deg=float(np.degrees(np.arctan2(d@lat,d@up))),
            knee_fwd_mm=float((knee-k0)@fwd*1000),knee_lat_mm=float((knee-k0)@lat*1000),knee_up_mm=float((knee-k0)@up*1000),
            gap_tibia=float(gt),gap_fibula=float(gf),gap_calc_leg=float(min(gc1.min(),gc2.min())*1e3),gap_subtalar=float(min(gs1.min(),gs2.min())*1e3)))
    return L,st,rows
if __name__=='__main__':
    res={}
    for s in 'rl':
        L,st,rows=sweep(s)
        res[s]=dict(standing=dict(rot=st['rot'],phi=st['phi'],clin=st['clin'],axial_twist_deg=st['axial_twist_deg'],old_subtalar=L.old_subtalar_twist),rows=rows)
        st_g=rows[0]['gap_subtalar']
        for tol in (0,0.5,1.0):
            ok=lambda r:min(r['gap_tibia'],r['gap_fibula'],r['gap_calc_leg'])>=-tol and r['gap_subtalar']>=min(st_g,0)-tol
            k=0
            while k+1<len(rows) and ok(rows[k+1]): k+=1
            r=rows[k]; res[s][f'limit_tol_{tol}']=r
            print(s,'tol %.1f: +%2.0f° | clin %5.1f | shank fwd %5.1f° side %5.1f° | subtalar %5.1f° | knee fwd %4.0f lat %4.0f mm | gaps t %.2f f %.2f c %.2f st %.2f'%(tol,r['k'],r['clin'],r['shank_fwd_deg'],r['shank_side_deg'],r['phi'],r['knee_fwd_mm'],r['knee_lat_mm'],r['gap_tibia'],r['gap_fibula'],r['gap_calc_leg'],r['gap_subtalar']))
            if k+1<len(rows):
                q=rows[k+1]; print('      next fails: t %.2f f %.2f c %.2f st %.2f'%(q['gap_tibia'],q['gap_fibula'],q['gap_calc_leg'],q['gap_subtalar']))
        print(s,'standing subtalar gap %.2f'%st_g)
    json.dump(res,open('results/planted2.json','w'),default=float,indent=1)
