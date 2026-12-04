import sys,os;sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault('ANKLE_DATA',os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','data_sym'))
import squat_sym as Q
from squat_sym import *
C,rot0,psi0=setup()
heel0=tf(C.L.Tcal,C.heel_local)[1]
x0=[5.99,9.38,-0.95,0]
s0=state2(C,21.30,*x0); lat0=(s0['K']-tf(s0['Tc'],C.heel_local))@C.lat
Q.SH0=shank(C,s0['Tt'])[0]; cx0=com_x(C,s0,21.30,5.99,9.38,0.0)
out={}
for name,kw in [('foot_neutral',dict(wlat=0.05,wphi=1.0)),('knee_tracking',dict(wlat=0.2,wphi=0.3))]:
    rows=Q.sweep_squat3(C,np.arange(21.3,56,1.0),heel0,lat0,H0[2],x0,cx0,**kw)
    lim=limit([r['gaps'] for r in rows]); out[name]=dict(rows=rows,limit_index=lim,weights=kw)
    r=rows[lim]
    print(name,'LIMIT clin%.1f shank%.1f knee%.1f hipY%.0fmm stj%.1f cj%.1f tibrot%.1f kneelat%.1fmm res%.2f'%(r['clin'],r['shank'][0],r['knee'],(r['hip'][1]-H0[1])*1000,r['stj'],r['cj'],r['tibrot'],r['kneelat'],r['res']))
    for i,r in enumerate(rows):
        if i%4==0: print('   clin%.1f shank%.1f knee%.1f hipY%.0f stj%.1f cj%.1f u%.1f lat%.1f res%.2f'%(r['clin'],r['shank'][0],r['knee'],(r['hip'][1]-H0[1])*1000,r['stj'],r['cj'],r['tibrot'],r['kneelat'],r['res']),{a:round(b,1) for a,b in r['gaps'].items() if a in('tibia','fibula','talus_calc','talus_nav')})
ref=dict(H0=H0.tolist(),standing_x=x0,SH0=Q.SH0,comx0=cx0,
  standing_check=dict(zip(['talocrural','stj','cj','knee'],[float(v) for v in solve_leg(C,H0,[rot0,6,psi0,2],heel0)[0]])))
json.dump(dict(reference=ref,variants=out),open('results/squat_sym.json','w'),indent=1)
