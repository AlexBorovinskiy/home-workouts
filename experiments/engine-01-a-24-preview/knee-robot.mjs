// Synthetic only. Reuse the 23/160 robot buffers. Move the existing knee
// covers in front of the joints so both can be seen from the same camera.
import {Matrix4} from '../../opensim-lab/vendor/three-anatomy.mjs';
import {exhibit} from '../engine-01-a-23-preview/robot-foot.mjs';
import {need,inverse,mul} from '../engine-01-a-left-hip/basis.mjs';
import {mirror} from '../engine-01-a-left-knee/left.mjs';
import {matrix,fromRight} from '../engine-01-a-left-patella/pair.mjs';
import {demoDrive} from './patella.mjs';

function cover(d,side,frozen=false) {
  const radius=.105+(frozen?0:.018*d);
  return new Matrix4().makeTranslation(0,-.227,0)
    .multiply(new Matrix4().makeRotationZ(-.11-1.23*d))
    .multiply(new Matrix4().makeRotationY(side*(1.34+.17*d)))
    .multiply(new Matrix4().makeTranslation(0,0,side*radius));
}

export async function robotKnee(variant) {
  need(['normal','frozen-radial','wrong-parent'].includes(variant),'demo-variant');
  const {input,drive}=await exhibit('normal');
  for (const [a,b,id] of [[19,114,'thigh-r'],[20,57,'knee-plate-r'],[41,58,'knee-plate-l']]) {
    need(input.meshes[b].id===id,'robot-mapping');
    const swap=items=>{[items[a],items[b]]=[items[b],items[a]];};
    swap(input.meshes);
    for (const frame of input.frames) swap(frame.matrices);
  }
  // Reference playback uses each side's own analytic command, with both
  // independent of the right-to-left source conversion below.
  for (const k of input.frames) {
    const d=k.pelvisDropMm/422;
    k.matrices[20]=mul(matrix(k.matrices[19]),cover(d,1)).toArray();
    k.matrices[41]=mul(matrix(k.matrices[40]),cover(d,-1)).toArray();
  }
  const first=drive.frames[0].matrices;
  const locals=Object.freeze(drive.frames.map(k=>{
    const femur=matrix(k.matrices[3]), right=mirror(femur);
    const placement=mul(right,cover(k.pelvisDropMm/422,1,variant==='frozen-radial'));
    const local=fromRight(right.toArray(),placement.toArray());
    if (variant!=='wrong-parent') return local;
    // Intentional wrong transport with coincident ends. Only for a fresh
    // robot, never available when processing a source profile or archive.
    return Object.freeze(mul(inverse(femur),matrix(k.matrices[4]),inverse(matrix(first[4])),
      matrix(first[3]),matrix(local)).toArray());
  }));
  return {input,drive:await demoDrive(drive,locals)};
}
