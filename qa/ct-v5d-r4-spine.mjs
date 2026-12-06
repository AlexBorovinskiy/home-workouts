import * as THREE from '../opensim-lab/vendor/three-anatomy.mjs';
import {ctBilateralLumbarJointOrder} from './ct-bilateral-lumbar-flex.mjs';
import {applyVisualLumbarFlexion} from './ct-visual-squat-lumbar.mjs';

const axialGroups = new Set(['CTNeck', 'CTThorax', 'CTSkull']);
const chestGroups = new Set(['CTShoulder', 'AAH']);
const includedGroups = new Set(['CTPelvis', ...axialGroups, ...chestGroups]);
const identity = new THREE.Matrix4();
const DEG = Math.PI / 180;

function readPoint(values, label) {
  if (!Array.isArray(values) || values.length !== 3 || !values.every(Number.isFinite)) {
    throw Error('Invalid 3D point: ' + label);
  }
  return new THREE.Vector3().fromArray(values);
}

function readMatrix(values, label) {
  if (!Array.isArray(values) || values.length !== 16 || !values.every(Number.isFinite) ||
      [3, 7, 11].some(i => Math.abs(values[i]) > 1e-10) || Math.abs(values[15] - 1) > 1e-10) {
    throw Error('Invalid column-major affine matrix: ' + label);
  }
  const matrix = new THREE.Matrix4().fromArray(values);
  if (Math.abs(matrix.determinant() - 1) > 1e-6) throw Error('Improper rigid transform: ' + label);
  return matrix;
}

function translation(point) {
  return new THREE.Matrix4().makeTranslation(point.x, point.y, point.z);
}

/** Use the same parent-first ordering as the live registered CT rig. */
export function buildCtV5dR4JointOrder(topology) {
  const joints = Array.isArray(topology) ? topology : topology?.joints;
  if (!Array.isArray(joints) || !joints.length) throw Error('Missing registered CT topology');
  const pending = joints.filter(({source}) => source !== 'right' && source !== 'left');
  const placed = new Set(['ground']);
  const order = [];
  while (pending.length) {
    const index = pending.findIndex(({parent}) => placed.has(parent));
    if (index < 0) throw Error('Disconnected registered CT topology');
    const [joint] = pending.splice(index, 1);
    if (placed.has(joint.child)) throw Error('Duplicate registered body: ' + joint.child);
    order.push(joint);
    placed.add(joint.child);
  }
  return order;
}

/** Registered donor-world placement of the right socket in the archived standing frame. */
export function ctV5dR4ArchivedHip(standingTrack, hipReport, side = 'r') {
  const reference = hipReport?.sides?.[side];
  const file = side === 'r' ? 'HIP_RIGHT.stl' : 'HIP_LEFT.stl';
  const index = standingTrack.meshKeys.findIndex(key => {
    const [group, , , , name] = JSON.parse(key);
    return group === 'CTPelvis' && name === file;
  });
  if (index < 0) throw Error('Missing right/left hip in the archived CT track: ' + file);
  const rest = readMatrix(reference?.meshes?.pelvis?.restToWorld, file + ' restToWorld');
  const standing = readMatrix(standingTrack.frames[0].matrices[index], file + ' standing');
  return readPoint(reference?.centerM, file + ' center')
    .applyMatrix4(rest.invert()).applyMatrix4(standing).toArray();
}

