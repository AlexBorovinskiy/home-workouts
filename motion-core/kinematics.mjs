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
export function composePose(rig, deltasDeg) {
  const violations = [];
  for (const [id, value] of Object.entries(deltasDeg)) {
    const hinge = rig.joints.get(id)?.hinge;
    assert(hinge && Number.isFinite(value), `Invalid joint delta: ${id}`);
    const excessDeg = Math.max(hinge.minDeg - value, value - hinge.maxDeg, 0);
    if (excessDeg > 1e-9) violations.push({code: 'angle-limit', jointId: id, requestedDeg: value, excessDeg});
  }
  if (violations.length) return {status: 'infeasible', violations};

  const world = new Map(), moved = new Set();
  let maxPivotResidualMm = 0;
  for (const node of rig.byId.values()) {
    const angle = node.hinge ? deltasDeg[node.hinge.id] ?? 0 : 0;
    if (!node.parent || (!moved.has(node.parent.id) && angle === 0)) {
      world.set(node.id, node.neutral);
      continue;
    }
    const parent = world.get(node.parent.id);
    const pose = parent.clone();
    if (angle !== 0) {
      const {axis, pivot} = node.hinge;
      const turn = new Matrix4().makeRotationAxis(axis, MathUtils.degToRad(angle));
      turn.setPosition(pivot.clone().sub(pivot.clone().applyMatrix4(turn)));
      pose.multiply(turn);
    }
    pose.multiply(node.bind);
    if (node.hinge) {
      const fromParent = node.hinge.pivot.clone().applyMatrix4(parent);
      const fromChild = node.hinge.childPivot.clone().applyMatrix4(pose);
      maxPivotResidualMm = Math.max(maxPivotResidualMm, 1000 * fromParent.distanceTo(fromChild));
    }
    moved.add(node.id);
    world.set(node.id, pose);
  }
  return {status: 'solved', world, maxPivotResidualMm};
}
