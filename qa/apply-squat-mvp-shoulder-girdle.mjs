import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {copyFile, mkdir, readFile, readdir, writeFile} from 'node:fs/promises';
import {join, resolve} from 'node:path';
import {Matrix4} from '../opensim-lab/vendor/three-anatomy.mjs';
import {createCtThoraxReflection} from './ct-thorax-reflection.mjs';

const [control, packageFile, output] = process.argv.slice(2);
assert(control && packageFile && output, 'Pass the 11403d5 replay directory, the girdle JSON and an output directory');
assert.notEqual(resolve(control), resolve(output), 'Write the updated replay to a separate directory');
const digest = value => createHash('sha256').update(value).digest('hex');
const sourceBuild = '11403d58d124fa670062fe36a774a196150e58be';
const packageCommit = '3844e39a665f6ffedd9b9ff9f134deb3607e8290';
const sourceMotionSha256 = '89baef961b2b8d1e2c28bb820a23bf687db7a269df6aac951ee0ae7456b5554c';
const packageSha256 = 'ebfe88715c51fb82a4a82fbd743a981d2f9915f0ff3cfb96a4ad56a68e9fee06';
const prefix = 'window.CT_REPLAY = ';
const [script, bytes, report, entries] = await Promise.all([
  readFile(join(control, 'replay-data.js'), 'utf8'), readFile(packageFile),
  readFile(join(control, 'mvp-report.json')).then(JSON.parse), readdir(control),
]);
assert.equal(digest(script), sourceMotionSha256, 'Unexpected source replay');
assert.equal(digest(bytes), packageSha256, 'Unexpected shoulder girdle package');
assert(script.startsWith(prefix) && script.endsWith(';\n'));
const replay = JSON.parse(script.slice(prefix.length, -2));
const patch = JSON.parse(bytes);
assert.equal(patch.schema, 'claude-shoulder-girdle-matrices/1');
assert.equal(patch.mode, 'ghfit');
assert.equal(replay.meshes.length, 160);
assert.equal(replay.frames.length, 337);
assert.deepEqual(patch.t, replay.frames.map(frame => frame.t), 'Timeline mismatch');
assert.equal(patch.frames.length, replay.frames.length);

const index = new Map(replay.meshes.map((mesh, i) => [mesh.id, i]));
const slots = replay.meshes.filter(mesh => ['arm', 'hand', 'shoulder'].includes(mesh.group));
assert.equal(slots.length, 64);
assert.deepEqual(new Set(patch.meshIds), new Set(slots.map(mesh => mesh.id)), 'Patch must cover both arms and both girdles');
assert.equal(patch.meshIds.length, slots.length);
const deliveredIndices = new Map(patch.meshIds.map((id, i) => [id, i]));
const leftPairs = slots.filter(mesh => mesh.mirrorZ).map(mesh => {
  const right = index.get(mesh.geometry);
  assert(replay.meshes[right] && !replay.meshes[right].mirrorZ && deliveredIndices.has(mesh.geometry));
  return {left: index.get(mesh.id), right};
});
assert.equal(leftPairs.length, 32);
const sternum = replay.meshes.findIndex(mesh => mesh.id.startsWith('[') && JSON.parse(mesh.id)[2] === 'sternum');
assert(sternum >= 0);
const {normal, offset_m} = report.thoraxMirror.plane;
assert.deepEqual(patch.mirror_plane_row0, {normal, offset_m}, 'Thorax plane mismatch');
const reflectionAt = createCtThoraxReflection(replay.frames[0].matrices[sternum], patch.mirror_plane_row0);
const localMeshReflection = new Matrix4().makeScale(1, 1, -1);
let maxStandingResidual = 0;
let maxFormulaResidual = 0;
let maxDeterminantError = 0;
const frames = replay.frames.map((frame, i) => {
  const row = patch.frames[i];
  assert.equal(row.length, slots.length);
  const matrices = [...frame.matrices];
  for (const [j, id] of patch.meshIds.entries()) {
    const delivered = row[j];
    assert(delivered.length === 16 && delivered.every(Number.isFinite));
    assert(delivered[3] === 0 && delivered[7] === 0 && delivered[11] === 0 && delivered[15] === 1);
    maxDeterminantError = Math.max(maxDeterminantError, Math.abs(new Matrix4().fromArray(delivered).determinant() - 1));
    const at = index.get(id);
    if (i === 0) {
      maxStandingResidual = Math.max(maxStandingResidual, ...delivered.map((n, k) => Math.abs(n - matrices[at][k])));
    }
    matrices[at] = delivered;
  }
  const reflection = reflectionAt(frame.matrices[sternum]);
  for (const {left, right} of leftPairs) {
    const expected = reflection.clone().multiply(new Matrix4().fromArray(matrices[right]))
      .multiply(localMeshReflection).elements;
    maxFormulaResidual = Math.max(maxFormulaResidual, ...matrices[left].map((n, k) => Math.abs(n - expected[k])));
  }
  return {...frame, matrices};
});
assert(maxFormulaResidual < 1e-8, 'Left girdle differs from the moving thorax-plane reflection');
assert(maxStandingResidual < 1e-8, 'The package changed the standing pose');
assert(maxDeterminantError < 1e-8, 'Expected proper rigid transforms');
assert.deepEqual(frames[0].matrices, frames.at(-1).matrices, 'The replay must return exactly to standing');

const motion = prefix + JSON.stringify({...replay, frames}) + ';\n';
const geometry = entries.filter(file => /^ct-geometry-\d+\.js$/.test(file));
assert(geometry.length);
const files = ['index.html', 'viewer.js', 'three-offline.js', 'THREE-MIT-LICENSE.txt', ...geometry];
const resultReport = {
  ...report, mode: 'fitted-girdle-thorax-plane', motionSha256: digest(motion), maxDeterminantError,
  shoulderGirdle: {
    sourceBuild, sourceMotionSha256, packageCommit, packageSha256, packageSource: patch.source,
    changedMatricesPerFrame: slots.length, maxStandingResidual, maxFormulaResidual, packageChecks: patch.checks,
  },
};
await mkdir(output, {recursive: true});
await Promise.all([
  ...files.map(file => copyFile(join(control, file), join(output, file))),
  writeFile(join(output, 'replay-data.js'), motion),
  writeFile(join(output, 'mvp-report.json'), JSON.stringify(resultReport, null, 2) + '\n'),
]);
console.log(JSON.stringify(resultReport.shoulderGirdle, null, 2));
