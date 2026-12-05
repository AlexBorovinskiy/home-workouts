import test from 'node:test';
import assert from 'node:assert/strict';
import {Matrix4} from './.inputs/baseline/opensim-lab/vendor/three-anatomy.mjs';
import {createClosedChain, solveClosedChain} from './chain.mjs';

const identity = new Matrix4().toArray();
const set = {tibia: identity, fibula: identity, talus: identity, calcaneus: identity,
  navicular: identity, cuboid: identity, mt1: identity, mt5: identity};
const forefoot = new Matrix4().makeTranslation(.1, .003, .005).toArray();
const standing = Object.fromEntries(Object.keys(set).map(name => [name, forefoot]));
const anatomy = {
  donorZero: set, standing, floorY: 0,
  tibiaLandmarks: {distal: [0, 0, 0], proximal: [0, .4, 0]},
  landmarks: {
    heel: {bone: 'calcaneus', local: [0, 0, 0]},
    mt1: {bone: 'mt1', local: [.2, 0, -.05]},
    mt5: {bone: 'mt5', local: [.2, 0, .05]},
  },
};
const mechanism = {
  range: (_, joint) => joint === 'talocrural' ? [0, 4] : [0, 0],
  pose: ({talocrural}) => {
    const rotation = new Matrix4().makeRotationZ(talocrural * Math.PI / 180).toArray();
    return {talus: rotation, calcaneus: rotation, forefoot: rotation, fibula: identity};
  },
};

test('plants the actual archived forefoot when the calcaneus placement differs', () => {
  const localAnatomy = {...anatomy, standing: {...standing, calcaneus: identity}};
  const chain = createClosedChain({mechanism, side: 'r', anatomy: localAnatomy});
  const result = chain.pose([2, 0, 0], true);
  assert.deepEqual(result.matrices.navicular, forefoot);
  assert.deepEqual(result.matrices.cuboid, forefoot);
  assert.deepEqual(result.matrices.mt1, forefoot);
  assert.notDeepEqual(result.matrices.navicular, localAnatomy.standing.calcaneus);
  assert(result.forefootMatrixError < 1e-12);
  assert(Math.abs(result.shankInclinationDeg - 2) < 1e-12);
});

test('reports separate contiguous signed and triangle clearance limits', async () => {
  const geometry = {evaluate(matrices) {
    const angle = -Math.asin(matrices.tibia[1]) * 180 / Math.PI;
    return {gapsMm: {pair: 2.5 - angle}, anySurfaceIntersection: angle > 1.5};
  }};
  const result = await solveClosedChain({mechanism, side: 'r', anatomy, geometry});
  assert.equal(result.limits.absoluteSignedZero.ankleAdvanceDeg, 2);
  assert.equal(result.failures.absoluteSignedZero.ankleAdvanceDeg, 3);
  assert.equal(result.limits.triangleClear.ankleAdvanceDeg, 1);
  assert.equal(result.failures.triangleClear.ankleAdvanceDeg, 2);
  assert(result.rows.every(row => row.constraints && row.forefootMatrixError < 1e-12));
});

test('keeps negative initial gaps out of the absolute zero limit', async () => {
  const geometry = {evaluate(matrices) {
    const angle = -Math.asin(matrices.tibia[1]) * 180 / Math.PI;
    return {gapsMm: {pair: angle - 2}, anySurfaceIntersection: false};
  }};
  const result = await solveClosedChain({mechanism, side: 'r', anatomy, geometry});
  assert.equal(result.limits.absoluteSignedZero, null);
  assert.equal(result.failures.absoluteSignedZero.ankleAdvanceDeg, 0);
  assert(Math.abs(result.limits.fittedStandingSigned.ankleAdvanceDeg - 4) < 1e-8);
});

test('heel-height sensitivity preserves the forefoot pose and zero penetration threshold', async () => {
  const calcaneus = new Matrix4().fromArray(forefoot);
  calcaneus.elements[13] += .000175;
  const localAnatomy = {...anatomy, standing: {...standing, calcaneus: calcaneus.toArray()}};
  const geometry = {evaluate(matrices) {
    assert.deepEqual(matrices.navicular, forefoot);
    assert.deepEqual(matrices.mt1, forefoot);
    const angle = -Math.asin(matrices.tibia[1]) * 180 / Math.PI;
    return {gapsMm: {pair: 2.5 - angle}, anySurfaceIntersection: angle > 2.5};
  }};
  const request = {mechanism, side: 'r', anatomy: localAnatomy, geometry};
  const strict = await solveClosedChain(request);
  const sensitivity = await solveClosedChain({...request, heelToleranceMm: .5});
  assert.equal(strict.limits.absoluteSignedZero, null);
  assert.equal(sensitivity.limits.absoluteSignedZero.ankleAdvanceDeg, 2);
  const firstFailure = sensitivity.failures.absoluteSignedZero;
  assert.equal(firstFailure.ankleAdvanceDeg, 3);
  assert(firstFailure.constraints && firstFailure.gapsMm.pair < 0);
  assert.equal(strict.closingToleranceMm, sensitivity.closingToleranceMm);
  assert(Math.abs(strict.standingHeelErrorMm - sensitivity.standingHeelErrorMm) < 1e-12);
  assert(Math.abs(sensitivity.standingHeelErrorMm + .175) < 1e-12);
});
