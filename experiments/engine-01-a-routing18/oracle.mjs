// Independent ownership table, transcribed by CHANNEL from 6cce7c4
// shoulder/integrate.py:70-79 and shoulder/phase_inputs.py:25-26.
// No application map, slot classifier, lab router or player imports.
import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';

const span=(a,b)=>Array.from({length:b-a+1},(_,j)=>a+j);
export const frozen=Object.freeze([...span(0,41),107,127,128]);
export const recipients={
  T:[...span(108,126),...span(133,159)],
  L1:[102],L2:[103],L3:[104],L4:[105],L5:[106],
  'L.C':[129],'L.S':[130],'L.H':[42],'L.radius':[43],'L.ulna':[44],'L.K':span(45,71),
  'R.C':[131],'R.S':[132],'R.H':[72],'R.radius':[73],'R.ulna':[74],'R.K':span(75,101)
};
for (const slots of Object.values(recipients)) Object.freeze(slots);
Object.freeze(recipients);
export const names=Object.freeze(Object.keys(recipients));
export const owner=Array(160).fill(null);
for (const name of names) for (const k of recipients[name]) {
  if (owner[k]!==null || frozen.includes(k)) throw Error('oracle-overlap');
  owner[k]=name;
}
Object.freeze(owner);
if (owner.length!==160 || owner.some((p,k)=>(p===null)!==frozen.includes(k)))
  throw Error('oracle-partition');

// Column storage, scalar row by column. No Matrix4.multiply in the oracle.
export function product(left,right) {
  const out=new Array(16);
  for (let c=0;c<16;c+=4) for (let r=0;r<4;r++) {
    let x=left[r]*right[c];
    for (let k=1;k<4;k++) x+=left[4*k+r]*right[c+k];
    out[c+r]=x;
  }
  return out;
}

export function expectedKeys(original,signal) {
  return original.map(({matrices},i)=>{
    const {ports}=signal.at(i);
    const result=Array(160);
    for (const slot of frozen) result[slot]=matrices[slot];
    for (const name of names) for (const k of recipients[name]) {
      result[k]=product(ports[name],matrices[k]);
    }
    return result;
  });
}

// Independently bracket the query. Hold belongs to key 285 through 2.5 s.
export function bracket(clock,t) {
  const index=clock.findLastIndex(k=>k.t<=t);
  const held=t>=2 && t<=2.5;
  const a=clock[index], b=clock[index+1]??a;
  const start=index===285 ? 2.5 : a.t;
  const u=held || a===b || t===a.t ? 0 : (t-start)/(b.t-start);
  return {time:t,index,u,held,depth:a.pelvisDropMm+u*(b.pelvisDropMm-a.pelvisDropMm)};
}

const p=new T.Vector3(), q=new T.Quaternion(), s=new T.Vector3(), m=new T.Matrix4();
const p2=p.clone(), q2=q.clone(), s2=s.clone();
export function between(a,b,u) {
  if (!u || a.every((v,j)=>v===b[j])) return a;
  // Common THREE primitives, separately evaluated on the scalar products.
  m.fromArray(a).decompose(p,q,s);
  m.fromArray(b).decompose(p2,q2,s2);
  p.lerp(p2,u);
  q.slerp(q2,u);
  s.lerp(s2,u);
  return m.compose(p,q,s).toArray();
}
