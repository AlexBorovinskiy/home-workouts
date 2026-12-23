// These diagnostics do not issue a forecast and cannot enter a comparison as inputs.
import {Matrix4,Vector3} from '../../opensim-lab/vendor/three-anatomy.mjs';
import {error,fixed,inverse,mul,need,originMm} from '../engine-01-a-left-hip/basis.mjs';

function refuse(expected,fn) {
  try {fn();}
  catch (e) {if (e.message===expected) return 1; throw e;}
  throw Error('accepted-'+expected);
}

function differences(reference,bad) {
  const coefficients=reference.map((a,i)=>error(a,bad[i]));
  const mm=reference.map((a,i)=>originMm(a,bad[i]));
  return Object.freeze({changed:coefficients.filter(x=>x>=1e-8).length,
    maxAbs:Math.max(...coefficients),maxOriginMm:Math.max(...mm),deepMm:mm[285],
    endpoints:Math.max(coefficients[0],coefficients[570])});
}

function split(rows,field) {
  const shift=new Matrix4().makeTranslation(.01,0,0);
  return rows.map(row=>{
    const r=row[field];
    const moved=Object.freeze({id:r.id,world:fixed(mul(shift,r.world))});
    return Object.freeze({...row,[field]:moved});
  });
}

export function controls(chain,{source,rows,links},wire) {
  const {roles,ref,native}=source;
  const variant=(other,bind=ref)=>wire(other,roles,bind).links;
  const left=variant(split(rows,'left')), right=variant(split(rows,'right'));
  const offset=new Matrix4().makeTranslation(.01,0,0);
  let maxTransfer=0,wrongRole=0,equalWrite=0,foreign=0,stale=0,staleTime=0,
    duplicate=0,wrongBasis=0,noLocal=0,roleCopy=0;
  for (const [i,k] of rows.entries()) {
    const t=k.pose.time, l=links[i];
    need(k.left.id!==k.right.id && k.left.world.equals(k.right.world),'equal-roles');
    for (const name of ['femur','tibia']) {
      need(left[i][name].equals(l[name]),'wrong-branch-moved');
      maxTransfer=Math.max(maxTransfer,error(right[i][name],mul(offset,l[name])));
    }
    wrongRole+=refuse('pelvis-role',()=>chain.hip(i,t,k.left));
    roleCopy+=refuse('pelvis-role',()=>chain.hip(i,t,Object.freeze({...k.right})));
    function make() {return chain.hip(i,t,k.right);}
    const issued=make();
    const equal=fixed(new Matrix4().fromArray(chain.keys[i][1]));
    need(issued!==equal && issued.equals(equal),'equal-pose');
    equalWrite+=refuse('current-19',()=>chain.knee(i,t,equal));
    make();
    foreign+=refuse('current-19',()=>chain.knee(i,t,left[i].femur));
    const previous=make();
    make();
    stale+=refuse('current-19',()=>chain.knee(i,t,previous));
    const a=make();
    staleTime+=refuse('current-19',()=>chain.knee(i,i===285?2.25:rows[(i+1)%571].pose.time,a));
    make();
    wrongBasis+=refuse('current-19',()=>chain.knee(i,t,l.result.bodyWorld));
    const b=make();
    noLocal+=refuse('current-19',()=>chain.knee(i,t,b,k.command.local));
    const current=make();
    need(chain.knee(i,t,current).equals(l.tibia),'computed-only');
    duplicate+=refuse('current-19',()=>chain.knee(i,t,current));
  }
  need(maxTransfer<1e-12,'right-shift');

  // Keep the same orientation, but consistently move both pivot coordinates
  // to the native hip_r instead of the CT point. This tests an internally
  // consistent but wrong joint, not just malformed data.
  const local=rest=>new Vector3(...native).applyMatrix4(inverse(new Matrix4().fromArray(rest))).toArray();
  const nativeRef={...ref,c:native,p:local(ref.pelvisRest),f:local(ref.femurRest)};
  const wrongJoint=variant(rows,nativeRef);
  const welded=variant(rows.map(r=>({...r,right:{id:r.right.id,world:r.pelvis}})));
  const alter=fn=>variant(rows.map(r=>{
    const value=r.command.local.slice();
    fn(value);
    return {...r,command:{...r.command,local:Object.freeze(value)}};
  }));
  const rotationOnly=alter(v=>v.fill(0,12,15));
  // Align both endpoints in this counterexample only.
  const frozen=alter(v=>v.splice(12,3,...rows[0].command.local.slice(12,15)));
  const femur=links.map(r=>r.femur), tibia=links.map(r=>r.tibia);
  const stats={
    missingRoleConversion:differences(femur,welded.map(r=>r.femur)),
    nativeInsteadOfCT:differences(femur,wrongJoint.map(r=>r.femur)),
    nativeDescendant:differences(tibia,wrongJoint.map(r=>r.tibia)),
    doubleBake:differences(femur,links.map(r=>r.result.bodyWorld)),
    rotationOnly:differences(tibia,rotationOnly.map(r=>r.tibia)),
    frozenTranslation:differences(tibia,frozen.map(r=>r.tibia))
  };
  need(Object.values(stats).every(s=>s.changed>0 && s.deepMm>0) &&
    stats.frozenTranslation.endpoints===0 && frozen.every((r,i)=>r.femur.equals(femur[i]) &&
      r.tibia.elements.every((v,n)=>n>=12 || v===tibia[i].elements[n])),'undetected-mutation');
  return {scope:'diagnostic-counterexamples',wrongRole,roleCopy,equalWrite,foreign,stale,staleTime,
    duplicate,wrongBasis,noLocal,leftOnlyUnchanged:rows.length,rightShiftMm:10,rightShiftKeys:rows.length,
    maxTransfer,nativeGapMm:1000*new Vector3(...ref.c).distanceTo(new Vector3(...native)),stats};
}
