import sys,json;import os;sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from family import *
from clinical import S
from scipy.spatial.transform import Rotation as Rot
CHOICE={'r':(9,3),'l':(-3,0)}
def build(s):
    J=Faster(s); P,N,up=trochlea_points(s,J.A0)
    ax0,c0,R0,rms0=fit_cylinder(P,np.array(atlas['sides'][s]['axes']['ankle']['axis']))
    a,t,b=basis(ax0); yaw,tilt=CHOICE[s]
    ax=unit(a+np.tan(np.radians(yaw))*t+np.tan(np.radians(tilt))*b); c,R,rms=circle_centre(P,ax)
    sg=1 if J.clinical(J.pose(ax,c,5))>J.clinical(J.pose(ax,c,0)) else -1
    return J,ax*sg,c,R,rms   # positive rotation = dorsiflexion
if __name__=='__main__':
    out={}
    for s in 'rl':
        J,ax,c,R,rms=build(s)
        # calcaneus with standing subtalar relation
        Ttal=axial_mat(f'TALUS_{S[s]}.stl'); Tcal=axial_mat(f'CALCANEUS_{S[s]}.stl'); talcal=np.linalg.inv(Ttal)@Tcal
        cal=surf('calcaneus',s)
        tib=surf('tibia',s); fib=surf('fibula',s)
        off=-J.clinical(J.A0[2])
        rows=[]
        for d in np.arange(-60,60.1,1.0):
            M=J.pose(ax,c,d); gt,gf,_=J.gap(M)
            Mc=M@talcal
            gc1,_,_=signed_gap(cal,Mc,tib,J.A0[0],maskB=J.mt); gc2,_,_=signed_gap(cal,Mc,fib,J.A0[1],maskB=J.mf)
            rows.append(dict(rot=d,clin=J.clinical(M),tibia=gt,fibula=gf,calc_tibia=gc1.min()*1e3,calc_fibula=gc2.min()*1e3))
        # old standing vs new path at same clinical angle
        st=atlas['standing']['ankleDeg'][s]; Ast=atlas_frame(s,'ankle',st)
        old_rel=np.linalg.inv(Ast[0])@Ast[2]; old_tal=J.A0[0]@old_rel
        target=J.clinical(old_tal)
        ds=np.linspace(0,60,6001); cl=[J.clinical(J.pose(ax,c,d)) for d in ds[::50]]
        dd=np.interp(target,cl,ds[::50])
        Mn=J.pose(ax,c,dd)
        dR=Rot.from_matrix(Mn[:3,:3]@old_tal[:3,:3].T).magnitude()*180/np.pi
        dT=np.linalg.norm(tf(Mn,J.talV).mean(0)-tf(old_tal,J.talV).mean(0))*1000
        out[s]=dict(axis=ax.tolist(),centre=c.tolist(),radius_mm=R*1000,fit_rms_mm=rms*1000,choice=CHOICE[s],
                    donor_zero_clinical=-off,rows=rows,standing_clinical=target,standing_rot_on_new_path=dd,
                    standing_difference_deg=dR,standing_difference_talus_centroid_mm=dT,
                    rig_axis=atlas['sides'][s]['axes']['ankle']['axis'],rig_pivot=atlas['sides'][s]['axes']['ankle']['pivotM'],
                    angle_new_vs_rig_deg=float(np.degrees(np.arccos(abs(ax@unit(np.array(atlas['sides'][s]['axes']['ankle']['axis'])))))))
        print(s,'axis',np.round(ax,4),'R %.1f rms %.2f'%(R*1000,rms*1000),'vs rig %.1f deg'%out[s]['angle_new_vs_rig_deg'],
              'standing clin %.2f -> rot %.2f; old vs new talus %.2f deg %.2f mm'%(target,dd,dR,dT))
        for tol in (0,0.5,1.0):
            okr=[r for r in rows if min(r['tibia'],r['fibula'],r['calc_tibia'],r['calc_fibula'])>=-tol]
            # contiguous around 0
            rs=sorted(rows,key=lambda r:r['rot']); i0=[k for k,r in enumerate(rs) if r['rot']==0][0]
            good=lambda r:min(r['tibia'],r['fibula'],r['calc_tibia'],r['calc_fibula'])>=-tol
            hi=i0
            while hi+1<len(rs) and good(rs[hi+1]): hi+=1
            lo=i0
            while lo-1>=0 and good(rs[lo-1]): lo-=1
            out[s][f'range_tol_{tol}']=[rs[lo]['clin'],rs[hi]['clin']]
            print('   tol %.1f mm clinical range %.1f .. %.1f'%(tol,rs[lo]['clin'],rs[hi]['clin']))
    json.dump(out,open('results/final.json','w'),default=float,indent=1)
