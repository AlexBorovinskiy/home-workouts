from common import *
P=json.load(open(D+'plantar.json'))
S={'r':'RIGHT','l':'LEFT'}
def unit(v): return v/np.linalg.norm(v)
def tibia_axis_local(s):
    p=mesh('tibia',s); y=p[:,1]; lo,hi=y.min(),y.max(); L=hi-lo
    prox=p[y>hi-0.03].mean(0); dist=p[(y<lo+0.03)].mean(0)
    mid=p[(y>lo+0.2*L)&(y<hi-0.2*L)]; c=mid-mid.mean(0); w,v=np.linalg.eigh(c.T@c); pc=v[:,-1]
    pc=pc if pc@(prox-dist)>0 else -pc
    return dist,prox,pc
def landmarks_world(s,frame=0):
    out={}
    for r in P['regions']:
        if r['side']!=s: continue
        m=axial_mat(r['meshFile'],frame)
        out[r['region']]=tf(m,np.array(r['centerLocalM']))
    return out
def clinical(s,Ttib,lm,floor_n=np.array([0,1.,0])):
    dist,prox,pc=tibia_axis_local(s)
    mech=unit(tf(Ttib,prox)-tf(Ttib,dist)); diaph=unit(Ttib[:3,:3]@pc)
    heel=lm['heel']; fore=(lm['mt1']+lm['mt5'])/2
    f=unit(fore-heel); n=unit(np.cross(lm['mt5']-heel,lm['mt1']-heel))
    if n[1]<0: n=-n
    f=unit(f-n*(f@n))
    res={}
    for nm,t in [('mech',mech),('diaph',diaph)]:
        # angle in foot sagittal plane: t projected on (n,f)
        res[nm]=np.degrees(np.arctan2(t@f,t@n))
        res[nm+'_vs_vertical_sag']=np.degrees(np.arctan2(t[0],t[1]))
    res['foot_pitch_deg']=np.degrees(np.arcsin(unit(fore-heel)[1]))
    res['foot_yaw_deg']=np.degrees(np.arctan2(f[2],f[0]))
    return res
if __name__=='__main__':
    for s in 'rl':
        T=axial_mat(f'TIBIA_{S[s]}.stl'); Ttal=axial_mat(f'TALUS_{S[s]}.stl')
        lm=landmarks_world(s)
        st=atlas['standing']['ankleDeg'][s]
        lo,hi=atlas['sides'][s]['motions']['ankle']['range']
        print(f'side {s}: standing rig angle {st}, range {lo}..{hi}')
        for name,a in [('donor-zero',0),('standing',st),('limit',hi),('min',lo)]:
            A=atlas_frame(s,'ankle',a); rel=np.linalg.inv(A[0])@A[2]   # talus in tibia
            Ttib=Ttal@np.linalg.inv(rel)
            c=clinical(s,Ttib,lm)
            print(f'  {name:11s} rig {a:6.2f}  DF(mech) {c["mech"]:6.2f}  DF(diaph) {c["diaph"]:6.2f}  shank vs vertical {c["mech_vs_vertical_sag"]:6.2f}')
        print('  foot pitch heel->MT',round(c['foot_pitch_deg'],2),'yaw',round(c['foot_yaw_deg'],2))
        print('  landmarks y',{k:round(v[1],4) for k,v in lm.items()})
