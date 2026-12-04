import * as THREE from '../opensim-lab/vendor/three-anatomy.mjs';
import {applyVisualLumbarFlexion} from './ct-visual-squat-lumbar.mjs';

const lumbarBodies = ['sacrum', 'lumbar5', 'lumbar4', 'lumbar3', 'lumbar2', 'lumbar1'];
const lumbarParents = new Map(lumbarBodies.slice(1).map((child, i) => [child, lumbarBodies[i]]));
const axialGroups = new Set(['CTNeck', 'CTThorax', 'CTSkull']);
const sternumGroups = new Set(['CTShoulder', 'AAH']);

/** Select the lumbar branch from the registered, parent-first core rig. */
export function ctBilateralLumbarJointOrder(jointOrder) {
  const branch = [];
  const seen = new Set();
  const affected = new Set();
  const core = jointOrder.filter(({source}) => source !== 'right' && source !== 'left');
  const bodies = new Set(core.map(({child}) => child));
  if (bodies.size !== core.length || new Set(core.map(({joint}) => joint)).size !== core.length) {
    throw Error('Repeated registered body or joint');
  }
  for (const row of core) {
    const {parent, child, joint} = row;
    if (!parent || !child || !joint || (bodies.has(parent) && !seen.has(parent)) ||
        (lumbarParents.has(child) && lumbarParents.get(child) !== parent)) {
      throw Error('Invalid parent-first lumbar joint order at ' + joint);
    }
    seen.add(child);
    if (child === 'lumbar5' || affected.has(parent)) {
      affected.add(child);
      branch.push(row);
    }
  }
  if (!lumbarBodies.slice(1).every(body => affected.has(body)) || !affected.has('sternum')) {
    throw Error('Incomplete registered lumbar and thorax chain');
  }
  return branch;
}

function readWorld(elements) {
  if (elements?.length !== 16 || !elements.every(Number.isFinite) ||
      [3, 7, 11].some(i => Math.abs(elements[i]) > 1e-10) || Math.abs(elements[15] - 1) > 1e-10) {
    throw Error('Invalid registered affine frame for lumbar replay');
  }
  return new THREE.Matrix4().fromArray(elements);
}

function layout(track, affected) {
  if (track?.version !== 1 || !track.rigReference ||
      new Set(track.meshKeys).size !== track.meshKeys?.length || track.frames?.length < 2) {
    throw Error('Expected the registered rigid axial CT track');
  }
  const slots = track.meshKeys.map(key => JSON.parse(key));
  const indices = (group, body) => slots.flatMap(([meshGroup, , meshBody], i) =>
    meshGroup === group && meshBody === body ? [i] : []);
  const sacrum = indices('CTNeck', 'sacrum');
  const pelvis = indices('CTPelvis', 'pelvis');
  if (sacrum.length !== 1 || pelvis.length !== 2 ||
      lumbarBodies.slice(1).some(body => indices('CTNeck', body).length !== 1)) {
    throw Error('Missing registered CT sacrum, lumbar chain or paired hip bones');
  }
  const changed = slots.map(([group, , body]) => {
    if (sternumGroups.has(group)) return 'sternum';
    return axialGroups.has(group) && affected.has(body) ? body : null;
  });
  return {sacrum: sacrum[0], pelvis, changed};
}

function sameFrame(a, b) {
  return a.length === b.length && a.every((values, i) =>
    values.length === b[i].length && values.every((value, j) => value === b[i][j]));
}

function worldCorrection(matrices, standingInverses, pelvis, sacrum) {
  const correctionFor = index => readWorld(matrices[index]).multiply(standingInverses.get(index));
  const correction = correctionFor(sacrum);
  const inverse = correction.clone().invert();
  for (const index of pelvis) {
    const residual = inverse.clone().multiply(correctionFor(index));
    if (residual.elements.some((value, i) => Math.abs(value - (i % 5 === 0 ? 1 : 0)) > 1e-7)) {
      throw Error('The archived sacrum and both hip bones must share the same rigid transport');
    }
  }
  return correction;
}

