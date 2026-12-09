"""Independent cross-check of ENGINE-01C (nord/engine-01c-calf c7e0261 on 7213e68) against the stored v2 calf raise (86a8e46):
per-link matrix difference, S.M.S mirror, and floor geometry with the ACTUAL meshes (MT, toes, calcaneus) on the core output.
Run from the v2 worktree experiments dir after: node motion-core/solve.mjs --calf-v2 <src> <fixture> {5,10} /tmp/core-calf-{5,10}"""
import json,os,sys,numpy as np
sys.path.insert(0,'analysis'); os.environ.setdefault('ANKLE_DATA','data_sym')
from squat_sym import mesh
ctrl=json.load(open('results/calf_raise_v2.json'))['rows']
S=np.diag([1.,1.,-1.,1.]); mat=lambda v:np.array(v,float).reshape(4,4).T
FOOT='data_sym/foot/'; ld=lambda n:np.load(FOOT+n+'_r.npy').astype(float).reshape(-1,3)[::7]
FB=['navicular','cuboid','medial_cuneiform','intermediate_cuneiform','lateral_cuneiform']+['metatarsal_%d'%i for i in range(1,6)]
for tag in ('5','10'):
    W=json.load(open('/tmp/core-calf-%s/world-samples.json'%tag)); L=W['links']; fr=W['frames']
    dmax=0; mir=0; minfoot=[]; 
    fl0=None
    for i,f in enumerate(fr):
        M={l:mat(m) for l,m in zip(L,f['matrices'])}
        if tag=='5':
            for l in L:
                side,b=l.split('/'); c=ctrl[i]['bones_'+side][b]; dmax=max(dmax,np.abs(M[l]-mat(c)).max())
        for l in L:
            side,b=l.split('/')
            if side=='right': mir=max(mir,np.abs(S@M[l]@S-M['left/'+b]).max())
        # floor geometry with actual meshes: MT (forefoot matrix) and toes (toe_i matrix)
        Mf=M['right/forefoot']; y_mt=min((ld(n)@Mf[:3,:3].T+Mf[:3,3])[:,1].min() for n in FB if n.startswith('meta'))
        y_toe=min((ld('phalange_foot_%d'%k)@M['right/toe_%d'%k][:3,:3].T+M['right/toe_%d'%k][:3,3])[:,1].min() for k in range(1,6))
        Mc=M['right/calcaneus']; y_heel=(mesh('calcaneus','r').reshape(-1,3)[::20]@Mc[:3,:3].T+Mc[:3,3])[:,1].min()
        if fl0 is None: fl0=min(y_mt,y_toe)
        minfoot.append(((y_mt-fl0)*1000,(y_toe-fl0)*1000,(y_heel-fl0)*1000))
    a=np.array(minfoot)
    print('COM %s mm: frames %d | max |core - stored v2| %s | left mirror %.2e | min MT %.2f toe %.2f mm over cycle | heel rise peak %.1f mm'%(tag,len(fr),('%.2e'%dmax) if tag=='5' else 'n/a',mir,a[:,0].min(),a[:,1].min(),a[:,2].max()-a[0,2]))
