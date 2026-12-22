// Algebra in the producer's baked buffer frames, metres, column-major.
// No registration, file I/O, sampling, or replay here.
import {Matrix4} from '../../opensim-lab/vendor/three-anatomy.mjs';
import {bindRig,composeMatrixPose} from '../../motion-core/kinematics.mjs';
import {inverse,mul,need} from '../engine-01-a-left-hip/basis.mjs';
import {mirror} from '../engine-01-a-left-knee/left.mjs';

export const roles=Object.freeze([
  {name:'tibia',channel:'tibia',right:0,left:21,parent:null},
  {name:'talus',channel:'talus',right:2,left:23,parent:21},
  {name:'calcaneus',channel:'calcaneus',right:3,left:24,parent:23},
  // c07s/build.py:63-68 routes this mesh to the exported group placement.
  {name:'navicular',channel:'forefoot',right:4,left:25,parent:24}
].map(Object.freeze));
export const links=Object.freeze(roles.slice(1));
const id=r=>r.name+'-l';
const I=new Matrix4();
// Identity binds only carry complete local columns through composeMatrixPose.
// They are neither an anatomical rest nor a sample of the motion.
const rig=bindRig(roles.map((r,j)=>({
  id:id(r),parentId:j?id(roles[j-1]):null,restWorld:I.toArray()
})));
for (const [j,r] of roles.entries()) {
  const node=rig.byId.get(id(r));
  need(node.bind.equals(I) && node.parent===(j?rig.byId.get(id(roles[j-1])):null) &&
    r.parent===(j?roles[j-1].left:null),'chain-role');
}

function columns(v) {
  need(Array.isArray(v) && v.length===16 && v.every(Number.isFinite) &&
    v[3]===0 && v[7]===0 && v[11]===0 && v[15]===1,'source-matrix');
  return new Matrix4().fromArray(v);
}

// All three factors vary. In particular, constant world forefoot does not
// imply constant local navicular. Preserve the full inverse and translation.
export function fromRight(row) {
  need(row?.length===4,'right-count');
  const world=row.map(columns);
  return Object.freeze(links.map((_,j)=>{
    const right=mul(inverse(world[j]),world[j+1]);
    return Object.freeze(mirror(right).toArray());
  }));
}

// The raw operation also serves counterfactuals. It cannot issue a forecast.
export function solve(parent,locals) {
  need(arguments.length===2 && locals?.length===3 && locals.every(a=>a?.length===16),'three-locals');
  const inputs=new Map([[id(roles[0]),parent]]);
  for (const [j,r] of links.entries()) inputs.set(id(r),locals[j]);
  const result=composeMatrixPose(rig,inputs);
  // The already-composed parent was validated by the core, not serialized
  // by lower. Preserve its near-affine bottom row exactly as supplied.
  need(result.status==='solved' && result.world.size===4 &&
    result.world.get('tibia-l').elements.every((v,i)=>v===parent[i]),'chain-solve');
  return Object.freeze(links.map(r=>Object.freeze(result.world.get(id(r)).toArray())));
}
