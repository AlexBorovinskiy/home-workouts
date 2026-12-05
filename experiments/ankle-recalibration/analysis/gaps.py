import sys;import os;sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from geom import *
def pair_gap(s,Mtib,Mfib,Mtal):
    tib=surf('tibia',s); fib=surf('fibula',s); tal=surf('talus',s)
    mt=tib[0][:,1]<-0.33; mf=fib[0][:,1]<-0.33
    g1,w1,_=signed_gap(tal,Mtal,tib,Mtib,maskB=mt)
    g2,_,_=signed_gap(tib,Mtib,tal,Mtal,maskA=mt)
    g3,_,_=signed_gap(tal,Mtal,fib,Mfib,maskB=mf)
    g4,_,_=signed_gap(fib,Mfib,tal,Mtal,maskA=mf)
    return dict(tibia=min(g1.min(),g2.min())*1000, fibula=min(g3.min(),g4.min())*1000,
                argmin_talus_world=w1[g1.argmin()])
