import * as THREE from '../opensim-lab/vendor/three-anatomy.mjs';
import {fitFixedFootHipAnchors} from './ct-bilateral-hip-anchor.mjs';
import {ctKneeProfileRangeDeg, ctKneeTibia, ctPatellarTether} from './ct-knee-motion.mjs';

const sides = ['r', 'l'];
const rad = Math.PI / 180;
const matrix = elements => new THREE.Matrix4().fromArray(elements);
const vec = point => new THREE.Vector3(...point);
const matrixError = (a, b) => Math.max(...a.map((value, i) => Math.abs(value - b[i])));

function uniqueMeshIndex(keys, body) {
  const matches = keys.flatMap((key, index) => JSON.parse(key)[2] === body ? [index] : []);
  if (matches.length !== 1) throw Error(`Expected one CT mesh for ${body}`);
  return matches[0];
}

/** Restore the patellar tether after closing the hips with a fixed tibia. */
function completeLeg({side, source, study, hipCenter, frame, standing, closure}) {
  const femur = matrix(closure.femurMatrices[side]);
  const tibia = matrix(frame.jointMatrices[`tibia_${side}`]);
  const pelvis = matrix(closure.pelvisMatrix);
  const kneeDeg = source.heldKneeDeg + closure.addedKneeDeg;
  const angleRad = kneeDeg * rad;
  const pivot = vec(study.centerM);
  const axis = vec(study.axis);
  const expectedTibia = ctKneeTibia(THREE, {angleRad, femur, pivot, axis});
  const hingeMatrixError = matrixError(expectedTibia.elements, tibia.elements);
  const tether = ctPatellarTether(THREE, {side, angleRad, femur, tibia, axis});

  const femurRelative = pelvis.clone().invert().multiply(femur);
  const hipPoint = vec(hipCenter);
  const hipCenterErrorMm = 1000 * hipPoint.clone().applyMatrix4(femurRelative).distanceTo(hipPoint);
  const hipRotation = new THREE.Quaternion().setFromRotationMatrix(femurRelative).normalize();
  const tendonErrorMm = 1000 * tether.tendonLengthErrorM;
  if (hingeMatrixError > 1e-10 || hipCenterErrorMm > 1e-6 || tendonErrorMm > 1e-6) {
    throw Error(`Bilateral articulation attachment failed for ${side}`);
  }

  const matrices = frame.matrices.slice();
  const femurIndex = uniqueMeshIndex(source.meshKeys, `femur_${side}`);
  const patellaIndex = uniqueMeshIndex(source.meshKeys, `patella_${side}`);
  matrices[femurIndex] = femur.clone().multiply(matrix(study.meshes.femur.restToWorld)).toArray();
  matrices[patellaIndex] = tether.patella.clone().multiply(matrix(study.meshes.patella.restToWorld)).toArray();
  const fixedIndices = source.footMeshKeys.map(key => {
    const index = source.meshKeys.indexOf(key);
    if (index < 0 || matrixError(matrices[index], standing.matrices[index]) !== 0) {
      throw Error(`Fixed-foot mesh matrix changed for ${key}`);
    }
    return index;
  });
  if (new Set(fixedIndices).size !== 16) throw Error(`Expected 16 fixed CT foot meshes for ${side}`);

  const isStanding = frame.angleDeg === standing.angleDeg;
  const standingMeshError = isStanding ? Math.max(...matrices.map((m, i) => matrixError(m, standing.matrices[i]))) : null;
  if (isStanding && standingMeshError > 1e-8) throw Error(`CT standing no longer matches for ${side}`);
  return {
    ankleDeg: frame.angleDeg, kneeDeg, hingeMatrixError, tendonErrorMm, hipCenterErrorMm,
    hipRotation: hipRotation.toArray(), hipRotationDeg: hipRotation.angleTo(new THREE.Quaternion()) / rad,
    tendonAnchorsM: {tibia: tether.tibialAnchor.toArray(), patella: tether.patellarAnchor.toArray()},
    standingMeshError, matrices: isStanding ? standing.matrices : matrices,
  };
}

/** Generate sampled CT leg placements. Mesh clearance is checked in a separate pass. */
export function buildCtBilateralArticulation({planted, hip, knee, ankleAdvancesDeg, maxAddedKneeDeg}) {
  if (planted.rigReference !== hip.referenceSequence || planted.rigReference !== knee.referenceSequence) {
    throw Error('CT report registration references must match');
  }
  const hipCenters = Object.fromEntries(sides.map(side => [side, hip.sides[side].referenceCenterM]));
  const standing = Object.fromEntries(sides.map(side => {
    const history = planted.sides[side];
    return [side, history.samples.find(frame => frame.accepted && frame.angleDeg === history.standingAnkleDeg)];
  }));
  if (sides.some(side => !standing[side])) throw Error('Missing accepted CT standing samples');
  const kneeCapDeg = Math.min(maxAddedKneeDeg, ...sides.map(side => ctKneeProfileRangeDeg[1] - planted.sides[side].heldKneeDeg));

  const samples = ankleAdvancesDeg.map(ankleAdvanceDeg => {
    const frames = Object.fromEntries(sides.map(side => {
      const source = planted.sides[side];
      const frame = source.samples.find(row => row.accepted && row.angleDeg === source.standingAnkleDeg + ankleAdvanceDeg);
      if (!frame) throw Error(`Missing accepted CT sample for ${side} at +${ankleAdvanceDeg}°`);
      return [side, frame];
    }));
    const legs = Object.fromEntries(sides.map(side => [side, {
      femurMatrix: frames[side].jointMatrices[`femur_${side}`], kneeAxis: frames[side].kneeAxis,
    }]));
    const closure = fitFixedFootHipAnchors({hipsM: hipCenters, legs, maxAddedKneeDeg: kneeCapDeg});
    if (!closure.closed) return {ankleAdvanceDeg, ...closure};
    const completed = Object.fromEntries(sides.map(side => [side, completeLeg({
      side, source: planted.sides[side], study: knee.sides[side], hipCenter: hipCenters[side],
      frame: frames[side], standing: standing[side], closure,
    })]));
    const pelvis = matrix(closure.pelvisMatrix);
    const pelvisMatrices = Object.fromEntries(sides.map(side => [side,
      pelvis.clone().multiply(matrix(hip.sides[side].meshes.pelvis.restToWorld)).toArray(),
    ]));
    return {ankleAdvanceDeg, ...closure, pelvisMatrices, sides: completed};
  });
  return {
    version: 1, rigReference: planted.rigReference, kneeCapDeg, planeYM: planted.planeYM,
    meshKeys: Object.fromEntries(sides.map(side => [side, planted.sides[side].meshKeys])),
    footMeshKeys: Object.fromEntries(sides.map(side => [side, planted.sides[side].footMeshKeys])),
    samples,
  };
}
