import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {copyFile, mkdir, readFile, readdir, rename, writeFile} from 'node:fs/promises';
import {join, resolve} from 'node:path';
import {Matrix4} from '../opensim-lab/vendor/three-anatomy.mjs';

const [control, frontalFile, forefootFile, output] = process.argv.slice(2);
assert(output && resolve(control) !== resolve(output), 'Pass the e91dccb player, both Claude packages and a new output directory');
const digest = value => createHash('sha256').update(value).digest('hex');
const prefix = 'window.CT_REPLAY = ';
const motionPin = 'eff3b6d67f80fb3dfcd41ad074c641b1dcd732364b951946c144070d308aa687';
const frontalPin = '7bc6eb628f5d561e42abbee95fad95de659135cd7e666ef24c203a1d7c8b59c6';
const forefootPin = '13326654430230d051fb64c39b4f9877800179c92176550c667977a6cffb4a66';
const [source, frontalBytes, forefootBytes, previous, files] = await Promise.all([
  readFile(join(control, 'replay-data.js'), 'utf8'), readFile(frontalFile), readFile(forefootFile),
  readFile(join(control, 'mvp-report.json'), 'utf8').then(JSON.parse), readdir(control),
]);
assert.equal(digest(source), motionPin);
assert.equal(previous.motionSha256, motionPin);
assert.equal(digest(frontalBytes), frontalPin);
assert.equal(digest(forefootBytes), forefootPin);
assert(source.startsWith(prefix) && source.endsWith(';\n'));
const replay = JSON.parse(source.slice(prefix.length, -2));
const frontal = JSON.parse(frontalBytes);
const forefoot = JSON.parse(forefootBytes);
assert.equal(frontal.schema, 'claude-frontal-chain/1');
assert.deepEqual(frontal.t, replay.frames.map(frame => frame.t));
assert.equal(frontal.frames.length, replay.frames.length);
const indices = new Map(replay.meshes.map((mesh, i) => [mesh.id, i]));
const frontalSlots = frontal.meshIds.map(id => indices.get(id));
assert.equal(frontalSlots.length, 115);
assert.equal(new Set(frontalSlots).size, 115);
assert(frontalSlots.every(slot => Number.isInteger(slot) && replay.meshes[slot].id.startsWith('[')));
const footSlots = {right: [], left: []};
for (const [i, mesh] of replay.meshes.entries()) {
  if (mesh.group !== 'foot' || ['talus', 'calcaneus'].includes(mesh.geometry)) continue;
  assert(/^(navicular|cuboid|(?:medial|intermediate|lateral)_cuneiform|metatarsal_[1-5]|phalange_foot_[1-5])$/.test(mesh.geometry));
  footSlots[mesh.mirrorZ ? 'left' : 'right'].push(i);
}
assert.deepEqual(Object.values(footSlots).map(slots => slots.length), [15, 15]);
const mirror = new Matrix4().makeScale(1, 1, -1);
const right = new Matrix4().fromArray(forefoot.matrix_world_correction);
assert(Math.abs(right.determinant() - 1) < 1e-10);
const left = mirror.clone().multiply(right).multiply(mirror);
const footCorrections = new Map([...footSlots.right.map(i => [i, right]), ...footSlots.left.map(i => [i, left])]);
const frames = replay.frames.map((frame, i) => {
  const matrices = [...frame.matrices];
  const replacement = frontal.frames[i];
  assert.equal(replacement.length, frontalSlots.length);
  for (const [j, slot] of frontalSlots.entries()) {
    const values = replacement[j];
    assert(values.length === 16 && values.every(Number.isFinite));
    assert(Math.abs(new Matrix4().fromArray(values).determinant() - 1) < 1e-7);
    matrices[slot] = values;
  }
  for (const [slot, correction] of footCorrections) {
    matrices[slot] = new Matrix4().fromArray(matrices[slot]).premultiply(correction).toArray();
  }
  return {...frame, matrices};
});
assert.deepEqual(frames[0].matrices, frames.at(-1).matrices);
const floorShiftMm = 11.5;
const floorY = replay.floorY + floorShiftMm / 1000;
const motion = prefix + JSON.stringify({...replay, frames, floorY}) + ';\n';
const report = {...previous, mode: 'mvp11-frontal-chain-and-forefoot', motionSha256: digest(motion),
  frontalChainAndForefoot: {inputBuild: 'e91dccb109bcef1b7f5bbb61a1977845700087db', inputMotionSha256: motionPin,
    frontal: {commit: '738f3a0d66b277b3aa58cf4c9bc900a6239ab66b', sha256: frontalPin, meshCount: frontalSlots.length},
    forefoot: {commit: '86a8e460928eb1dd84c17bbb1f86dcbad890d24e', sha256: forefootPin, meshCountPerSide: 15,
      rightMatrix: right.toArray(), leftMatrix: left.toArray(), floorShiftMm, oldFloorY: replay.floorY, floorY}},
};
await mkdir(output, {recursive: true});
await Promise.all([
  ...files.filter(file => /^(?:ct-geometry-\d+\.js|index\.html|viewer\.js|three-offline\.js|THREE-MIT-LICENSE\.txt)$/.test(file))
    .map(file => copyFile(join(control, file), join(output, file))),
  writeFile(join(output, 'mvp-report.json'), JSON.stringify(report, null, 2) + '\n'),
  writeFile(join(output, 'replay-data.js.tmp'), motion),
]);
await rename(join(output, 'replay-data.js.tmp'), join(output, 'replay-data.js'));
console.log(JSON.stringify({motionSha256: report.motionSha256, ...report.frontalChainAndForefoot}, null, 2));
