"""At the bottom only: are the observed SOL/FHL crossing lines exposed in the three checked views?"""
from collections import Counter
import json
import sys
import numpy as np

from interface import SOL,FHL,sha,mm,private,require,put,canonical,receipt
from verify_buffers import Audit
from measure_player import area
from inclusive import Q,normal,distances,cross,grid
from exposure import ATTRIBUTION_MM,projection,kernel,fronts

VIEWS={"lateral":[0,0,1],"back":[-1,0,0],"join":[-.64,.09,1.]}
DEEP={SOL,FHL,"flexor_digitorum_longus","tibialis_post","popliteus"}


def cut(t,d,axis):
    points=[]
    for i in range(3):
        j=(i+1)%3
        if not d[i]:
            points.append(tuple(Q(v) for v in t[i]))
        elif d[i]*d[j]<0:
            points.append(tuple(Q(d[i]*b-d[j]*a,d[i]-d[j]) for a,b in zip(t[i],t[j])))
    return sorted(points,key=lambda x:x[axis])


def samples(a,b,pairs):
    step,(va,vb)=grid(a.V,b.V)
    result=[]
    for i,j,kind,length,proper in pairs:
        require(kind=="segment" and proper,"unclassified line")
        x,y=[va[k] for k in a.F[i]],[vb[k] for k in b.F[j]]
        u,v=normal(x),normal(y)
        axis=int(np.argmax(list(map(abs,cross(u,v)))))
        p=cut(x,distances(x,y[0],v),axis)
        q=cut(y,distances(y,x[0],u),axis)
        first=max(p[0],q[0],key=lambda x:x[axis])
        last=min(p[-1],q[-1],key=lambda x:x[axis])
        require(first[axis]<last[axis],"line length")
        for w in (1,2,3):
            result.append([float(((4-w)*l+w*h)*250/step) for l,h in zip(first,last)])
    return np.asarray(result)


def observe(so,models,points):
    out={}
    names=list(models)
    end=np.cumsum([len(x.F) for x in models.values()])
    for label,eye in VIEWS.items():
        basis=projection(eye)
        tris=np.vstack([(mm(x)@basis)[x.F] for x in models.values()])
        p=points@basis
        z,idx=fronts(so,p,tris)
        difference=z-p[:,2]
        known=np.isfinite(z)&(difference>=-ATTRIBUTION_MM)
        blocked=known&(difference>ATTRIBUTION_MM)
        tags=Counter(names[q] for q in np.searchsorted(end,idx[blocked],side="right"))
        out[label]=dict(samples=len(points),exposed=int((known&~blocked).sum()),
                        unknown=int((~known).sum()),obscured=dict(tags))
    return out


def evaluate(digest):
    a=Audit(digest,False)
    n=next(i for i,s in enumerate(a.seq) if s.id=="k154")
    p,c,after,other,binding,locks=a.frame(n)
    scene=a.scene(p,other)
    evidence=json.loads(receipt(area(digest),n).read_bytes())
    require(binding==evidence["identity"]["record"],"wrong lower pose")
    item=evidence["observation"]["other"]["hits"][FHL+"/"+SOL+"/both"]
    points=samples(c[SOL],other[FHL],item["pairs"])
    sets={"deep":{**{k:scene[k] for k in a.bones},**{k:other[k] for k in sorted(DEEP-{SOL})},SOL:c[SOL]},
          "all-C":{**scene,**c},"all-v53":{**scene,**after}}
    require(list(map(len,sets.values()))==[26,34,34],"visibility context")
    with kernel() as so:
        info={k:observe(so,models,points) for k,models in sets.items()}
    print("k154",info)
    print("ray evidence",put(private()/("occlusion-"+digest[:12]+".json"),
          canonical(dict(sha=digest,control=binding,views=VIEWS,observation=info))))


if __name__=="__main__":
    evaluate(sys.argv[1])
