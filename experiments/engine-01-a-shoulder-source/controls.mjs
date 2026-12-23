// All counterfactuals use calculated source keys only. No target reader here.
import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import {createThoraxSource,need} from '../engine-01-a-thorax/thorax.mjs';
import {SLOTS} from './shoulder.mjs';

const origin=m=>new T.Vector3().setFromMatrixPosition(m);
export const mm=(a,b)=>1000*origin(a).distanceTo(origin(b));
export const diff=(a,b)=>Math.max(...a.elements.map((v,i)=>Math.abs(v-b.elements[i])));
const relative=(p,c)=>p.clone().invert().multiply(c);
const reflect=new T.Matrix4().makeScale(1,1,-1);
const pairs=[[129,131],[130,132],[42,72]];

// Independent coefficient form of pose_change. Rotate each basis column
// and the displacement from the named reference point. Preserve source Z.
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

export async function controls(source,keys,projection,upper) {
  const thorax=await createThoraxSource(projection);
  const {reference,drive}=JSON.parse(projection), extra=JSON.parse(upper);
  const ref=Object.fromEntries(extra.placements.map(o=>[o.slot,o.world]));
  const start=keys[0].world, t10=thorax.sample(0).world[108];
  const incorrect={}, initial=[], deepSideSwapMm={}, deepRepeatMm={}, deepWeldMm={};
  let directMaxAbs=0,endpointMaxAbs=0,sharedTrunkMaxAbs=0;
  for (const [i,{world,time}] of keys.entries()) {
    const lp=drive[i], arm=extra.drive[i], t1=thorax.sample(time).world[108];
    const end=i===0 || i===keys.length-1;
    // Deliberately wrong extra world correction, aligned to be identity at
    // the endpoints. This factor is never an input to the producer.
    const parentMove=t1.clone().multiply(t10.clone().invert());
    for (const k of SLOTS) {
      const h=k===42 || k===72;
      const expected=h?direct(ref[k],extra.referenceShoulder,arm.shoulder,arm.worldDeg):
        direct(ref[k],reference.l1,lp.l1,reference.up-lp.up);
      directMaxAbs=Math.max(directMaxAbs,diff(expected,world[k]));
      const twice=parentMove.clone().multiply(world[k]);
      const weld=parentMove.clone().multiply(start[k]);
      if (end) endpointMaxAbs=Math.max(endpointMaxAbs,diff(twice,world[k]),diff(weld,world[k]));
      if (!h) sharedTrunkMaxAbs=Math.max(sharedTrunkMaxAbs,diff(weld,world[k]));
      if (i===285) {
        deepRepeatMm[k]=mm(twice,world[k]);
        deepWeldMm[k]=mm(weld,world[k]);
      }
    }

    // #7977503648 negative only. Use a diagnostic T1/C/S hierarchy and the
    // actual source parent on each side. First-key calibration stays here.
    let pl=t1, pr=t1;
    for (const [j,[l,r]] of pairs.entries()) {
      const mirrored=reflect.clone().multiply(relative(pr,world[r])).multiply(reflect);
      if (i===0) {
        initial[j]={inv:mirrored.clone().invert(),local:relative(pl,start[l])};
        incorrect[l]={parentFrameMm:0,childFrameMm:0};
      }
      const {inv,local}=initial[j];
      const parentFrame=pl.clone().multiply(mirrored).multiply(inv).multiply(local);
      const childFrame=pl.clone().multiply(local).multiply(inv).multiply(mirrored);
      const rec=incorrect[l];
      rec.parentFrameMm=Math.max(rec.parentFrameMm,mm(parentFrame,world[l]));
      rec.childFrameMm=Math.max(rec.childFrameMm,mm(childFrame,world[l]));
      if (end) endpointMaxAbs=Math.max(endpointMaxAbs,diff(parentFrame,world[l]),diff(childFrame,world[l]));
      if (i===285) {
        deepSideSwapMm[l]=mm(world[r],world[l]);
        rec.deepParentFrameMm=mm(parentFrame,world[l]);
        rec.deepChildFrameMm=mm(childFrame,world[l]);
      }
      pl=world[l];
      pr=world[r];
    }
  }
  need(directMaxAbs<1e-11 && endpointMaxAbs<1e-11,'producer-or-endpoint');
  need(sharedTrunkMaxAbs<1e-11 && [42,72].every(k=>deepWeldMm[k]>1e-8),'arm-weld');
  need(SLOTS.every(k=>deepRepeatMm[k]>1e-8) && pairs.every(([k])=>deepSideSwapMm[k]>1e-8),
    'repeat-or-swap');
  need(incorrect[42].deepParentFrameMm>1e-8 && incorrect[42].deepChildFrameMm>1e-8,'mirror-control');
  return {directMaxAbs,endpointMaxAbs,sharedTrunkMaxAbs,deepRepeatMm,deepSideSwapMm,deepWeldMm,
    mirroredRight:incorrect,routing:source.checkRouting()};
}
