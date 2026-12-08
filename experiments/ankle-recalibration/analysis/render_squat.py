"""Figure for v4: knee flexion, pelvis drop and midtarsal twist vs shank inclination (symmetric model)."""
import json,os
import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
ROOT=os.path.join(os.path.dirname(os.path.abspath(__file__)),'..')
d=json.load(open(os.path.join(ROOT,'results/squat_sym.json'))); H0=d['reference']['H0']; SH0=d['reference']['SH0']
fig,ax=plt.subplots(1,3,figsize=(13,4))
for (name,v),c in zip(d['variants'].items(),['#2a6f97','#c05621']):
    R=v['rows']; L=v['limit_index']
    sh=[r['shank'][0] for r in R]
    for a,y,lab in [(ax[0],[-r['knee'] for r in R],'knee flexion, deg'),(ax[1],[(H0[1]-r['hip'][1])*1000 for r in R],'pelvis drop, mm'),(ax[2],[r['cj'] for r in R],'midtarsal twist, deg')]:
        a.plot(sh,y,color=c,label=name); a.plot(sh[L],y[L],'o',color=c); a.set_ylabel(lab); a.set_xlabel('shank inclination from vertical (foot sagittal), deg')
for a in ax: a.axvspan(35.5,37.2,color='#999',alpha=0.15); a.grid(alpha=.3)
ax[0].text(35.6,5,'trainer target\n(marker proxy)',fontsize=8)
ax[2].axhline(25,ls=':',color='k'); ax[0].legend(); fig.suptitle('Symmetric model, bilateral heels-down squat: dot = first bone contact (ankle)')
fig.tight_layout(); fig.savefig(os.path.join(ROOT,'figures/squat-sym.png'),dpi=110)
