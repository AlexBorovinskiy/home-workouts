import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import test from 'node:test';
import * as THREE from '../opensim-lab/vendor/three-anatomy.mjs';
import {
  ctAnkleProfile, ctAnkleRangeReport, ctCalibratedSubtalarMotion, ctFibulaMotion,
  ctFibulaResidual, ctSubtalarMotion, ctSubtalarProfile, ctTalocruralMotion,
  sampleCtAnkle, sampleCtSubtalarGlideMm,
} from './ct-ankle-motion.mjs';
import {closePlantedKnees, fitPlantedCtAnkle} from './ct-planted-ankle.mjs';

const pinned = {
  r: '5631e60bcab5c8186b220d9d4c0db75b56b2aeba06575011fdf42365593d2ea9',
  l: '0a7bc79f8f7b0adbc684f52747b3ae9315ea5f5f5cc77219f9a73d9c474e64a3',
};
const point = (...xyz) => new THREE.Vector3(...xyz);
const Y = point(0, 1, 0);
const Z = point(0, 0, 1);

test('fitting the coupled ankle preserves the absolute calcaneus transform', () => {
  const tibia = new THREE.Matrix4().makeRotationX(.67).setPosition(.12, -.4, .08);
  for (const side of ['r', 'l']) {
    const ankle = ctTalocruralMotion(THREE, side, 18.25).delta;
    const subtalar = ctCalibratedSubtalarMotion(THREE, side, -8.137);
    const calcaneus = tibia.clone().multiply(ankle).multiply(subtalar);
    const result = fitPlantedCtAnkle(THREE, {side, tibia, calcaneus});
    assert.equal(result.ankleDeg, 18.25);
    assert.ok(Math.abs(result.subtalarDeg + 8.137) < 1e-10);
    assert.ok(result.rotationErrorDeg < 1e-5);
    assert.equal(result.rotationLowerBoundDeg, 0);
    for (const [expected, actual] of [[tibia, result.tibia], [tibia.clone().multiply(ankle), result.talus]]) {
      assert.ok(expected.elements.every((value, i) => Math.abs(value - actual.elements[i]) < 1e-12));
    }
  }
});

test('the coupled ankle fit reports a bounded residual for an unsupported orientation', () => {
  const side = 'r';
  const tibia = new THREE.Matrix4();
  const ankleAxis = new THREE.Vector3().fromArray(ctAnkleProfile(side).axis);
  const calcaneus = new THREE.Matrix4().makeRotationAxis(ankleAxis, 50 * Math.PI / 180);
  const result = fitPlantedCtAnkle(THREE, {side, tibia, calcaneus});
  assert.equal(result.ankleDeg, 23);
  assert.ok(result.rotationLowerBoundDeg > 20);
  const predicted = result.talus.clone().multiply(ctCalibratedSubtalarMotion(THREE, side, result.subtalarDeg));
  assert.ok(predicted.elements.every((value, i) => Math.abs(value - calcaneus.elements[i]) < 1e-12));
});

test('paired knee hinges attach to one rigid pelvis with both shins held', () => {
  const hip = point(0, .45, 0), kneeAt = angle => new THREE.Matrix4().makeRotationX(angle * Math.PI / 180);
  const kneeDeg = 3;
  const shins = [-.10, .10].map(z => new THREE.Matrix4().makeTranslation(0, -.45, z));
  const previousHips = shins.map(shin => hip.clone().applyMatrix4(shin.clone().multiply(kneeAt(kneeDeg).invert())));
  const moved = shins[1].clone().setPosition(0, -.45005, .1007);
  const legs = [shins[0], moved].map(tibia => ({hip, tibia, kneeDeg, kneeAt, limits: [0, 120]}));
  const fit = closePlantedKnees(THREE, {previousHips, legs});
  assert.ok(fit && fit.maxHipAnchorErrorM < 1e-10);
  assert.ok(fit.pelvisTurnDeg < .2);
  for (const [i, leg] of legs.entries()) {
    assert.ok(leg.tibia.elements.every((value, j) =>
      Math.abs(value - fit.femurs[i].clone().multiply(kneeAt(fit.angles[i])).elements[j]) < 1e-12));
    assert.ok(point(.04, 0, 0).applyMatrix4(fit.femurs[i]).distanceTo(point(.04, 0, 0).applyMatrix4(leg.tibia)) < 1e-12);
  }
  assert.equal(closePlantedKnees(THREE, {previousHips, legs: legs.map(leg => ({...leg, limits: [3, 3]}))}), null);
});

test('preserves the frozen CT calibration and legacy interpolation at every quarter degree', () => {
  for (const side of ['r', 'l']) {
    const profile = ctAnkleProfile(side);
    assert.equal(createHash('sha256').update(JSON.stringify(profile)).digest('hex'), pinned[side]);
    assert.throws(() => { profile.knots[0][0] = 1; }, TypeError);
    const {range: [lo, hi], knots, residual} = profile;
    for (let degrees = lo; degrees <= hi; degrees += .25) {
      const i = Math.min(knots.length - 2, Math.floor(degrees - lo));
      const fraction = degrees - lo - i;
      const vector = values => new THREE.Vector3().fromArray(values);
      const legacy = vector(knots[i]).lerp(vector(knots[i + 1]), fraction)
        .add(vector(residual[i]).lerp(vector(residual[i + 1]), fraction)).multiplyScalar(.001);
      const actual = sampleCtAnkle(side, degrees);
      assert.deepEqual(actual.glide, legacy.toArray());
      assert.equal(actual.fibulaScale, residual[i][3] + fraction * (residual[i + 1][3] - residual[i][3]));
    }
    assert.equal(sampleCtAnkle(side, lo - 2e-6), null);
    assert.equal(sampleCtAnkle(side, hi + 2e-6), null);
    assert.deepEqual(sampleCtAnkle(side, hi + 2e-7), sampleCtAnkle(side, hi));
    assert.deepEqual(ctAnkleRangeReport(side).supportedAngleDeg, [lo, hi]);
    assert.deepEqual(ctAnkleRangeReport(side).neutralGlideM, [0, 0, 0]);
  }
  assert.equal(sampleCtAnkle('r', NaN), null);
  assert.throws(() => ctAnkleProfile('left'), /CT ankle side/);
});

