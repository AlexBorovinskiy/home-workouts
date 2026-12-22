// A transport in the producer's named reference. No replay, slot inference or anatomy API.
import {Matrix4} from '../../opensim-lab/vendor/three-anatomy.mjs';
import {bindRig, composeMatrixPose} from '../../motion-core/kinematics.mjs';

export function need(ok, reason) {
  if (!ok) throw new Error(reason);
}
export const mul = (a,...tail) => tail.reduce((m,b)=>m.multiply(b),a.clone());
export const linear = a => a.clone().setPosition(0,0,0);
const shift = v => new Matrix4().makeTranslation(v.x,v.y,v.z);
export const error = (a,b) => Math.max(...a.elements.map((x,i)=>Math.abs(x-b.elements[i])));
export const originMm = (a,b) => 1000*Math.hypot(...[12,13,14].map(i=>a.elements[i]-b.elements[i]));

function affine(m, sign=1) {
  const e = m?.elements;
  need(m?.isMatrix4 && e.length===16 && e.every(Number.isFinite) &&
    Math.max(Math.abs(e[3]),Math.abs(e[7]),Math.abs(e[11]),Math.abs(e[15]-1))<1e-12 &&
    Math.abs(m.determinant()-sign)<1e-6, 'affine-basis');
  return m;
}
export function fixed(m) {
  Object.freeze(m.elements);
  return Object.freeze(m);
}
export function inverse(m) {
  // The serialized CT frames are not exactly orthogonal. Never replace solve by transpose.
  const inv = m.clone().invert();
  need(error(mul(m,inv),new Matrix4())<1e-12, 'affine-inverse');
  return inv;
}

// A single pelvis body, two distinct output roles even when the two matrices coincide.
export function parent(side,world) {
  need(side==='L' || side==='R','parent-side');
  return Object.freeze({body:'pelvis',side,slot:side==='L'?127:128,world:fixed(affine(world).clone())});
}
function checked(p,side) {
  need(p?.body==='pelvis' && p.side===side && p.slot===(side==='L'?127:128),'parent-binding');
  return affine(p.world);
}

// U is the 3x3 *world* part of the producer's right baked femur. Translation is not an input.
export function rightLocal(right, socket, pivot, offset, columns) {
  need(Array.isArray(columns) && columns.length===9 && columns.every(Number.isFinite),'orientation-only');
  const [a,b,c,d,e,f,g,h,i] = columns;
  const u = affine(new Matrix4().set(a,d,g,0,b,e,h,0,c,f,i,0,0,0,0,1));
  const inv = inverse(linear(checked(right,'R')));
  const s = socket.clone().add(offset.clone().applyMatrix4(inv));
  return affine(mul(shift(s),inv,u,shift(pivot.clone().negate())));
}

// P*,Q* are independent of the motion under evaluation. J maps right to left child coordinates.
// Neither C nor the two mounts is recomputed from a moving parent or an observed left pose.
export function transport(rightRef,leftRef,rightMount,worldMirror,childMirror) {
  const p = checked(rightRef,'R'), q = checked(leftRef,'L');
  for (const m of [worldMirror,childMirror]) {
    need(error(mul(affine(m,-1),m),new Matrix4())<1e-12,'mirror-involution');
  }
  const C = fixed(mul(inverse(q),worldMirror,p)), invC = inverse(C);
  const invD = inverse(affine(rightMount));
  const leftMount = fixed(mul(C,rightMount,inverse(childMirror)));
  const rig = bindRig([
    {id:'pelvis',restWorld:q.toArray()},
    {id:'femur-l',parentId:'pelvis',restWorld:mul(q,leftMount).toArray()}
  ]);
  const invQ = inverse(q);
  need(error(rig.byId.get('femur-l').bind,leftMount)<1e-12,'left-mount');

  function solve(left,local) {
    need(arguments.length===2,'pose-sources');
    const world = checked(left,'L');
    const delta = mul(C,affine(local),invD,invC);
    const out = composeMatrixPose(rig,new Map([
      ['pelvis',mul(world,invQ).toArray()], ['femur-l',delta.toArray()]
    ]));
    const child = out.world.get('femur-l');
    need(out.status==='solved' && out.world.size===2 && error(out.world.get('pelvis'),world)<1e-12 &&
      error(child,mul(world,delta,leftMount))<1e-12,'core-composition');
    return fixed(affine(child));
  }
  return Object.freeze({C,leftMount,solve});
}
