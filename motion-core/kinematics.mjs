import assert from 'node:assert/strict';
import {MathUtils, Matrix4, Vector3} from '../opensim-lab/vendor/three-anatomy.mjs';

export function point(values, label) {
  assert(values?.length === 3 && values.every(Number.isFinite), `Invalid vector: ${label}`);
  return new Vector3().fromArray(values);
}

function rigidMatrix(values, label) {
  assert(values?.length === 16 && values.every(Number.isFinite), `Invalid matrix: ${label}`);
  const matrix = new Matrix4().fromArray(values);
  const x = new Vector3(), y = new Vector3(), z = new Vector3();
  matrix.extractBasis(x, y, z);
  assert(Math.max(...[3, 7, 11].map(i => Math.abs(values[i])), Math.abs(values[15] - 1),
    ...[x, y, z].map(axis => Math.abs(axis.lengthSq() - 1)), Math.abs(x.dot(y)), Math.abs(x.dot(z)),
    Math.abs(y.dot(z)), Math.abs(matrix.determinant() - 1)) < 1e-6, `Expected proper rigid matrix: ${label}`);
  return matrix;
}

/** Every link is ordered parent-first. All matrices and anchors use metres. */
export function bindRig(links) {
  const byId = new Map(), joints = new Map();
  for (const {id, restWorld, parentId, hinge} of links) {
    assert(typeof id === 'string' && !byId.has(id), `Duplicate or invalid link: ${id}`);
    const parent = parentId == null ? null : byId.get(parentId);
    assert(parentId == null || parent, `Missing earlier parent ${parentId} for ${id}`);
    const neutral = rigidMatrix(restWorld, id);
    const parentInverse = parent?.neutral.clone().invert();
    const bind = parentInverse ? parentInverse.multiply(neutral) : neutral.clone();
    const node = {id, parent, neutral, bind};
    if (hinge) {
      assert(parent && typeof hinge.id === 'string' && !joints.has(hinge.id), `Invalid hinge: ${hinge.id}`);
      const pivot = point(hinge.pivotParentM, hinge.id);
      const axis = point(hinge.axisParent, hinge.id);
      const [minDeg, maxDeg] = hinge.limitsDeg;
      assert(Math.abs(axis.lengthSq() - 1) < 1e-6 && Number.isFinite(minDeg) && Number.isFinite(maxDeg) &&
        minDeg <= 0 && maxDeg >= 0, `Invalid hinge axis or limits: ${hinge.id}`);
      const childPivot = pivot.clone().applyMatrix4(bind.clone().invert());
      node.hinge = {id: hinge.id, pivot, axis: axis.normalize(), childPivot, minDeg, maxDeg};
      joints.set(hinge.id, node);
    }
    byId.set(id, node);
  }
  return {byId, joints};
}

/** Positive degrees rotate about the supplied parent-local unit axis. */
export function composePose(rig, deltasDeg, compoundByLink = {}) {
  const compound = new Map();
  for (const [id, spec] of Object.entries(compoundByLink)) {
    const node = rig.byId.get(id);
    assert(node && !(node.hinge && Object.hasOwn(deltasDeg, node.hinge.id)), `Conflicting or unknown link: ${id}`);
    assert.deepEqual(Object.keys(spec).sort(), ['order', 'pivotParentM', 'rotvecParentDeg', 'translationParentM']);
    assert.equal(spec.order, 'rotate-then-translate');
    const pivot = point(spec.pivotParentM, id), shift = point(spec.translationParentM, id);
    const rotation = point(spec.rotvecParentDeg, id);
    const angle = rotation.length();
    assert(Number.isFinite(angle), `Invalid rotation magnitude: ${id}`);
    const delta = new Matrix4();
    if (angle) delta.makeRotationAxis(rotation.divideScalar(angle), MathUtils.degToRad(angle));
    delta.setPosition(pivot.clone().sub(pivot.clone().applyMatrix4(delta)).add(shift));
    compound.set(id, delta);
  }
  const violations = [];
  for (const [id, value] of Object.entries(deltasDeg)) {
    const hinge = rig.joints.get(id)?.hinge;
    assert(hinge && Number.isFinite(value), `Invalid joint delta: ${id}`);
    const excessDeg = Math.max(hinge.minDeg - value, value - hinge.maxDeg, 0);
    if (excessDeg > 1e-9) violations.push({code: 'angle-limit', jointId: id, requestedDeg: value, excessDeg});
  }
  if (violations.length) return {status: 'infeasible', violations};

  return forwardKinematics(rig, deltasDeg, compound);
}

/** Preserve measured near-rigid transforms through a matrix-to-matrix round trip. */
export function composeMatrixPose(rig, localDeltas) {
  assert(rig.joints.size === 0, 'Matrix samples require a rig without scalar hinges');
  const compound = new Map();
  for (const [id, values] of localDeltas) {
    assert(rig.byId.has(id), `Unknown link: ${id}`);
    compound.set(id, rigidMatrix(values, id));
  }
  return forwardKinematics(rig, {}, compound);
}

function forwardKinematics(rig, deltasDeg, compound) {
  const world = new Map(), moved = new Set();
  let maxPivotResidualMm = 0;
  for (const node of rig.byId.values()) {
    const angle = node.hinge ? deltasDeg[node.hinge.id] ?? 0 : 0;
    const delta = compound.get(node.id);
    if (!delta && !moved.has(node.parent?.id) && angle === 0) {
      world.set(node.id, node.neutral);
      continue;
    }
    const parent = world.get(node.parent?.id) ?? new Matrix4();
    const pose = parent.clone();
    if (delta) pose.multiply(delta);
    else if (angle !== 0) {
      const {axis, pivot} = node.hinge;
      const turn = new Matrix4().makeRotationAxis(axis, MathUtils.degToRad(angle));
      turn.setPosition(pivot.clone().sub(pivot.clone().applyMatrix4(turn)));
      pose.multiply(turn);
    }
    pose.multiply(node.bind);
    if (node.hinge) {
      const fromParent = node.hinge.pivot.clone();
      if (delta) fromParent.applyMatrix4(delta);
      fromParent.applyMatrix4(parent);
      const fromChild = node.hinge.childPivot.clone().applyMatrix4(pose);
      maxPivotResidualMm = Math.max(maxPivotResidualMm, 1000 * fromParent.distanceTo(fromChild));
    }
    moved.add(node.id);
    world.set(node.id, pose);
  }
  return {status: 'solved', world, maxPivotResidualMm};
}

/** Convert solver world transforms to bind-relative deltas before shared FK. */
export function composeWorldSample(rig, world) {
  const localDeltas = new Map();
  for (const node of rig.byId.values()) {
    const parentInverse = node.parent ? new Matrix4().fromArray(world[node.parent.id]).invert() : new Matrix4();
    const delta = parentInverse.multiply(new Matrix4().fromArray(world[node.id])).multiply(node.bind.clone().invert());
    localDeltas.set(node.id, delta.toArray());
  }
  return composeMatrixPose(rig, localDeltas);
}
