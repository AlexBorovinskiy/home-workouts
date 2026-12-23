// Diagnostic donor-body arithmetic only. No render IDs, neutral inferred from playback or scalar hinge.
import {Matrix4, Vector3} from '../../opensim-lab/vendor/three-anatomy.mjs';
import {bindRig, composeMatrixPose} from '../../motion-core/kinematics.mjs';

export function need(ok, reason) {
  if (!ok) throw new Error(reason);
}

function exact(obj, fields, error) {
  need(obj && Object.getPrototypeOf(obj) === Object.prototype &&
    Reflect.ownKeys(obj).length === fields.length && fields.every(k => Object.hasOwn(obj,k)), error);
}

function numbers(values, n) {
  need(Array.isArray(values) && values.length === n &&
    Array.from(values).every(Number.isFinite), 'finite-columns');
  return values;
}

const point = a => new Vector3().fromArray(numbers(a,3));
const translation = v => new Matrix4().makeTranslation(v.x,v.y,v.z);
const basis = m => m.clone().setPosition(0,0,0);
const close = (a,b) => a.distanceTo(b) < 1e-12;

function rotation(columns) {
  const [a,b,c,d,e,f,g,h,i] = numbers(columns,9);
  const matrix = new Matrix4().set(a,d,g,0, b,e,h,0, c,f,i,0, 0,0,0,1);
  const gram = matrix.clone().transpose().multiply(matrix);
  const identity = new Matrix4();
  need(Math.abs(matrix.determinant()-1) <= 1e-9 &&
    gram.elements.every((x,j) => Math.abs(x-identity.elements[j]) <= 1e-9), 'producer-rotation');
  return matrix;
}

function fixed(m) {
  need(m.elements.every(Number.isFinite), 'nonfinite-solution');
  Object.freeze(m.elements);
  return Object.freeze(m);
}

// P0 and F0 are the serialized native donor reference frames. They only
// define the internal bind, not the project's root or a replay registration.
export function donorLink(ref) {
  exact(ref, ['parent','child','side','units','layout','axes','pelvisRest','femurRest','p','f','c'], 'link-fields');
  need(ref.parent === 'pelvis' && ref.child === 'femur_r' && ref.side === 'r', 'body-side');
  need(ref.axes === '+X forward,+Y up,+Z right' && ref.units === 'm' && ref.layout === 'column-major',
    'link-frame');
  const rig = bindRig([
    {id:ref.parent, restWorld:numbers(ref.pelvisRest,16)},
    {id:ref.child, parentId:ref.parent, restWorld:numbers(ref.femurRest,16)}
  ]);
  const parent = rig.byId.get(ref.parent), child = rig.byId.get(ref.child);
  need(child.parent === parent && !parent.parent && rig.byId.size === 2 && !rig.joints.size, 'donor-link');
  const p = point(ref.p), f = point(ref.f), c = point(ref.c);
  need(close(p.clone().applyMatrix4(parent.neutral), c) &&
    close(f.clone().applyMatrix4(child.neutral), c), 'ct-local-points');
  const invP0 = parent.neutral.clone().invert(), invF0 = child.neutral.clone().invert();
  const invBind = child.bind.clone().invert(), restBasis = basis(child.neutral);

  return function compose(input) {
    exact(input, ['pelvisWorld','rotation','sideChange','center'], 'pose-sources');
    const {pelvisWorld:P} = input;
    need(P?.isMatrix4 && P.elements.every(Number.isFinite) && P.elements[3] === 0 &&
      P.elements[7] === 0 && P.elements[11] === 0 && P.elements[15] === 1, 'pelvis-columns');
    const U = rotation(input.rotation); // R(STANCE) R(W) R(Rf), world of the already-baked buffer
    const d = point(input.sideChange), right = point(input.center);
    need(Math.abs(d.x) < 1e-12 && Math.abs(d.y) < 1e-12 && right.z > 0, 'bilateral-axis');

    // Retain serialized bases. A transpose is not an inverse at donor precision.
    const invBasis = basis(P).invert();
    const relative = invBasis.clone().multiply(U);
    const socket = p.clone().add(d.clone().applyMatrix4(invBasis));
    const local = translation(socket).multiply(relative).multiply(restBasis)
      .multiply(translation(f.clone().negate()));
    const delta = local.clone().multiply(invBind);
    // Native core order: parentWorld * localDelta * bind. One source per body.
    const solved = composeMatrixPose(rig, new Map([
      ['pelvis',P.clone().multiply(invP0).toArray()], ['femur_r',delta.toArray()]
    ]));
    const placed = solved.world.get('pelvis'), body = solved.world.get('femur_r');
    need(solved.status === 'solved' && solved.world.size === 2 && placed && body &&
      placed.elements.every((v,i) => Math.abs(v-P.elements[i]) < 1e-12), 'parent-transfer');

    // F0 is already in the vertices of femur-r. Undo it exactly once at the body/buffer boundary.
    const baked = body.clone().multiply(invF0);
    const socketWorld = p.clone().applyMatrix4(P).add(d);
    const joint = f.clone().applyMatrix4(body), bufferPoint = c.clone().applyMatrix4(baked);
    const pivotMm = 1000*Math.max(joint.distanceTo(socketWorld), bufferPoint.distanceTo(socketWorld));
    const orientationError = Math.max(...basis(baked).elements.map((v,i) => Math.abs(v-U.elements[i])));
    need(pivotMm < 1e-9 && orientationError < 1e-12, 'ct-recomposition');
    // Independent lower centre is a residual only. It never corrects the welded parent.
    return Object.freeze({relative:fixed(relative), localBody:fixed(local), delta:fixed(delta),
      bodyWorld:fixed(body), bakedWorld:fixed(baked), pivotMm, orientationError,
      sourceCenterGapMm:1000*socketWorld.distanceTo(right)});
  };
}
