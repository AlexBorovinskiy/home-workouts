import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {copyFile, mkdir, readFile, readdir, writeFile} from 'node:fs/promises';
import {join, resolve} from 'node:path';
import {Matrix4, Vector3} from '../opensim-lab/vendor/three-anatomy.mjs';

const [control, packageFile, output] = process.argv.slice(2);
assert(control && packageFile && output, 'Pass the 66b7c24 replay directory, the thorax mirror JSON and an output directory');
assert.notEqual(resolve(control), resolve(output), 'Write the updated replay to a separate directory');
const digest = value => createHash('sha256').update(value).digest('hex');
const sourceBuild = '66b7c24e76d9ffd42097f18d51f06b22700e0e0b';
const packageCommit = 'db05b7bc5c001462623549be02f987c29991e55c';
const sourceMotionSha256 = '536cde17d6d98c928c5cddd6b0200673da39606d7fa29fb0e1ac845daf55a17e';
const packageSha256 = '0264e855c1c5df8e951608809f48a5dad04c0b530d3a050a7abd3342157c85b5';
const prefix = 'window.CT_REPLAY = ';
const [script, bytes, report, entries] = await Promise.all([
  readFile(join(control, 'replay-data.js'), 'utf8'), readFile(packageFile),
  readFile(join(control, 'mvp-report.json')).then(JSON.parse), readdir(control),
]);
assert.equal(digest(script), sourceMotionSha256, 'Unexpected source replay');
assert.equal(digest(bytes), packageSha256, 'Unexpected thorax mirror package');
assert(script.startsWith(prefix) && script.endsWith(';\n'));
const replay = JSON.parse(script.slice(prefix.length, -2));
const patch = JSON.parse(bytes);
assert.equal(patch.schema, 'claude-thorax-mirror/1');
assert.equal(replay.meshes.length, 160);
assert.equal(replay.frames.length, 337);
assert.deepEqual(patch.t, replay.frames.map(frame => frame.t), 'Timeline mismatch');
assert.equal(patch.frames.length, replay.frames.length);

const index = new Map(replay.meshes.map((mesh, i) => [mesh.id, i]));
const orderedIds = replay.meshes.filter(mesh => mesh.mirrorZ && ['arm', 'hand', 'shoulder'].includes(mesh.group))
  .map(mesh => mesh.id);
assert.equal(orderedIds.length, 32);
assert.deepEqual(new Set(patch.meshIds), new Set(orderedIds), 'Patch must cover exactly the left arm and girdle');
assert.equal(patch.meshIds.length, orderedIds.length);
const pairs = patch.meshIds.map(id => {
  const left = index.get(id);
  const right = index.get(replay.meshes[left].geometry);
  assert(replay.meshes[right] && !replay.meshes[right].mirrorZ, 'Missing the right-hand geometry donor');
  return {left, right};
});
const sternum = replay.meshes.findIndex(mesh => mesh.id.startsWith('[') && JSON.parse(mesh.id)[2] === 'sternum');
assert(sternum >= 0);

// The package fits the plane n·p = d in row 0. Carry it with the sternum.
const plane = patch.plane_world_row0;
const [x, y, z] = plane.normal;
assert(Math.abs(new Vector3(x, y, z).length() - 1) < 1e-10);
assert(Number.isFinite(plane.offset_m));
const d = plane.offset_m;
const worldReflection = new Matrix4().set(
  1 - 2 * x * x, -2 * x * y, -2 * x * z, 2 * d * x,
  -2 * y * x, 1 - 2 * y * y, -2 * y * z, 2 * d * y,
  -2 * z * x, -2 * z * y, 1 - 2 * z * z, 2 * d * z,
  0, 0, 0, 1,
);
const matrix = value => new Matrix4().fromArray(value);
const initialSternum = matrix(replay.frames[0].matrices[sternum]);
const localPlane = initialSternum.clone().invert().multiply(worldReflection).multiply(initialSternum);
const localMeshReflection = new Matrix4().makeScale(1, 1, -1);
let maxFormulaResidual = 0;
let maxDeterminantError = 0;
const frames = replay.frames.map((frame, i) => {
  const row = patch.frames[i];
  assert.equal(row.length, pairs.length);
  const chest = matrix(frame.matrices[sternum]);
  const reflection = chest.clone().multiply(localPlane).multiply(chest.invert());
  const matrices = [...frame.matrices];
  for (const [j, {left, right}] of pairs.entries()) {
    const delivered = row[j];
    assert(delivered.length === 16 && delivered.every(Number.isFinite));
    const expected = reflection.clone().multiply(matrix(frame.matrices[right])).multiply(localMeshReflection).elements;
    for (const [k, value] of delivered.entries()) {
      maxFormulaResidual = Math.max(maxFormulaResidual, Math.abs(value - expected[k]));
    }
    maxDeterminantError = Math.max(maxDeterminantError, Math.abs(matrix(delivered).determinant() - 1));
    matrices[left] = delivered;
  }
  return {...frame, matrices};
});
assert(maxFormulaResidual < 1e-8, 'The matrices do not match the moving thorax plane');
assert(maxDeterminantError < 1e-8, 'Expected proper rigid transforms');
assert.deepEqual(frames[0].matrices, frames.at(-1).matrices, 'The replay must return exactly to standing');

const motion = prefix + JSON.stringify({...replay, frames}) + ';\n';
const geometry = entries.filter(file => /^ct-geometry-\d+\.js$/.test(file));
assert(geometry.length);
const files = ['index.html', 'viewer.js', 'three-offline.js', 'THREE-MIT-LICENSE.txt', ...geometry];
const resultReport = {
  ...report, mode: 'thorax-plane', motionSha256: digest(motion), maxDeterminantError,
  thoraxMirror: {
    sourceBuild, sourceMotionSha256, packageCommit, packageSha256, plane,
    maxFormulaResidual, changedMatricesPerFrame: pairs.length, packageChecks: patch.checks,
  },
};
await mkdir(output, {recursive: true});
await Promise.all([
  ...files.map(file => copyFile(join(control, file), join(output, file))),
  writeFile(join(output, 'replay-data.js'), motion),
  writeFile(join(output, 'mvp-report.json'), JSON.stringify(resultReport, null, 2) + '\n'),
]);
console.log(JSON.stringify(resultReport.thoraxMirror, null, 2));
