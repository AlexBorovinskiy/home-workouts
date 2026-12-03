import test from 'node:test';
import assert from 'node:assert/strict';
import {
  contactMatricesFromTrack, contactModes, fitBoundedSoftContact,
  reportSoftContact, probeSoftContactSensitivity, softContactLimits, applySoftContactMorphology
} from './ct-soft-contact-stance.mjs';

const identity = [1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1];
const region = (id, bone, region = 'heel') => ({
  id, side: 'r', region, bone, meshScale: [1,1,1],
  normal: [0,-1,0], vertices: [[0,0,0],[.01,0,0],[0,0,.01]],
  thickness: .014, maxCompression: .5, thicknessSensitivityMm: [12,14,20]
});

function matrix(y, x = 0) {
  const result = identity.slice();
  result[12] = x;
  result[13] = y;
  return result;
}

test('removing a display mesh scale preserves orientation and world translation', () => {
  const r = {...region('r-heel', 'calcaneus'), meshScale: [2,3,4]};
  const raw = matrix(.03,.01).map((value, i) => i < 12 ? value*r.meshScale[Math.floor(i/4)] : value);
  assert.deepEqual(contactMatricesFromTrack([r], ['calcaneus'], [raw]), {calcaneus: matrix(.03,.01)});
  assert.throws(() => contactMatricesFromTrack([r], [], []), /Missing or invalid exact CT mesh matrix/);
});

test('one floor is chosen inside overlapping compression intervals and reports a residual outside them', () => {
  const regions = [region('r-heel','calcaneus'), region('r-mt1','medial','mt1')];
  const matrices = {calcaneus: matrix(.014), medial: matrix(.017)};
  const fitted = fitBoundedSoftContact(regions, matrices);
  const rows = reportSoftContact(regions, matrices, fitted.compression, fitted.floorY);
  assert.ok(Math.abs(fitted.floorY-.007)<1e-12);
  assert.ok(rows.every(r => Math.abs(r.soft.minGapMm)<1e-10));
  assert.ok(softContactLimits(rows).supportPass);
  const blocked = fitBoundedSoftContact(regions, {...matrices, medial: matrix(.027)});
  const blockedRows = reportSoftContact(regions, {...matrices, medial: matrix(.027)}, blocked.compression, blocked.floorY);
  assert.ok(Math.abs(softContactLimits(blockedRows).maxGapMm - 6) < 1e-10);
  assert.equal(softContactLimits(blockedRows).supportPass, false);
  assert.equal(softContactLimits(blockedRows).maxPenetrationMm, 0);
});

test('an unchanged floor reports unloaded penetration and paired horizontal center drift', () => {
  const regions = [region('r-heel','calcaneus')];
  const standing = contactModes(regions, {calcaneus: matrix(.0084)}, 0);
  assert.ok(Math.abs(standing.unloaded[0].soft.penetrationMm-5.6)<1e-10);
  assert.ok(Math.abs(standing.compressed[0].soft.minGapMm)<1e-10);
  for (const row of [standing.bone[0],standing.unloaded[0],standing.compressed[0]])
    assert.deepEqual(row.boneVerticesM, standing.bone[0].boneVerticesM);
  const moved = contactModes(regions, {calcaneus: matrix(.0084,.002)}, 0, undefined, standing);
  assert.ok(Math.abs(moved.compressed[0].driftMm-2)<1e-10);
  assert.ok(Math.abs(moved.compressed[0].boneDriftMm-2)<1e-10);
  assert.equal(probeSoftContactSensitivity(regions, {calcaneus: matrix(.0084)}, 0).length, 48);
});

test('bounded prior compression constrains the contact band without hiding penetration', () => {
  const r = region('r-heel','calcaneus');
  const matrices = {calcaneus: matrix(.008)};
  const options = {priorCompression: {'r-heel': .15}, maxCompressionStep: .01};
  const fixed = fitBoundedSoftContact([r], matrices, 0, options);
  assert.equal(fixed.compression['r-heel'], .16);
  assert.ok(fixed.residualMm[0] < -3);
});


test('fixed morphology is shared by side and the fitting floor need not saturate a pad', () => {
  const regions = [region('r-heel', 'right'), {...region('l-heel', 'left'), side: 'l'}];
  const patches = applySoftContactMorphology(regions, 'medial-thick');
  assert.deepEqual(patches.map(patch => patch.thickness), [.016, .016]);
  assert.deepEqual(regions.map(patch => patch.thickness), [.014, .014]);
  const matrices = {right: matrix(.016), left: matrix(.016)};
  const fitted = fitBoundedSoftContact(patches, matrices, undefined, {preferredCompression: {'r-heel': .4, 'l-heel': .4}});
  assert.ok(Math.abs(fitted.floorY - .0064) < 1e-10);
  assert.ok(Object.values(fitted.compression).every(c => Math.abs(c - .4) < 1e-10));
  assert.ok(fitted.residualMm.every(gap => Math.abs(gap) < 1e-10));
});
