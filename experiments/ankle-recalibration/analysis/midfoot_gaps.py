import sys,os,json;sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from fast import *
from stj_refine import STJ
from sweep import rot_about
FORE=['navicular','cuboid','medial_cuneiform','intermediate_cuneiform','lateral_cuneiform','metatarsal_1','metatarsal_2','metatarsal_3','metatarsal_4','metatarsal_5']
class Pair:
    """signed gap between two meshes; A moves by Ma, B by Mb (local->world)."""
    def __init__(s_,a,sa,b,sb,radius=0.012,Ma0=None,Mb0=None):
        A=surf(a,sa); B=surf(b,sb)
        s_.AV,s_.AN=A[0],A[1]; s_.BV,s_.BN=B[0],B[1]
        s_.AT=cKDTree(s_.AV); s_.BT=cKDTree(s_.BV)
        if Ma0 is not None:
            wa=tf(Ma0,s_.AV); wb=tf(Mb0,s_.BV)
            s_.ka=cKDTree(wb).query(wa)[0]<radius; s_.kb=cKDTree(wa).query(wb)[0]<radius
        else: s_.ka=np.ones(len(s_.AV),bool); s_.kb=np.ones(len(s_.BV),bool)
    def gap(s_,Ma,Mb):
        q=tf(np.linalg.inv(Mb)@Ma,s_.AV[s_.ka]); d,i=s_.BT.query(q); sd=np.einsum('ij,ij->i',q-s_.BV[i],s_.BN[i]); g1=np.where(sd<0,-d,d)
        q=tf(np.linalg.inv(Ma)@Mb,s_.BV[s_.kb]); d,i=s_.AT.query(q); sd=np.einsum('ij,ij->i',q-s_.AV[i],s_.AN[i]); g2=np.where(sd<0,-d,d)
        return min(g1.min() if len(g1) else 9,g2.min() if len(g2) else 9)*1000
if __name__=='__main__':
    for s in 'rl':
        A0=atlas_frame(s,'ankle',0); T=A0[2]; C=A0[3]
        pairs={'talus-navicular':('talus','navicular'),'calcaneus-cuboid':('calcaneus','cuboid'),'calcaneus-navicular':('calcaneus','navicular'),'talus-cuboid':('talus','cuboid')}
        out={}
        for k,(a,b) in pairs.items():
            Ma=T if a=='talus' else C
            P=Pair(a,s,b,s,Ma0=Ma,Mb0=C); out[k]=P.gap(Ma,C)
        print(s,'donor-zero min gaps mm',{k:round(v,2) for k,v in out.items()})
