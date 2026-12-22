// Inputs are a source clock, two reference bases and per-key LOCAL drives.
// No access to replay rows. The only parent of 21 here is the current result for 40.
import {Matrix4} from '../../opensim-lab/vendor/three-anatomy.mjs';
import {bindRig,composeMatrixPose} from '../../motion-core/kinematics.mjs';
import {fixed,need,parent,transport} from '../engine-01-a-left-hip/basis.mjs';
import {clockDigest,digest} from '../engine-01-a-offline-player/archive.mjs';

export const slots = Object.freeze([107,127,128,40,21]);
const mirror = new Matrix4().makeScale(1,1,-1);
const identity = new Matrix4().toArray();
const kneeRig = bindRig([{id:'femur-l',restWorld:identity},
  {id:'tibia-l',parentId:'femur-l',restWorld:identity}]);

export function queries(clock) {
  const times = clock.map(f=>f.t);
  const mids = clock.slice(1).map((k,i)=>(clock[i].t+k.t)/2);
  return [...times,...mids,1.999999,2.000001,2.25,2.499999,2.5,2.500001,2.55,(2.5+clock[286].t)/2];
}

export const hashRows = rows => digest(new Float64Array(rows.flat(2)));
export async function calculate(clock,base,reference,step) {
  need(clock.length===571 && clock[0].t===0 && clock.at(-1).t===4.5 &&
    clock[285].t===2 && clock[285].holdUntil===2.5 && new Set(queries(clock)).size===1149,'schedule');
  const link = transport(parent('R',base),parent('L',base),reference,mirror,mirror);
  const frames = Object.freeze(clock.map((k,i)=>{
    const {anchor,pelvis,hip,knee} = step(i,k.t);
    // Both serialized roles use the verified equal placement of this one pelvis body.
    const left = parent('L',pelvis), right = parent('R',pelvis);
    const child = link.solve(left,hip);
    const result = composeMatrixPose(kneeRig,new Map([['femur-l',child.elements],['tibia-l',knee]]));
    need(result.status==='solved' && result.world.size===2 && result.world.get('femur-l').equals(child),
      'computed-parent');
    const distal = fixed(result.world.get('tibia-l'));
    const matrices = Object.freeze([anchor.elements,left.world.elements,right.world.elements,
      child.elements,distal.elements]);
    need(matrices.every(a=>Object.isFrozen(a) && a.length===16 && a.every(Number.isFinite)),'key-seal');
    return Object.freeze({...k,matrices});
  }));
  return Object.freeze({frames,clock:await clockDigest(clock),keys:await hashRows(frames.map(f=>f.matrices))});
}
