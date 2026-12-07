import {MathUtils, Matrix4, Vector3} from '../opensim-lab/vendor/three-anatomy.mjs';
import {buildCtV5dR4JointOrder} from './ct-v5d-r4-spine.mjs';

const axialGroups = new Set(['CTNeck', 'CTThorax', 'CTSkull']);
const chestGroups = new Set(['CTShoulder', 'AAH']);
const spineBody = /^(lumbar[1-5]|thoracic(?:[1-9]|1[0-2])|cerv[1-7]|skull)$/;
const sagittalAxis = [0, 0, 1];
const matrix = value => new Matrix4().fromArray(value);

/** Rebase the solved visual cycle by adding a constant offset at each selected registered joint. */
export function applyCtV5dR5StandingPosture({track, topology, offsetsDeg, standingAxis = sagittalAxis}) {
  const order = buildCtV5dR4JointOrder(topology);
  const entries = track.meshKeys.map(key => JSON.parse(key));
  const bodyIndex = new Map(entries.flatMap(([group, , body], index) =>
    axialGroups.has(group) ? [[body, index]] : []));
  const standing = track.frames[0];
  const byJoint = new Map(order.map(joint => [joint.joint, joint]));
  const worldAxis = new Vector3().fromArray(standingAxis);
  if (!Number.isFinite(worldAxis.lengthSq()) || worldAxis.lengthSq() < 1e-12) {
    throw new Error('Expected a nonzero standing rotation axis');
  }
  const hinges = new Map();
  for (const [joint, degrees] of Object.entries(offsetsDeg)) {
    const row = byJoint.get(joint);
    if (!row || !spineBody.test(row.child) || !bodyIndex.has(row.parent) || !bodyIndex.has(row.child) ||
        !Number.isFinite(degrees) || standing.anchors?.[joint]?.length !== 3) {
      throw new Error('Invalid registered standing posture joint: ' + joint);
    }
    if (!degrees) continue;
    const parentIndex = bodyIndex.get(row.parent);
    const parentInverse = matrix(standing.matrices[parentIndex]).invert();
    const axis = worldAxis.clone().transformDirection(parentInverse);
    const pivot = new Vector3().fromArray(standing.anchors[joint]).applyMatrix4(parentInverse);
    const turn = new Matrix4().makeRotationAxis(axis, MathUtils.degToRad(degrees));
    turn.setPosition(pivot.clone().sub(pivot.clone().applyMatrix4(turn)));
    hinges.set(row.child, {parentIndex, pivot, turn});
  }
  if (!hinges.size) throw new Error('Expected at least one nonzero standing posture offset');

  let maxPivotErrorMm = 0;
  const frames = track.frames.map(frame => {
    const corrections = new Map();
    for (const {parent, child} of order) {
      const inherited = corrections.get(parent);
      const hinge = hinges.get(child);
      if (!hinge) {
        if (inherited) corrections.set(child, inherited);
        continue;
      }
      const pose = matrix(frame.matrices[hinge.parentIndex]);
      const worldPivot = hinge.pivot.clone().applyMatrix4(pose);
      const correction = pose.clone().multiply(hinge.turn).multiply(pose.invert());
      const fromParent = inherited ? worldPivot.clone().applyMatrix4(inherited) : worldPivot;
      if (inherited) correction.premultiply(inherited);
      maxPivotErrorMm = Math.max(maxPivotErrorMm, 1000 * worldPivot.clone().applyMatrix4(correction)
        .distanceTo(fromParent));
      corrections.set(child, correction);
    }
    const matrices = entries.map(([group, , body], i) => {
      const follows = chestGroups.has(group) ? 'sternum' : axialGroups.has(group) ? body : null;
      const correction = corrections.get(follows);
      return correction ? matrix(frame.matrices[i]).premultiply(correction).toArray() : frame.matrices[i];
    });
    const upper = corrections.get('sternum');
    return {...frame, matrices, upperMove: upper ?
      matrix(frame.upperMove).premultiply(upper).toArray() : frame.upperMove};
  });
  return {...track, frames, standingPosture: {
    offsetsDeg, maxPivotErrorMm, ...(standingAxis !== sagittalAxis && {standingAxis}),
  }};
}
