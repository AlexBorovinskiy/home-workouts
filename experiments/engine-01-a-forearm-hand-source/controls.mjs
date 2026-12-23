// Counterfactuals on source inputs only. No archived par poses here.
import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import {need} from '../engine-01-a-thorax/thorax.mjs';
import {SLOTS} from './forearm.mjs';

const origin=m=>new T.Vector3().setFromMatrixPosition(m);
export const mm=(a,b)=>1000*origin(a).distanceTo(origin(b));
export const diff=(a,b)=>Math.max(...a.elements.map((v,i)=>Math.abs(v-b.elements[i])));

// The flat C07s formula, evaluated coefficient by coefficient without parent matrices.
function direct(values,from,to,deg) {
  const r=deg*Math.PI/180, c=Math.cos(r), s=Math.sin(r);
  const result=values.slice();
  for (let j=0;j<16;j+=4) {
    const x=values[j]-(j===12?from[0]:0), y=values[j+1]-(j===12?from[1]:0);
    result[j]=c*x-s*y+(j===12?to[0]:0);
    result[j+1]=s*x+c*y+(j===12?to[1]:0);
  }
  return new T.Matrix4().fromArray(result);
}

function identities(source) {
  const {records,verifyBinding}=source;
  let rejected=0;
  function refuse(k,changes) {
    try { verifyBinding(k,{...records[k],...changes}); }
    catch(e) {
      need(e.message==='instance-binding','wrong-refusal');
      rejected++;
      return;
    }
    throw Error('binding-accepted');
  }
  for (const k of SLOTS) {
    const current=records[k], opposite=records[k<72?k+30:k-30];
    need(current.mesh.geometry===opposite.mesh.geometry,'shared-geometry');
    // Leave the pose and the full instance ID alone. Swap local winding, local
    // positions, mirror metadata or parent, even on the nominally equal drive.
    refuse(k,{buffer:{...current.buffer,indices:opposite.buffer.indices}});
    refuse(k,{buffer:{...current.buffer,localXYZ:opposite.buffer.localXYZ}});
    refuse(k,{mesh:{...current.mesh,mirrorZ:opposite.mesh.mirrorZ}});
    refuse(k,{parent:opposite.parent});
    refuse(k,{mesh:{...current.mesh,id:opposite.mesh.id}});
  }
  for (const [a,b] of [[54,55],[55,54],[84,85],[85,84]]) {
    const x=records[a], y=records[b]; // Adjacent metacarpals, same parent.
    need(x.parent===y.parent && x.ray!==y.ray,'ray-pair');
    refuse(a,{ray:y.ray});
    refuse(a,{buffer:y.buffer});
    refuse(a,{mesh:{...y.mesh,id:x.mesh.id}});
    refuse(a,{path:y.path});
  }
  return rejected;
}

export function controls(source,keys,upper,forearm) {
  const {drive,referenceShoulder,placements:up}=JSON.parse(upper), {placements}=JSON.parse(forearm);
  const base=Object.fromEntries([...placements,...up].map(row=>[row.slot,row.world]));
  const first=drive[0];
  let directMaxAbs=0, endpointMaxAbs=0, deepRepeatMinMm=Infinity, deepRepeatMaxMm=0;
  let deepSideMinMm=Infinity, indistinguishableMaxAbs=0, deepFailures=0;
  // A wrong-side parent with a compensating C05 mount can agree exactly in
  // this baseline. It still fails the graph and isolated-shift checks.
  const wrong=Object.fromEntries(SLOTS.map(k=>{
    const p=source.records[k].parent, opposite=p<72?p+30:p-30;
    const ref=base[opposite];
    const mount=new T.Matrix4().fromArray(ref).invert().multiply(new T.Matrix4().fromArray(base[k]));
    return [k,{ref,mount}];
  }));
  for (const [i,{world}] of keys.entries()) {
    const {shoulder,worldDeg}=drive[i];
    for (const k of SLOTS) {
      const expected=direct(base[k],referenceShoulder,shoulder,worldDeg);
      directMaxAbs=Math.max(directMaxAbs,diff(expected,world[k]));
      const {ref,mount}=wrong[k];
      const wrongSide=direct(ref,referenceShoulder,shoulder,worldDeg).multiply(mount);
      indistinguishableMaxAbs=Math.max(indistinguishableMaxAbs,diff(wrongSide,world[k]));
      // Align a *second*, erroneous world action at the endpoints using only
      // the shoulder drive. This uses no first pose of the reference motion.
      const twice=direct(world[k].elements,first.shoulder,shoulder,worldDeg-first.worldDeg);
      if (i===0 || i===570) endpointMaxAbs=Math.max(endpointMaxAbs,diff(twice,world[k]));
      if (i===285) {
        const repeat=mm(twice,world[k]);
        deepRepeatMinMm=Math.min(deepRepeatMinMm,repeat);
        deepRepeatMaxMm=Math.max(deepRepeatMaxMm,repeat);
        deepSideMinMm=Math.min(deepSideMinMm,mm(world[k],world[k<72?k+30:k-30]));
        if (repeat>1e-8) deepFailures++;
      }
    }
  }
  need(directMaxAbs<1e-11 && endpointMaxAbs<1e-11 && indistinguishableMaxAbs<1e-11,'source-agreement');
  need(deepFailures===58 && deepSideMinMm>1e-8,'deep-controls');
  return {directMaxAbs,endpointMaxAbs,deepFailures,deepRepeatMinMm,deepRepeatMaxMm,deepSideMinMm,
    indistinguishableMaxAbs,bindingRefusals:identities(source),routing:source.checkRouting()};
}
