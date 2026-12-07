import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {copyFile, mkdir, readFile, readdir, writeFile} from 'node:fs/promises';
import {join} from 'node:path';
import {Matrix4} from '../opensim-lab/vendor/three-anatomy.mjs';

const [control, moduleFile, output, mode] = process.argv.slice(2);
assert(control && moduleFile && output && ['native-girdle', 'mirrored-girdle'].includes(mode),
  'Pass the b57fb9a bundle, dafb624 matrices, the output directory and the girdle mode');
const controlBuild = 'b57fb9a0ae7f23ec92a85c5823fdbcf73d2de3f5';
const moduleCommit = 'dafb624356ba24063d092fe6748995f6ed613c68';
const digest = value => createHash('sha256').update(value).digest('hex');
const prefix = 'window.CT_REPLAY = ';
const [controlReplay, packageBytes, controlMetadata, entries] = await Promise.all([
  readFile(join(control, 'replay-data.js'), 'utf8'), readFile(moduleFile),
  readFile(join(control, 'mvp-report.json')).then(JSON.parse), readdir(control),
]);
assert.equal(digest(controlReplay), 'f461d6841151de2bae4ba1b2389573b738a56f289a7988159fc20ba5a161894c');
assert.equal(digest(packageBytes), '88fd389f34ef069574eea3dbd886d982a0d6f174f1782d0e1a3c67c182fd34bb');
assert(controlReplay.startsWith(prefix) && controlReplay.endsWith(';\n'));
const replay = JSON.parse(controlReplay.slice(prefix.length, -2));
const delivery = JSON.parse(packageBytes);
assert.equal(delivery.schema, 'claude-shoulder-girdle-matrices/1');
assert.equal(delivery.mode, 'ghfit');
assert.equal(replay.frames.length, 337);
assert.equal(replay.meshes.length, 160);
assert.deepEqual(delivery.t, replay.frames.map(frame => frame.t));
assert.equal(delivery.frames.length, replay.frames.length);

const deliveredIndex = new Map(delivery.meshIds.map((id, i) => [id, i]));
const slots = replay.meshes.map((mesh, i) => {
  if (!mesh.id.startsWith('[')) return null;
  const [group, side, body] = JSON.parse(mesh.id);
  return group === 'AAH' || group === 'CTShoulder' ? {i, mesh, group, side, body} : null;
});
const upper = slots.filter(Boolean);
assert.equal(upper.length, 64);
assert.equal(deliveredIndex.size, upper.length);
assert(upper.every(slot => deliveredIndex.has(slot.mesh.id)));
const replayIndex = new Map(upper.map(slot => [slot.mesh.id, slot.i]));
const right = new Map(upper.filter(slot => slot.side === 'right').map(slot => [slot.body.slice(1), slot]));
const mirrorSlots = new Map();
for (const slot of upper.filter(slot => slot.side === 'left')) {
  if (slot.group === 'CTShoulder' && mode === 'native-girdle') continue;
  const source = right.get(slot.body.slice(1));
  assert(source && source.group === slot.group && !source.mesh.mirrorZ);
  mirrorSlots.set(slot.i, source);
}
assert.equal(mirrorSlots.size, mode === 'native-girdle' ? 30 : 32);
const reflection = new Matrix4().makeScale(1, 1, -1);
let maxDeterminantError = 0;
const transformed = replay.frames.map((frame, i) => {
  const incoming = delivery.frames[i];
  assert.equal(incoming.length, upper.length);
  for (const [j, value] of incoming.entries()) {
    assert(value.length === 16 && value.every(Number.isFinite));
    assert(value[3] === 0 && value[7] === 0 && value[11] === 0 && value[15] === 1);
    maxDeterminantError = Math.max(maxDeterminantError, Math.abs(new Matrix4().fromArray(value).determinant() - 1));
    if (i === 0 || i === replay.frames.length - 1) {
      const expected = frame.matrices[replayIndex.get(delivery.meshIds[j])];
      assert(value.every((n, k) => Math.abs(n - expected[k]) < 1e-8), 'The module changed the standing pose');
    }
  }
  const matrices = frame.matrices.map((original, j) => {
    const slot = slots[j];
    if (!slot) return original;
    const mirror = mirrorSlots.get(j);
    const standing = i === 0 || i === replay.frames.length - 1;
    if (!mirror) return standing ? original : incoming[deliveredIndex.get(slot.mesh.id)];
    const source = standing ? frame.matrices[mirror.i] : incoming[deliveredIndex.get(mirror.mesh.id)];
    return new Matrix4().fromArray(source).premultiply(reflection).multiply(reflection).toArray();
  });
  return {...frame, matrices};
});
assert(maxDeterminantError < 1e-8);
assert.deepEqual(transformed[0].matrices, transformed.at(-1).matrices);
const meshes = replay.meshes.map((mesh, i) => {
  const mirror = mirrorSlots.get(i);
  return mirror ? {...mesh, geometry: mirror.mesh.geometry, mirrorZ: true} : mesh;
});
for (const [i, frame] of transformed.entries()) {
  for (const [j, mirror] of mirrorSlots) {
    const expected = new Matrix4().fromArray(frame.matrices[mirror.i]).premultiply(reflection).multiply(reflection).toArray();
    assert.deepEqual(frame.matrices[j], expected);
  }
  assert(frame.matrices.every((value, j) => slots[j] || value === replay.frames[i].matrices[j]));
}
const result = {...replay, meshes, frames: transformed};
const motion = prefix + JSON.stringify(result) + ';\n';
await mkdir(output, {recursive: true});
const geometry = entries.filter(file => /^ct-geometry-\d+\.js$/.test(file));
assert(geometry.length);
const copied = ['index.html', 'three-offline.js', 'THREE-MIT-LICENSE.txt', 'spine-flexed.json', 'spine-report.json', ...geometry];
const {bottomAppendages, maxArmClosureMm, ...controlReport} = controlMetadata;
const report = {
  ...controlReport, controlBuild, moduleCommit, packageSha256: digest(packageBytes), motionSha256: digest(motion),
  mode, frames: replay.frames.length, mirroredMeshes: mirrorSlots.size, moduleMeshes: upper.length,
  exactMirrorAndReturn: true, exactOtherMatrices: true, maxDeterminantError, moduleChecks: delivery.checks,
  inputAppendageDiagnostics: {bottomAppendages, maxArmClosureMm},
};
await Promise.all([
  ...copied.map(file => copyFile(join(control, file), join(output, file))),
  copyFile(new URL('../experiments/ankle-recalibration/replay/viewer.js', import.meta.url), join(output, 'viewer.js')),
  writeFile(join(output, 'replay-data.js'), motion),
  writeFile(join(output, 'mvp-report.json'), JSON.stringify(report, null, 2) + '\n'),
]);
console.log(JSON.stringify(report, null, 2));
