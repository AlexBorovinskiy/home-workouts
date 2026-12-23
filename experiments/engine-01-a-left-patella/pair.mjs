// Only the full right femur-relative placement crosses the reflection.
// No clock, reference recording, donor rest or anatomical hinge in this layer.
import {Matrix4} from '../../opensim-lab/vendor/three-anatomy.mjs';
import {bindRig,composeMatrixPose} from '../../motion-core/kinematics.mjs';
import {mul,inverse,need} from '../engine-01-a-left-hip/basis.mjs';
import {mirror} from '../engine-01-a-left-knee/left.mjs';

export const matrix=a=>new Matrix4().fromArray(a);
const ident=new Matrix4();
const rig=bindRig([
  {id:'femur-l',restWorld:ident.toArray()},
  {id:'patella-l',parentId:'femur-l',restWorld:ident.toArray()}
]);
const parent=rig.byId.get('femur-l'), child=rig.byId.get('patella-l');
need(child.parent===parent && parent.bind.equals(ident) && child.bind.equals(ident) &&
  rig.joints.size===0,'femur-basis');

export function fromRight(femur,patella) {
  need(arguments.length===2 && [femur,patella].every(a=>Array.isArray(a) &&
    a.length===16 && a.every(Number.isFinite) && a[3]===0 && a[7]===0 && a[11]===0 && a[15]===1),
    'right-placement');
  const relative=mul(inverse(matrix(femur)),matrix(patella));
  return Object.freeze(mirror(relative).toArray());
}

// Identity links carry the full matrix columns. Neither is a fitted bind.
export function compose(femur,relative) {
  need(arguments.length===2 && femur?.length===16 && relative?.length===16,'pair-input');
  const result=composeMatrixPose(rig,new Map([[parent.id,femur],[child.id,relative]]));
  need(result.status==='solved' && result.world.size===2 &&
    result.world.get(parent.id).elements.every((v,i)=>v===femur[i]),'pair-parent');
  return Object.freeze(result.world.get(child.id).toArray());
}
