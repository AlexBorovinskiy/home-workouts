"""Public synthetic exercise for claude/muscle-functional c5364374b5, experiments/muscle-06.
Run from that directory with PYTHONPATH=. python path/to/verify_endpoints.py.
No external assets, attachments or animation inputs. SI units.
"""
import numpy as np
from test_ql import synth_binding, synth_patches
from slots_group1 import SLOTS
import ql_param as Q
import ql_sensitivity as S

def xyz(binding, bone, local):
    M=binding.M[:,SLOTS[bone]]
    return np.einsum('tij,kj->tki',M[:,:3,:3],local)+M[:,None,:3,3]

def patch(bone,region,side):
    return (bone,region,side) if bone.startswith('L') else (bone,region)

def confirm(binding,reg,side,variant):
    shared=synth_patches(side,binding)
    chosen=shared.copy() if variant!='only' else {k:v for k,v in shared.items() if k[1] in ('MLF','psoas')}
    expected={}
    for j,(name,ba,ra,bb,rb) in enumerate(Q.ql_bands(reg,side)):
        both=[]
        for end,(bone,region) in enumerate(((ba,ra),(bb,rb))):
            key=patch(bone,region,side)
            p=shared[key]
            if variant in ('both','only') or (variant=='A' and end==0) or (variant=='B' and end==1):
                p=p+np.array([j+1,end+1,1])*0.00015
                chosen[key+(name,)]=p
            both.append(xyz(binding,bone,p))
        expected[name]=both
    bands,miss,inv=Q.build_ql(binding,chosen,side,reg)
    assert not miss and not inv and len(bands)==7 and set(bands)==set(expected)
    out=Q.span_profile(binding,chosen,side,range(271),reg,only=set(bands))
    spans=out['measured']
    assert set(spans)==set(bands) and not out['missing'] and not out['skipped']
    errors=[]
    for name,(v,f) in bands.items():
        caps=v.reshape(271,2,12,4,3).mean(axis=1)[:,[0,-1]]
        oracle=np.stack(expected[name],axis=1)
        assert np.allclose(caps,oracle,atol=2e-14,rtol=0.)
        length=np.linalg.norm(oracle[:,1].mean(1)-oracle[:,0].mean(1),axis=1)
        r=spans[name]
        assert r['ends']==dict(shared='shared',A='mixed',B='mixed',both='subpatch',only='subpatch')[variant]
        rel=np.array([r['rel'][k] for k in range(271)])
        errors.append([abs(caps-oracle).max(),abs(rel-(length/length[0]-1.)).max(),abs(length.max()/length.min()-1.-r['rel_range_all'])])
    return np.max(errors,axis=0)

def selected_tp(patches,side,reg,faces=None,tol_m=2.e-3):
    """Diagnostic for all required TP ends in the pinned seven-band layout.
    Compare effective QL ends to each other and the two neighbors. Keep
    parent-mask validation separate. Return unknown if any TP end is absent.
    """
    refs={}; result=dict(problems=[],notes=[],unknown=[])
    for name,ba,ra,bb,rb in Q.ql_bands(reg,side):
        for bone,region in ((ba,ra),(bb,rb)):
            if bone not in ('L2','L3','L4'): continue
            key=patch(bone,region,side)
            if key in refs: raise ValueError('more than one band for a TP region')
            sub=key+(name,)
            refs[key]=sub if sub in patches else key
    if len(refs)!=6: raise ValueError('unexpected TP layout')
    local={}; masks={}
    for entry in reg['QL']['neighbors']:
        if entry['side']!=side:continue
        for region in entry['separate']:
            k=patch(entry['level'],region,side)
            chosen=refs.get(k,k)
            if chosen not in patches:
                result['unknown'].append(('missing TP',chosen))
                continue
            local[k]=patches[chosen]
            if faces is not None: masks[k]=faces.get(chosen)
    if result['unknown']:return result
    return Q.neighbor_check(local,side,reg,faces=masks if faces is not None else None,tol_m=tol_m)

def challenge(binding,reg,side):
    base=synth_patches(side,binding)
    K=('L3','lower',side)
    test=base.copy()
    band=next(n for n,ba,ra,bb,rb in Q.ql_bands(reg,side) if ('L3','lower') in ((ba,ra),(bb,rb)))
    active=K+(band,)
    # A per-band choice at a transverse process exactly reuses another region.
    test[active]=base['L3','upper',side].copy()
    faces={k:{i} for i,k in enumerate(base)}
    faces[active]=faces['L3','upper',side].copy()
    built,missing,invalid=Q.build_ql(binding,test,side,reg)
    assert not missing and not invalid and len(built)==7
    check=Q.neighbor_check(test,side,reg,faces=faces)
    # Positive control: replace the region by the actual selected end.
    effective={**test,K:test[active]}
    selected=Q.neighbor_check(effective,side,reg,faces={**faces,K:faces[active]})
    assert selected['problems']
    assert selected_tp(test,side,reg,faces)==selected
    assert selected_tp(test,side,reg)['problems']
    assert selected_tp(test,side,reg,{k:v for k,v in faces.items() if k!=active})['unknown']
    assert selected_tp({k:v for k,v in base.items() if k!=K},side,reg)['unknown']
    assert not any(selected_tp(base,side,reg,faces).values())
    assert not any(selected_tp(base,side,reg).values())
    sub_only={k:v for k,v in test.items() if k!=K}
    assert selected_tp(sub_only,side,reg,faces)==selected
    print(side,'selected TP collision, raw vs resolved:',check,selected)
    print(side,'point neighborhood counts (tol=2mm)',*[len(Q.neighbor_check(x,side,reg,tol_m=.002)['problems']) for x in (test,effective)])
    t=base.copy()
    t.pop(('L4','upper',side))
    k=('L3','lower',side)
    t[k]=t[k][::-1].copy()
    b,m,i=Q.build_ql(binding,t,side,reg)
    assert len(b)==5 and len(m)==len(i)==1
    r=S.study(binding,t,side,[0.],n_trials=2,mode='fixed')[0.]
    assert r['invalid_bands_total']==r['missing_bands_total']==2 and r['measured_pairs']==10 and r['span_range_change_p90']==0.
    print(side,'mixed negative control, two trials',r['measured_pairs'],'pairs')
if __name__=='__main__':
    B=synth_binding()
    reg=Q.load_lead()
    e=np.max([confirm(B,reg,s,k) for s in ('R','L') for k in ('shared','A','B','both','only')],axis=0)
    print('70 x 271 max abs error in xyz[m], relative length and range',e)
    assert np.max(e)<1.e-12
    for side in ['L','R']:challenge(B,reg,side)
