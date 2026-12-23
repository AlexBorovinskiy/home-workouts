// Source-only mutations. No comparison inputs or geometry required.
import {Vector3,Matrix4} from '../../opensim-lab/vendor/three-anatomy.mjs';
import {need,mul,inverse,error} from '../engine-01-a-left-hip/basis.mjs';
import {mirror} from '../engine-01-a-left-knee/left.mjs';
import {matrix,compose} from './pair.mjs';
import {bindPair,verify,track,rightOnly,pins} from './source.mjs';
import {player,sweep,same,residual} from './timeline.mjs';
import {consumer,checkView} from './consumer.mjs';

function rejects(reason,action) {
  try {action();}
  catch (e) {if (e.message===reason) return; throw e;}
  throw Error('control-accepted-'+reason);
}

function ownership(s) {
  const {advance,consume,clock,parents:p,locals:l,drive}=s;
  const i=285, t=clock[i].t, f=p[i], factor=l[i];
  const ok=advance(i,t,40,f,factor);
  need(same(ok,s.keys[i]) && consume(i,41,f,ok)===ok,'issued-key');
  const cases=[
    ['key-time',()=>advance(i,2.5,40,f,factor)],
    ['key-time',()=>advance(i,t,40,f,factor,ok)],
    ['computed-femur',()=>advance(i,t,19,f,factor)],
    ['computed-femur',()=>advance(i,t,21,drive.frames[i].matrices[4],factor)],
    ['computed-femur',()=>advance(i,t,40,drive.frames[i].matrices[4],factor)],
    ['computed-femur',()=>advance(i,t,40,p[i+1],factor)],
    ['computed-femur',()=>advance(i,t,40,f.slice(),factor)],
    ['computed-femur',()=>advance(0,0,40,p[570],l[0])],
    ['patella-local',()=>advance(i,t,40,f,l[i-1])],
    ['patella-local',()=>advance(i,t,40,f,factor.slice())],
    ['patella-receipt',()=>consume(i,20,f,ok)],
    ['patella-receipt',()=>consume(i,41,f,ok.slice())],
    ['patella-receipt',()=>consume(i,41,f,s.keys[i+1])],
    ['patella-receipt',()=>consume(570,41,p[570],s.keys[0])],
    ['forecast-required',()=>verify({...s})]
  ];
  for (const [reason,action] of cases) rejects(reason,action);

  // Stand-in recording with exactly equal bytes, including both endpoints.
  // Value or endpoint comparisons alone cannot detect the second writer.
  const actor=consumer(s);
  for (const sample of s.samples) {
    const result=actor.seek(sample.hit.time);
    actor.view.matrix.copy(matrix(sample.world));
    need(same(actor.view.matrix.elements,result.world),'equal-replay-test');
    rejects('second-writer',()=>actor.confirm(result));
  }
  const earlier=actor.seek(2);
  const later=actor.seek(2.5);
  need(same(earlier.world,later.world),'held-values');
  rejects('stale-event',()=>actor.confirm(earlier));
  return {invalidRoutesRejected:cases.length,equalWritesRejected:s.samples.length,staleHoldRejected:true};
}

function changed(s,keys) {
  const rows=sweep(s.clock,player(s.clock,keys));
  const groups=residual(rows,s.samples);
  const ends=Math.max(...[0,570].map(i=>error(matrix(keys[i]),matrix(s.keys[i]))));
  const held=rows.filter(r=>r.hit.held);
  need(ends<1e-8 && Object.values(groups).every(g=>g.maxAbs>1e-8) &&
    held.every(r=>error(matrix(r.world),matrix(s.keys[285]))>1e-8),'ineffective-mutation');
  return {endpointsMaxAbs:ends,heldDifferences:held.length,...groups};
}

