import sys;import os;sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from sweep import *
from scipy.spatial import cKDTree
class Fast(Joint):
    def __init__(s_,s):
        super().__init__(s)
        A=s_.A0; tib=surf('tibia',s); fib=surf('fibula',s); tal=surf('talus',s)
        s_.tw=tf(A[0],tib[0][s_.mt]); s_.tn=tib[1][s_.mt]@A[0][:3,:3].T
        s_.fw=tf(A[1],fib[0][s_.mf]); s_.fn=fib[1][s_.mf]@A[1][:3,:3].T
        s_.tT=cKDTree(s_.tw); s_.fT=cKDTree(s_.fw)
        s_.talV,s_.talN=tal[0],tal[1]; s_.talT=cKDTree(tal[0])
    def _g(s_,pts,tree,P,N):
        d,i=tree.query(pts); sd=np.einsum('ij,ij->i',pts-P[i],N[i]); return np.where(sd<0,-d,d)
    def gaps_detail(s_,Mtal):
        tw=tf(Mtal,s_.talV)
        g1=s_._g(tw,s_.tT,s_.tw,s_.tn); g3=s_._g(tw,s_.fT,s_.fw,s_.fn)
        inv=np.linalg.inv(Mtal)
        g2=s_._g(tf(inv,s_.tw),s_.talT,s_.talV,s_.talN); g4=s_._g(tf(inv,s_.fw),s_.talT,s_.talV,s_.talN)
        return g1,g2,g3,g4,tw
    def gap(s_,Mtal):
        g1,g2,g3,g4,tw=s_.gaps_detail(Mtal)
        return min(g1.min(),g2.min())*1e3, min(g3.min(),g4.min())*1e3, None

class Faster(Fast):
    def __init__(s_,s,radius=0.015):
        super().__init__(s)
        tw=tf(s_.A0[2],s_.talV)
        near=(s_.tT.query(tw)[0]<radius)|(s_.fT.query(tw)[0]<radius)
        s_.talVn=s_.talV[near]
        talw=cKDTree(tw)
        kt=talw.query(s_.tw)[0]<radius; kf=talw.query(s_.fw)[0]<radius
        s_.tw2,s_.tn2=s_.tw[kt],s_.tn[kt]; s_.fw2,s_.fn2=s_.fw[kf],s_.fn[kf]
    def gaps_detail(s_,Mtal):
        tw=tf(Mtal,s_.talVn)
        g1=s_._g(tw,s_.tT,s_.tw,s_.tn); g3=s_._g(tw,s_.fT,s_.fw,s_.fn)
        inv=np.linalg.inv(Mtal)
        g2=s_._g(tf(inv,s_.tw2),s_.talT,s_.talV,s_.talN); g4=s_._g(tf(inv,s_.fw2),s_.talT,s_.talV,s_.talN)
        return g1,g2,g3,g4,tw
