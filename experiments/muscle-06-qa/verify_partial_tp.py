"""Synthetic checks for the seven-band fixture, revision 40a68e5575. No donor files.
Compare raw region checks with checks scoped to bands that were built.
The latter return no total if any pair could not be checked.
From experiments/muscle-06 use PYTHONPATH=. python3 path/to/verify_partial_tp.py.
"""
import json
from hashlib import sha256
from pathlib import Path
import ql_param as Q
import ql_sensitivity as S
from test_ql import synth_binding, synth_patches

class First:
    def __init__(self):
        self.b = synth_binding()
        self.local = self.b.local
    def position(self, slot, p):
        return self.b.position(slot,p)[:1]

def fixture(b, side, case, level='L3', region='lower'):
    # Keep one and only one remote end missing in the negative control.
    p = synth_patches(side,b)
    key = level,region,side
    joint = next(row for row in Q.ql_bands(Q.load_lead(),side) if key[:2] in (row[1:3],row[3:5]))
    sub = key+(joint[0],)
    other = level,('lower' if region=='upper' else 'upper'),side
    p[sub] = p[key].copy()
    if case=='parents':
        p[key] = p[other].copy()
    else:
        p[sub] = p[other].copy()
    if case in ('no_remote','rejected'):
        remote = joint[3:5] if key[:2]==joint[1:3] else joint[1:3]
        if case=='no_remote':
            for n,a,u,c,v in Q.ql_bands(Q.load_lead(),side):
                if n!=joint[0] and remote in ((a,u),(c,v)):
                    p[remote+(n,)] = p[remote].copy()
            del p[remote]
        else:
            p[remote+(joint[0],)] = p[remote][::-1].copy()
    if case=='missing_MLF': del p[level,'MLF',side]
    return p,key,sub,other

def built_pairs(p, side, builds, faces=None, tol=.002):
    """Diagnostic for the pinned seven-band layout. The mask provider must
    independently verify that both indices belong to the same ordered mesh.
    Do not mask an absent effective pair with its available parent.
    """
    from itertools import combinations
    from numbers import Integral
    from math import isfinite
    if side not in ('R','L') or not isfinite(tol) or tol<0:
        raise ValueError('bad side or tolerance')
    d = Q.load_lead()
    regions = {r['level']:r['separate'] for r in d['QL']['neighbors'] if r['side']==side}
    if set(regions)!={'L2','L3','L4'} or any(len(v)!=4 for v in regions.values()):
        raise ValueError('unexpected neighborhood layout')
    owners={}
    for name,a,u,c,v in Q.ql_bands(d,side):
        ends=Q.band_ends(name,a,u,c,v,side,p) if name in builds else None
        for index,(bone,region) in enumerate(((a,u),(c,v))):
            if bone not in regions: continue
            if (bone,region) in owners: raise ValueError('ambiguous owner')
            owners[bone,region]=ends[index] if ends else None
    if set(owners)!={(l,r) for l in regions for r in ('upper','lower')}:
        raise ValueError('unexpected band endpoints')
    def key(level,reg):
        return owners.get((level,reg),Q.patch_key(level,reg,side))
    def valid(ids):
        return (isinstance(ids,(set,frozenset)) and bool(ids)
                and all(isinstance(i,Integral) and not isinstance(i,bool) and i>=0 for i in ids))
    known=[]; unknown=[]; touches=[]
    for level,regs in regions.items():
        for r,s in combinations(regs,2):
            pair=(level,r,s)
            i,j=key(level,r),key(level,s)
            if i is None or j is None or i not in p or j not in p:
                unknown.append(pair)
            elif faces is not None:
                fi,fj=faces.get(i),faces.get(j)
                if not valid(fi) or not valid(fj): unknown.append(pair)
                elif fi & fj: known.append(pair)
            else:
                distance,kind=Q.GC.polyline_separation(p[i],p[j],tol)
                if not isfinite(distance): unknown.append(pair)
                elif kind=='interior_cross': known.append(pair)
                elif kind=='boundary_touch': touches.append(pair)
    return dict(known=known,unknown=unknown,notes=touches,total=None if unknown else len(known))

def evaluate(b,side,case,level='L3',region='lower'):
    p,key,sub,other=fixture(b,side,case,level,region)
    builds,missing,invalid=Q.build_ql(b,p,side)
    assert (len(builds),len(missing),len(invalid))==(
        (6,1,0) if case=='no_remote' else (6,0,1) if case=='rejected' else (7,0,0))
    line=Q.neighbor_check(p,side,tol_m=.002)
    faces={k:{i} for i,k in enumerate(p)}
    faces[key if case=='parents' else sub]=faces[other]
    if case=='partial_faces': del faces[level,'psoas',side]
    mask=Q.neighbor_check(p,side,faces=faces)
    study=S.study(b,p,side,[0.],frames=[0],n_trials=1,mode='fixed')[0.]
    assert study['measured_pairs']==len(builds)
    if case in ('parents','selected'):
        assert line['complete'] and mask['complete']
        assert len(line['problems'])==len(mask['problems'])==int(case=='selected')
    if case=='partial_faces':
        assert not mask['complete'] and len(mask['unknown'])==3 and len(mask['problems'])==1
    scoped=built_pairs(p,side,builds)
    scoped_faces=built_pairs(p,side,builds,faces)
    for result,is_faces in ((scoped,False),(scoped_faces,True)):
        incomplete=case in ('no_remote','rejected','missing_MLF') or (case=='partial_faces' and is_faces)
        assert len(result['unknown'])==3*int(incomplete)
        assert len(result['known'])==int(case in ('selected','partial_faces','missing_MLF'))
        assert result['total']==(None if incomplete else len(result['known']))
    return dict(built=len(builds),missing=missing,rejected=sorted(invalid),lines=line,faces=mask,
                built_lines=scoped,built_faces=scoped_faces,
                study_mean=study['neighbor_problems_mean'],study_fraction=study['trials_with_neighbor_problem'])

if __name__=='__main__':
    b=First()
    report={'source':{Path(m.__file__).name:sha256(Path(m.__file__).read_bytes()).hexdigest() for m in (Q,S)}}
    for side in 'RL':
        cases={}
        for case in ('parents','selected','no_remote','rejected','partial_faces','missing_MLF'):
            for level in ('L2','L3','L4'):
                for region in ('lower','upper'):
                    cases[case+'-'+level+'-'+region]=evaluate(b,side,case,level,region)
        report[side]=cases
    print(json.dumps(report,indent=2,sort_keys=True))
