import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {MathUtils, Vector3} from '../opensim-lab/vendor/three-anatomy.mjs';
import {bindCtLumbar, solveLumbarExercise} from './ct-lumbar.mjs';

const [neutralPath] = process.argv.slice(2);
assert(neutralPath, 'Usage: node motion-core/check.mjs NEUTRAL');
const read = file => readFile(file, 'utf8').then(JSON.parse);
const [neutral, registration, exercise, topology] = await Promise.all([
  read(neutralPath), read(new URL('./examples/ct-lumbar-registration-v1.json', import.meta.url)),
  read(new URL('./examples/lumbar-flexion.json', import.meta.url)),
  read(new URL('../unified-rig/topology.json', import.meta.url)),
]);
const baseline = bindCtLumbar(neutral, registration, topology);

function verifySolution(model, spec) {
  const result = solveLumbarExercise(model, spec);
  assert.equal(result.status, 'solved');
  const {frames, peakIndex} = result;
  const first = frames[0], peak = frames[peakIndex], last = frames.at(-1);
  assert.equal(peak.t, spec.phases.bendSeconds);
  assert.equal(peak.holdUntil, spec.phases.bendSeconds + spec.phases.holdSeconds);
  assert.equal(last.t, peak.holdUntil + spec.phases.returnSeconds);
  assert(frames.every((frame, i) => i === 0 || frame.t > frames[i - 1].t));
  for (const [id, world] of first.world) {
    assert.deepEqual(world.elements, model.rig.byId.get(id).neutral.elements);
    assert.deepEqual(last.world.get(id).elements, world.elements);
  }
  let maxAngleErrorDeg = 0;
  for (const [jointId, node] of model.rig.joints) {
    const worldParent = peak.world.get(node.parent.id);
    const worldChild = peak.world.get(node.id);
    const relativeCorrection = worldParent.clone().invert().multiply(worldChild).multiply(node.bind.clone().invert());
    const e = relativeCorrection.elements;
    const skew = new Vector3(e[6] - e[9], e[8] - e[2], e[1] - e[4]);
    const angle = MathUtils.radToDeg(Math.atan2(skew.dot(node.hinge.axis), e[0] + e[5] + e[10] - 1));
    maxAngleErrorDeg = Math.max(maxAngleErrorDeg, Math.abs(angle - spec.peakFlexionDeg * model.weights.get(jointId)));
  }
  assert(maxAngleErrorDeg < 1e-8);
  const maxPivotResidualMm = Math.max(...frames.map(frame => frame.maxPivotResidualMm));
  const maxSupportResidualMm = Math.max(...frames.map(frame => frame.maxSupportResidualMm));
  assert(maxPivotResidualMm < 1e-8 && maxSupportResidualMm < 1e-8);
  return {peak, report: {frames: frames.length, durationSeconds: last.t, peakFlexionDeg: peak.flexionDeg,
    maxAngleErrorDeg, maxPivotResidualMm, maxSupportResidualMm, exactReturn: true}};
}

const regular = verifySolution(baseline, exercise);
const changed = verifySolution(baseline, {...exercise, peakFlexionDeg: 11, sampleHz: 23,
  phases: {...exercise.phases, returnSeconds: 1.6}});
const skullId = neutral.meshes.find(mesh => mesh.id.startsWith('[') && JSON.parse(mesh.id)[2] === 'skull').id;
const skullM = result => new Vector3().setFromMatrixPosition(result.peak.world.get(skullId));
const changedPeakSkullMm = 1000 * skullM(changed).distanceTo(skullM(regular));
assert(changed.report.frames !== regular.report.frames && changedPeakSkullMm > 10);

const jointId = 'L3_L4_IVDjnt';
const baseNode = baseline.rig.joints.get(jointId);
const replacement = structuredClone(neutral);
replacement.meshes.find(mesh => mesh.id === baseNode.parent.id).rest[12] += .004;
const alternate = bindCtLumbar(replacement, registration, topology);
const movedNode = alternate.rig.joints.get(jointId);
const measuredWorldPivot = node => node.hinge.pivot.clone().applyMatrix4(node.parent.neutral);
const pivotTranslationMm = 1000 * measuredWorldPivot(movedNode).distanceTo(measuredWorldPivot(baseNode));
assert(Math.abs(pivotTranslationMm - 4) < 1e-8);
assert.notDeepEqual(baseNode.bind.elements, movedNode.bind.elements);
assert.notDeepEqual(baseNode.hinge.childPivot.toArray(), movedNode.hinge.childPivot.toArray());
const alternateSolution = verifySolution(alternate, exercise);
const changedNeutralPeakSkullMm = 1000 * skullM(alternateSolution).distanceTo(skullM(regular));
assert(changedNeutralPeakSkullMm > .01);

const changedRegistration = structuredClone(registration);
changedRegistration.joints[jointId].pivotParentM[0] += .002;
const remounted = bindCtLumbar(replacement, changedRegistration, topology);
const registeredPivotTranslationMm = 1000 * measuredWorldPivot(remounted.rig.joints.get(jointId))
  .distanceTo(measuredWorldPivot(movedNode));
assert(Math.abs(registeredPivotTranslationMm - 2) < 1e-7);
verifySolution(remounted, exercise);

const angleFailure = solveLumbarExercise(baseline, {...exercise, peakFlexionDeg: 18});
assert.equal(angleFailure.status, 'infeasible');
assert.equal(angleFailure.violations.length, baseline.weights.size);
assert(angleFailure.violations.every(row => row.code === 'angle-limit' && row.excessDeg > 0));
const pin = registration.supports['foot-r'];
const requested = new Vector3().fromArray(pin.pointLocalM).applyMatrix4(baseline.rig.byId.get(pin.linkId).neutral);
requested.y += .002;
const supportFailure = solveLumbarExercise(baseline, {...exercise,
  supports: [{id: 'foot-r', targetWorldM: requested.toArray()}, {id: 'foot-l'}]});
assert.equal(supportFailure.status, 'infeasible');
assert.equal(supportFailure.violations[0].code, 'support-position');
assert(Math.abs(supportFailure.violations[0].residualMm - 2) < 1e-8);
assert(!('frames' in angleFailure) && !('frames' in supportFailure));

console.log(JSON.stringify({reference: regular.report, changed: {...changed.report, changedPeakSkullMm},
  neutralReplacement: {...alternateSolution.report, pivotTranslationMm, changedNeutralPeakSkullMm, registeredPivotTranslationMm},
  negatives: {angleFailure, supportFailure}}, null, 2));
