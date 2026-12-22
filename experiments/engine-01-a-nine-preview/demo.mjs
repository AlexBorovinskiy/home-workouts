// A synthetic mechanism, with no archive, source profile or donor inputs.
import {Matrix4} from '../../opensim-lab/vendor/three-anatomy.mjs';
import {robot} from '../engine-01-a-left-preview/robot.mjs';
import {demoDrive as priorDemo} from '../engine-01-a-six-preview/six.mjs';
import {fromRight} from '../engine-01-a-left-hindfoot/chain.mjs';
import {mirror} from '../engine-01-a-left-knee/left.mjs';
import {need} from '../engine-01-a-left-hip/basis.mjs';
import {demoDrive} from './nine.mjs';

// Evaluate the reference and the opposite-side commands separately. The
// heel and ankle shell have small non-planar motions, the toe stays planted.
function placements(k,side) {
  const d=k.pelvisDropMm/422;
  const boot=new Matrix4().makeRotationZ(-.064*d)
    .multiply(new Matrix4().makeRotationX(side*.043*d))
    .setPosition(.068+.004*d,.088+.002*d,side*(.151+.001*d));
  const heel=new Matrix4().makeRotationY(-side*.041*d)
    .multiply(new Matrix4().makeRotationZ(.018*d))
    .setPosition(-.062-.001*d,.071+.003*d,side*.151);
  const toe=new Matrix4().makeTranslation(.201,.066,side*.151);
  return [boot,heel,toe].map(m=>m.toArray());
}

export async function synthetic(variant) {
  need(['normal','shift','no-mirror','wrong-parent'].includes(variant),'demo-variant');
  const {input,drive}=await robot();
  const previous=await priorDemo(drive,variant==='shift');
  // Only use the robot's own command law. The 10 mm control moves 21 in
  // the new calculation alone, leaving every source local unchanged.
  const locals=Object.freeze(drive.frames.map(k=>{
    const anchor=mirror(new Matrix4().fromArray(k.matrices[4]));
    const row=fromRight([anchor.toArray(),...placements(k,1)]);
    if (variant==='no-mirror') return Object.freeze(row.map(a=>
      Object.freeze(mirror(new Matrix4().fromArray(a)).toArray())));
    if (variant==='wrong-parent') {
      // Leave 23 unchanged, but route 24 to 21 by cancelling only its parent.
      const misplaced=new Matrix4().fromArray(row[0]).invert().multiply(new Matrix4().fromArray(row[1]));
      return Object.freeze([row[0],Object.freeze(misplaced.toArray()),row[2]]);
    }
    return row;
  }));
  const prediction=await demoDrive(previous,locals);
  // Demo-only table. Reuse the robot's physical buffers, preserving 14
  // unchanged left distal components and all previous six computed roles.
  for (const [a,b,id] of [[22,120,'shank-l'],[23,125,'boot-l'],[24,133,'heel-l'],[25,131,'toe-l']]) {
    need(input.meshes[b].id===id,'demo-table');
    const swap=row=>{[row[a],row[b]]=[row[b],row[a]];};
    swap(input.meshes);
    for (const k of input.frames) swap(k.matrices);
  }
  for (const k of input.frames) {
    const ref=placements(k,-1);
    for (const [j,row] of ref.entries()) k.matrices[23+j]=row;
  }
  return {input,prediction};
}