/**
 * Add a separate, procedural lumbar flexion track to the checked axial poses.
 * standingAnchorsM contains registered joint points in archived standing
 * world coordinates. The existing lumbar weights carry their descendants.
 */
export function buildCtBilateralLumbarTrack({
  rigidTrack, jointOrder, standingAnchorsM, maxFlexDeg = 2,
}) {
  if (!Number.isFinite(maxFlexDeg) || maxFlexDeg < 0) throw Error('Invalid requested lumbar flexion');
  const branch = ctBilateralLumbarJointOrder(jointOrder);
  const affected = new Set(branch.map(({child}) => child));
  const {sacrum, pelvis, changed} = layout(rigidTrack, affected);
  const readAnchor = joint => standingAnchorsM instanceof Map
    ? standingAnchorsM.get(joint) : standingAnchorsM?.[joint];
  const anchors = new Map(branch.map(({joint}) => {
    const point = readAnchor(joint);
    if (point?.length !== 3 || !point.every(Number.isFinite)) {
      throw Error('Missing registered standing anchor for ' + joint);
    }
    return [joint, new THREE.Vector3().fromArray(point)];
  }));
  const {frames, meshKeys} = rigidTrack;
  const first = frames[0];
  const last = frames.at(-1);
  if (first.ankleAdvanceDeg !== 0 || last.ankleAdvanceDeg !== 0 ||
      !sameFrame(first.matrices, last.matrices) ||
      frames.some(({t, ankleAdvanceDeg, lumbarFlexDeg = 0, matrices}, i) =>
        !Number.isFinite(t) || (i > 0 && t <= frames[i - 1].t) ||
        !Number.isFinite(ankleAdvanceDeg) || ankleAdvanceDeg < 0 ||
        lumbarFlexDeg !== 0 || matrices?.length !== meshKeys.length)) {
    throw Error('Expected exact standing and return in the rigid axial CT track');
  }
  const peak = Math.max(...frames.map(({ankleAdvanceDeg}) => ankleAdvanceDeg));
  if (maxFlexDeg > 0 && peak === 0) throw Error('Missing outward excursion in the rigid axial CT track');
  const standingInverses = new Map([sacrum, ...pelvis].map(index => [
    index, readWorld(first.matrices[index]).invert(),
  ]));
  const identity = new THREE.Matrix4();

  const candidate = frames.map(frame => {
    const lumbarFlexDeg = maxFlexDeg === 0 ? 0 : maxFlexDeg * frame.ankleAdvanceDeg / peak;
    if (lumbarFlexDeg === 0) return {...frame, lumbarFlexDeg, maxAttachmentErrorMm: 0};

    const sacrumDelta = worldCorrection(frame.matrices, standingInverses, pelvis, sacrum);
    const joints = new Map([...anchors].map(([joint, point]) => [
      joint, point.clone().applyMatrix4(sacrumDelta),
    ]));
    const moves = new Map([...affected].map(body => [body, identity]));
    moves.set('sacrum', sacrumDelta);
    const corrected = applyVisualLumbarFlexion(THREE, {moves, joints, upper: identity}, branch,
      lumbarFlexDeg * Math.PI / 180);
    const maxAttachmentErrorMm = 1000 * Math.max(...branch.map(({parent, child, joint}) => {
      const parentCorrection = affected.has(parent) ? corrected.moves.get(parent) : identity;
      return joints.get(joint).clone().applyMatrix4(parentCorrection)
        .distanceTo(joints.get(joint).clone().applyMatrix4(corrected.moves.get(child)));
    }));
    const matrices = frame.matrices.map((matrix, i) => changed[i]
      ? readWorld(matrix).premultiply(corrected.moves.get(changed[i])).toArray()
      : matrix);
    return {...frame, lumbarFlexDeg, maxAttachmentErrorMm, matrices};
  });
  return {
    ...rigidTrack, frames: candidate,
    lumbarFlexion: {maxDeg: maxFlexDeg, standingAnchorsM: Object.fromEntries(
      [...anchors].map(([joint, point]) => [joint, point.toArray()]),
    )},
  };
}