test('talocrural motion retains the calibrated center with the legacy glide, and neutral stays identity', () => {
  for (const side of ['r', 'l']) {
    const zero = ctTalocruralMotion(THREE, side, 0);
    assert.ok(zero.delta.equals(new THREE.Matrix4()));
    const motion = ctTalocruralMotion(THREE, side, 14.75);
    assert.ok(motion.pivot.clone().applyMatrix4(motion.delta).distanceTo(motion.talarPivot) < 1e-12);
    const q = new THREE.Quaternion().setFromRotationMatrix(motion.delta);
    assert.ok(Math.abs(q.angleTo(new THREE.Quaternion()) * 180 / Math.PI - motion.angleDeg) < 1e-10);
    assert.ok(motion.axis.clone().applyQuaternion(q).distanceTo(motion.axis) < 1e-12);
    assert.equal(ctTalocruralMotion(THREE, side, 26), null);
  }
});

test('independent subtalar motion composes with the talocrural profile without changing it', () => {
  const talocrural = ctTalocruralMotion(THREE, 'r', 12);
  const pivot = point(.01, -.86, .02);
  const glide = point(.001, 0, 0);
  const subtalar = ctSubtalarMotion(THREE, {pivot, axis: Y, angleDeg: -15, glide});
  assert.ok(pivot.clone().applyMatrix4(subtalar).distanceTo(pivot.clone().add(glide)) < 1e-12);
  const calcaneus = talocrural.delta.clone().multiply(subtalar);
  assert.ok(pivot.clone().applyMatrix4(calcaneus).distanceTo(
    pivot.clone().add(glide).applyMatrix4(talocrural.delta)) < 1e-12);
  assert.ok(talocrural.delta.equals(ctTalocruralMotion(THREE, 'r', 12).delta));
});

test('calibrated subtalar motion preserves the archived glide and its own support', () => {
  const baseline = {
    r: 'fa0fedc8e855bb4a98024228f75a21518ed07d22e78dd90c84f25520a9ae0202',
    l: '425334408a4ece09a791cd343c569a844daeef56258cf9357cee6c499829ae35',
  };
  for (const side of ['r', 'l']) {
    const {center, range: [lo, hi]} = ctSubtalarProfile(side);
    const pivot = point(...center);
    const samples = [];
    for (let angle = lo; angle <= hi; angle += .25) {
      const glide = sampleCtSubtalarGlideMm(THREE, side, angle);
      samples.push(glide.toArray());
      const delta = ctCalibratedSubtalarMotion(THREE, side, angle);
      assert.ok(pivot.clone().applyMatrix4(delta).distanceTo(pivot.clone().addScaledVector(glide, .001)) < 1e-12);
    }
    assert.equal(createHash('sha256').update(JSON.stringify(samples)).digest('hex'), baseline[side]);
    assert.ok(ctCalibratedSubtalarMotion(THREE, side, 0).equals(new THREE.Matrix4()));
    assert.equal(ctCalibratedSubtalarMotion(THREE, side, lo - .25), null);
    assert.equal(ctCalibratedSubtalarMotion(THREE, side, hi + .25), null);
  }
});

test('fibular motion preserves its proximal landmark and introduces no offset at zero', () => {
  const head = point(.03, -.42, .18);
  const tip = point(.04, -.81, .19);
  const fixed = {side: 'r', head, tip, anterior: point(1, 0, 0), lateral: Z, fibulaScale: .75};
  const motion = ctFibulaMotion(THREE, {...fixed, degrees: 14});
  assert.ok(head.clone().applyMatrix4(motion).distanceTo(head) < 1e-12);
  assert.ok(tip.clone().applyMatrix4(motion).distanceTo(tip) > 1e-5);
  assert.ok(ctFibulaMotion(THREE, {...fixed, degrees: 0}).equals(new THREE.Matrix4()));
});

test('distal fibular compensation aims at the target while preserving proximal anchoring and length', () => {
  const head = point(.03, -.42, .18);
  const tip = point(.04, -.81, .19);
  const distalShift = point(.00038, .0001, -.00035);
  const motion = ctFibulaResidual(THREE, {head, tip, distalShift});
  const actual = tip.clone().applyMatrix4(motion);
  const target = tip.clone().add(distalShift).sub(head).setLength(head.distanceTo(tip)).add(head);
  assert.ok(head.clone().applyMatrix4(motion).distanceTo(head) < 1e-12);
  assert.ok(actual.distanceTo(target) < 1e-12);
  assert.ok(Math.abs(actual.distanceTo(head) - tip.distanceTo(head)) < 1e-12);
  assert.ok(ctFibulaResidual(THREE, {head, tip, distalShift: point(0, 0, 0)})
    .equals(new THREE.Matrix4()));
  assert.throws(() => ctFibulaResidual(THREE, {head, tip: head, distalShift}), /fibular landmark/);
});
