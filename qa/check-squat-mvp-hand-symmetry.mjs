import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFile} from 'node:fs/promises';
import {join} from 'node:path';
import {MathUtils, Matrix4, Quaternion, Vector3} from '../opensim-lab/vendor/three-anatomy.mjs';

const [input, original, rightOnly, mirrored] = process.argv.slice(2);
assert(input && original && rightOnly && mirrored,
  'Pass the upper asset directory and the original, right-only and mirrored replay directories');
const json = (directory, file) => readFile(join(directory, file)).then(JSON.parse);
async function replay(directory) {
  const script = await readFile(join(directory, 'replay-data.js'), 'utf8');
  const prefix = 'window.CT_REPLAY = ';
  assert(script.startsWith(prefix) && script.endsWith(';\n'));
  return JSON.parse(script.slice(prefix.length, -2));
}
const [assets, baseline, unilateral, bilateral] = await Promise.all([
  json(input, 'upper-assets.json'), replay(original), replay(rightOnly), replay(mirrored),
]);
assert.deepEqual(unilateral.meshes, baseline.meshes);
assert.deepEqual(bilateral.meshes, baseline.meshes);
assert.equal(baseline.frames.length, 337);
const clock = ({frames}) => frames.map(({t, holdUntil}) => [t, holdUntil]);
assert.deepEqual(clock(unilateral), clock(baseline));
assert.deepEqual(clock(bilateral), clock(baseline));
const bottom = baseline.frames.findIndex(frame => frame.holdUntil !== undefined);
assert.equal(bottom, 168);

const sides = ['R', 'L'];
const landmarks = {wrist: 'A3L', palm: 'A4M3', thumbBase: 'A4M1', littleBase: 'A4M5', thumbTip: 'A6D1'};
const index = new Map(baseline.meshes.map(({id}, i) => [id, i]));
const centers = Object.fromEntries(await Promise.all(sides.flatMap(side =>
  Object.values(landmarks).map(async name => {
    const body = side + name;
    const row = assets.meshes.find(asset => asset.group === 'AAH' && asset.body === body);
    assert(row && index.has(row.id), `Missing ${body}`);
    const data = await readFile(join(input, row.positionsFile));
    assert.equal(createHash('sha256').update(data).digest('hex'), row.positionsSha256);
    const position = new Float32Array(data.buffer.slice(data.byteOffset, data.byteOffset + data.byteLength));
    assert.equal(position.length % 3, 0);
    const center = new Vector3();
    for (let i = 0; i < position.length; i += 3) {
      center.x += position[i];
      center.y += position[i + 1];
      center.z += position[i + 2];
    }
    return [body, {center: center.divideScalar(position.length / 3), index: index.get(row.id)}];
  }))));

const reflect = new Vector3(1, 1, -1);
function axes(frame, side) {
  const point = name => {
    const {index, center} = centers[side + landmarks[name]];
    const world = center.clone().applyMatrix4(new Matrix4().fromArray(frame.matrices[index]));
    return side === 'R' ? world : world.multiply(reflect);
  };
  const palm = point('palm');
  const longitudinal = palm.clone().sub(point('wrist')).normalize();
  const transverse = point('thumbBase').sub(point('littleBase'));
  transverse.addScaledVector(longitudinal, -transverse.dot(longitudinal)).normalize();
  return {longitudinal, transverse, thumb: point('thumbTip').sub(palm)};
}
function measure(frame) {
  const right = axes(frame, 'R');
  const left = axes(frame, 'L');
  const align = new Quaternion().setFromUnitVectors(left.longitudinal, right.longitudinal);
  const leftTransverse = left.transverse.clone().applyQuaternion(align);
  const palmRollDifferenceDeg = MathUtils.radToDeg(Math.atan2(
    right.longitudinal.dot(leftTransverse.clone().cross(right.transverse)),
    leftTransverse.dot(right.transverse),
  ));
  const thumbYmm = Object.fromEntries(sides.map(side => [
    side, 1000 * (side === 'R' ? right : left).thumb.y,
  ]));
  return {t: frame.t, palmRollDifferenceDeg, thumbYmm, thumbHeightDifferenceMm: thumbYmm.R - thumbYmm.L};
}

const rows = {};
for (const [name, data] of Object.entries({baseline, unilateral, bilateral})) {
  assert.deepEqual(data.frames.at(-1).matrices, data.frames[0].matrices);
  const samples = data.frames.map(measure);
  rows[name] = {
    bottom: samples[bottom],
    maximumAbsRollDifferenceDeg: Math.max(...samples.map(row => Math.abs(row.palmRollDifferenceDeg))),
    maximumAbsThumbHeightDifferenceMm: Math.max(...samples.map(row => Math.abs(row.thumbHeightDifferenceMm))),
    samples,
  };
}
console.log(JSON.stringify({
  sourceCommit: baseline.sourceCommit, frames: baseline.frames.length, bottom,
  convention: 'Left reflected in Z, palm axes aligned before measuring transverse roll. Thumb distal phalanx centroid relative to third metacarpal centroid in world Y.',
  comparisons: rows,
}, null, 2));
