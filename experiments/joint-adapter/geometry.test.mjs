import assert from 'node:assert/strict';
import test from 'node:test';
import {BoxGeometry, Matrix4} from 'three';
import {createGeometryMetrics, mirrorGeometryPositions} from './geometry.mjs';

const names = ['tibia', 'fibula', 'talus', 'calcaneus', 'navicular', 'cuboid'];
const pose = (x, y, z) => new Matrix4().makeTranslation(x, y, z).toArray();
function fixture() {
  const box = new BoxGeometry(.008, .010, .010).toNonIndexed();
  box.translate(0, -.52, 0);
  const local = box.getAttribute('position').array.slice();
  box.dispose();
  const positions = Object.fromEntries(names.map(name => [name, local]));
  const donorZero = {
    tibia: pose(-.009, 0, 0),
    fibula: pose(.009, 0, 0),
    talus: pose(0, 0, 0),
    calcaneus: pose(0, -.012, 0),
    navicular: pose(.009, -.009, 0),
    cuboid: pose(-.009, -.009, 0),
  };
  return {positions, donorZero};
}

test('gap sign, penetration and complete triangle counts agree for separated and overlapping boxes', () => {
  const input = fixture();
  const metrics = createGeometryMetrics(input);
  try {
    const clear = metrics.evaluate(input.donorZero);
    assert.ok(clear.gapsMm.tibia > 0);
    assert.equal(clear.penetrationMm.tibia, 0);
    assert.equal(clear.triangleIntersections.tibia, 0);
    const overlap = metrics.evaluate({...input.donorZero, tibia: pose(-.006, .001, .001)});
    assert.ok(overlap.gapsMm.tibia < 0);
    assert.equal(overlap.penetrationMm.tibia, -overlap.gapsMm.tibia);
    assert.ok(overlap.triangleIntersections.tibia > 0);
    assert.equal(overlap.directionCounts.tibia[0], overlap.directionCounts.tibia[1]);
    const noTriangle = metrics.evaluate(input.donorZero, {intersections: false});
    assert.deepEqual(noTriangle.gapsMm, clear.gapsMm);
    assert.equal(noTriangle.triangleIntersections, null);
  } finally { metrics.dispose(); }
});

test('mirroring both geometry and poses preserves signed gaps when faces are reversed', () => {
  const original = fixture();
  const reflection = new Matrix4().makeScale(1, 1, -1);
  const world = {...original.donorZero, tibia: pose(-.006, .001, .001)};
  const mirrorMatrices = input => Object.fromEntries(Object.entries(input).map(([name, values]) => [
    name, reflection.clone().multiply(new Matrix4().fromArray(values)).multiply(reflection).toArray(),
  ]));
  const mirrorMeshes = reverseWinding => Object.fromEntries(Object.entries(original.positions).map(([name, values]) => [
    name, mirrorGeometryPositions(values, {reverseWinding}),
  ]));
  const donorZero = mirrorMatrices(original.donorZero);
  const right = createGeometryMetrics(original);
  const left = createGeometryMetrics({positions: mirrorMeshes(true), donorZero});
  try {
    const comparison = right.evaluate(world);
    const reflected = left.evaluate(mirrorMatrices(world));
    for (const pair of Object.keys(comparison.gapsMm)) {
      assert.ok(Math.abs(comparison.gapsMm[pair] - reflected.gapsMm[pair]) < 1e-10);
      assert.equal(comparison.triangleIntersections[pair], reflected.triangleIntersections[pair]);
    }
    assert.throws(() => createGeometryMetrics({positions: mirrorMeshes(false), donorZero}), /outward winding/);
    assert.throws(() => right.evaluate({...world, tibia: reflection.toArray()}), /proper pose rotation/);
  } finally {
    right.dispose();
    left.dispose();
  }
});