/** Recompose one shared pelvis and the lumbar descendants from any r4 control row. */
export function createCtV5dR4Spine({
  standingTrack, lumbarTrack, jointOrder, topology, donorToSym, rightHipArchiveM,
  leftHipArchiveM, pelvisShare = 0.95, includeAnchors = false,
}) {
  if (standingTrack?.version !== 1 || typeof standingTrack.rigReference !== 'string' ||
      !Array.isArray(standingTrack.meshKeys) || new Set(standingTrack.meshKeys).size !== standingTrack.meshKeys.length ||
      standingTrack.frames?.[0]?.matrices?.length !== standingTrack.meshKeys.length ||
      lumbarTrack?.rigReference !== standingTrack.rigReference ||
      !Number.isFinite(pelvisShare) || pelvisShare < 0.5 || pelvisShare > 1) {
    throw Error('Expected matching archived CT tracks and the r4 pelvis share interval 0.5–1');
  }
  const branch = ctBilateralLumbarJointOrder(jointOrder ?? buildCtV5dR4JointOrder(topology));
  const bodies = new Set(branch.map(({child}) => child));
  const toSym = readMatrix(donorToSym, 'donor-to-symmetric transform');
  const archivedHip = readPoint(rightHipArchiveM, 'archived right hip');
  const symHip = archivedHip.clone().applyMatrix4(toSym);
  const hipToOrigin = translation(symHip.clone().negate());
  const archivedLeftHip = leftHipArchiveM ? readPoint(leftHipArchiveM, 'archived left hip') : null;
  const archiveAnchors = lumbarTrack.lumbarFlexion?.standingAnchorsM;
  const anchors = new Map(branch.map(({joint}) => [joint, readPoint(archiveAnchors?.[joint], joint)]));
  const slots = [];
  for (const [index, key] of standingTrack.meshKeys.entries()) {
    const [group, , body, , , kind] = JSON.parse(key);
    if (!includedGroups.has(group)) continue;
    if (kind !== 'mesh') throw Error('Archive includes a non-surface upper-body slot: ' + key);
    const follows = chestGroups.has(group) ? 'sternum' : axialGroups.has(group) && bodies.has(body) ? body : null;
    slots.push({key, follows, matrix: readMatrix(standingTrack.frames[0].matrices[index], key)});
  }
  if (slots.length !== 118) throw Error('Expected 118 archived meshes for the upper body, sacrum and pelvis');

  function sample(row) {
    const {pelvis, t, hold_until, phase, direction, pelvis_drop_mm} = row;
    const hip = readPoint(pelvis?.hip_centre_right, 'r4 right hip');
    const trunkDeg = pelvis?.trunk_pitch_deg;
    const bounds = pelvis?.pelvis_pitch_deg_bounds;
    const pelvisPitchDeg = trunkDeg * pelvisShare;
    if (![t, pelvis_drop_mm, trunkDeg, pelvisPitchDeg, bounds?.[0], bounds?.[1]].every(Number.isFinite) ||
        pelvisPitchDeg < Math.min(...bounds) - 1e-10 || pelvisPitchDeg > Math.max(...bounds) + 1e-10) {
      throw Error('Invalid r4 timing, trunk target or pelvic bound at ' + t);
    }
    const lumbarFlexDeg = trunkDeg - pelvisPitchDeg;
    const excursion = translation(hip).multiply(new THREE.Matrix4().makeRotationZ(-pelvisPitchDeg * DEG)).multiply(hipToOrigin);
    const pelvisMove = excursion.clone().multiply(toSym);
    const nominalAnchors = new Map([...anchors].map(([joint, point]) => [joint, point.clone().applyMatrix4(pelvisMove)]));
    const moves = new Map([...bodies].map(body => [body, identity]));
    // The hinges follow symmetric world +Z. The donor alignment is already applied to the anchor coordinates.
    moves.set('sacrum', excursion);
    const bent = applyVisualLumbarFlexion(THREE, {moves, joints: nominalAnchors, upper: identity}, branch, lumbarFlexDeg * DEG);
    const segmentMoves = new Map([...bodies].map(body => [body, bent.moves.get(body).clone().multiply(pelvisMove)]));
    const upperMove = segmentMoves.get('sternum');
    const matrices = slots.map(({follows, matrix}) =>
      (follows ? segmentMoves.get(follows) : pelvisMove).clone().multiply(matrix).toArray());
    let maxAttachmentErrorMm = 0;
    for (const {parent, child, joint} of branch) {
      const base = anchors.get(joint);
      const fromParent = base.clone().applyMatrix4(segmentMoves.get(parent) ?? pelvisMove);
      const fromChild = base.clone().applyMatrix4(segmentMoves.get(child));
      maxAttachmentErrorMm = Math.max(maxAttachmentErrorMm, 1000 * fromParent.distanceTo(fromChild));
    }
    const rightHipErrorMm = archivedHip.clone().applyMatrix4(pelvisMove).distanceTo(hip) * 1000;
    const leftHipErrorMm = archivedLeftHip ? archivedLeftHip.clone().applyMatrix4(pelvisMove)
      .distanceTo(readPoint(pelvis.hip_centre_left, 'r4 left hip')) * 1000 : undefined;
    const frame = {t, phase, direction, pelvisDropMm: pelvis_drop_mm, pelvisPitchDeg, lumbarFlexDeg, trunkDeg,
      pelvisMove: pelvisMove.toArray(), upperMove: upperMove.toArray(), matrices, maxAttachmentErrorMm, rightHipErrorMm};
    if (leftHipErrorMm !== undefined) frame.leftHipErrorMm = leftHipErrorMm;
    if (hold_until !== undefined) frame.holdUntil = hold_until;
    if (includeAnchors) frame.anchors = Object.fromEntries([...bent.joints].map(([joint, point]) => [joint, point.toArray()]));
    return frame;
  }

  return {version: 1, rigReference: standingTrack.rigReference, pelvisShare,
    anchorCount: anchors.size, meshKeys: slots.map(({key}) => key), sample};
}

/** Build the exact r4 browser/QA track on the source frame times and hold interval. */
export function buildCtV5dR4Spine({source, ...options}) {
  if (source?.schema?.name !== 'claude-squat-frames/1' || ![4, 5].includes(source.schema.revision) ||
      !Array.isArray(source.frames) || source.frames.length !== 337) throw Error('Expected a 337-frame Claude squat source');
  const {sample, ...contract} = createCtV5dR4Spine(options);
  const frames = source.frames.map((row, i) => {
    if ((i > 0 && row.t <= source.frames[i - 1].t) ||
        (row.hold_until !== undefined && !(row.t < row.hold_until && row.hold_until < source.frames[i + 1]?.t))) {
      throw Error('Invalid r4 source interval at row ' + i);
    }
    return sample(row);
  });
  const first = frames[0], last = frames.at(-1);
  if (first.t !== 0 || last.t !== 4.5 || first.pelvisDropMm !== 0 || last.pelvisDropMm !== 0 ||
      first.matrices.some((row, i) => row.some((value, j) => value !== last.matrices[i][j]))) {
    throw Error('The r4 spine track must return exactly to standing at 4.5 s');
  }
  return {...contract, frames};
}