function rightControls(s,file) {
  const rows=rightOnly(file);
  need(track(rows.map(r=>r.knee_centre_right))===
    '43bca23ec1f685bcf92e9c0aa7bf8c0673443469dfa4034cf50c12018bd5e31a','knee-marker');
  let closure=0;
  const right=rows.map(({bones_right:r,knee_centre_right:K},i)=>{
    const F=matrix(r.femur), P=matrix(r.patella), inv=inverse(F);
    const L=mul(inv,P);
    closure=Math.max(closure,error(mul(F,L),P));
    need(same(mirror(L).elements,s.locals[i]),'wrong-mirror');
    // Only for a negative control. The producer rotates about k and
    // adds R*d. Consequently L^-1(k) = k - d in the baked right frame.
    const k=new Vector3().fromArray(K).applyMatrix4(inv);
    const d=k.clone().sub(k.clone().applyMatrix4(inverse(L)));
    return {L,d};
  });
  const localHash=track(right.map(r=>r.L.elements));
  need(closure<1e-8 && localHash==='4d3178eab896c8c186ece5e57d2af0246a04308ffb9c36bcce4da5bb010908db',
    'right-control');

  // Start alignment is confined to deliberately wrong alternatives.
  // T and F are distinct computed outputs of the unchanged drive.
  const T=s.drive.frames.map(k=>k.matrices[4]);
  const atStart=mul(inverse(matrix(T[0])),matrix(s.parents[0]));
  const align=mul(matrix(s.locals[0]),inverse(right[0].L));
  const wrongBasis=T.map((t,i)=>compose(t,mul(atStart,matrix(s.locals[i])).toArray()));
  const unreflected=s.parents.map((f,i)=>compose(f,mul(align,right[i].L).toArray()));
  const frozen=s.parents.map(f=>compose(f,s.locals[0]));
  const radial=s.parents.map((f,i)=>{
    const {L,d}=right[i], delta=right[0].d.clone().sub(d);
    const bad=mirror(mul(L,new Matrix4().makeTranslation(delta.x,delta.y,delta.z))).toArray();
    const w=compose(f,bad);
    need(bad.slice(0,12).every((v,j)=>v===s.locals[i][j]) &&
      w.slice(0,12).every((v,j)=>v===s.keys[i][j]),'radial-rotation');
    return w;
  });
  return {rightPairOnly:{localHash,maxAbs:closure},
    femurBasisUnderTibia:changed(s,wrongBasis),reflectionOmitted:changed(s,unreflected),
    frozenLocal:changed(s,frozen),frozenRadial:changed(s,radial)};
}

function shifted(s) {
  const previous=()=>track(s.drive.frames.flatMap(f=>f.matrices));
  const before=previous();
  need(before===pins.previousKeys,'upstream-before');
  // Inject a 10 mm displacement only on the outgoing 40 -> 41 edge.
  // Run the very same kernel, without changing the upstream 40 or its siblings.
  const parents=Object.freeze(s.parents.map(parent=>{
    const f=parent.slice();
    f[12]+=.01;
    return Object.freeze(f);
  }));
  const trial=bindPair(s.clock,parents,s.locals);
  rejects('forecast-required',()=>verify(trial));
  rejects('patella-receipt',()=>trial.consume(0,41,parents[0],s.keys[0]));
  const rows=sweep(s.clock,player(s.clock,trial.keys));
  let maxError=0;
  for (const [q,r] of rows.entries()) {
    const ref=s.samples[q].world;
    need(r.world[12]!==ref[12],'bypassed-parent');
    for (let j=0;j<16;j++) {
      maxError=Math.max(maxError,Math.abs((r.world[j]-ref[j])-(j===12 ? 0.01 : 0)));
    }
  }
  need(maxError<1e-12 && before===previous(),'shift-propagation');
  return {parentShiftMm:10,changed41:rows.length,maxAbsError:maxError,
    precedingTracks:23,unchangedKeyHash:before};
}

export function controls(s,file) {
  verify(s);
  const result={scope:'source-only-counterexamples',consumer:checkView(s),
    ...ownership(s),...rightControls(s,file),edge:shifted(s),lowerKeys:0,seek2BKeys:0};
  verify(s);
  return result;
}
