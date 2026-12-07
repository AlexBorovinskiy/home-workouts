import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {copyFile, mkdir, readFile, readdir, rename, writeFile} from 'node:fs/promises';
import {join, resolve} from 'node:path';
import {MathUtils, Matrix4, Vector3} from '../opensim-lab/vendor/three-anatomy.mjs';
import {applyCtV5dR5StandingPosture} from './ct-v5d-r5-standing-posture.mjs';

const [control, spineFile, retractionFile, zeroFile, output, refinement] = process.argv.slice(2);
assert(control && spineFile && retractionFile && zeroFile && output,
  'Pass the 50cd302 player, registered spine track, Claude package, its zero-retraction export and an output directory');
assert.notEqual(resolve(control), resolve(output));
assert(refinement === undefined || refinement === '--claude-refinement-7488347168');
const sourceBuild = '50cd3022827bea6c2a9c40928f3bd09bcb4e7f62';
const sourceMotionSha256 = '117c955a0df66455ca261d82bb832eaf5c9b5121dbbafc37b92e43c948b6ec08';
const packageCommit = 'b06bc4b5bc0092794b45d995f09e40c64020ce6c';
const packageSha256 = '51624b16eabc5b6d7ccb9978b8942c25c92427476950275ddc70824cde6e2dbb';
const zeroPackageSha256 = '8364c4e7d7aba6535f29a9b6869248ab1239f032a83fc0ee8dffc6c218ec79d7';
const digest = value => createHash('sha256').update(value).digest('hex');
const parse = bytes => JSON.parse(bytes.toString('utf8'));
const prefix = 'window.CT_REPLAY = ';
const matrix = value => new Matrix4().fromArray(value);
const [script, registeredBytes, packageBytes, zeroBytes, previous, files, topology, viewer] = await Promise.all([
  readFile(join(control, 'replay-data.js'), 'utf8'), readFile(spineFile), readFile(retractionFile), readFile(zeroFile),
  readFile(join(control, 'mvp-report.json')).then(parse), readdir(control),
  readFile(new URL('../unified-rig/topology.json', import.meta.url)).then(parse),
  readFile(join(control, 'viewer.js'), 'utf8'),
]);
assert.equal(digest(script), sourceMotionSha256);
assert.equal(previous.motionSha256, sourceMotionSha256);
assert.equal(digest(registeredBytes), 'afe88bbcad49a35b915d9396503c205af2bfbd8412bfcbe1ef46d154f0497726');
assert.equal(digest(packageBytes), packageSha256);
assert.equal(digest(zeroBytes), zeroPackageSha256);
assert(script.startsWith(prefix) && script.endsWith(';\n'));

const replay = JSON.parse(script.slice(prefix.length, -2));
const spine = parse(registeredBytes);
const retraction = parse(packageBytes);
const zero = parse(zeroBytes);
const times = replay.frames.map(frame => frame.t);
assert.equal(times.length, 337);
assert.deepEqual(spine.frames.map(frame => frame.t), times);
for (const pack of [retraction, zero]) {
  assert.equal(pack.schema, 'claude-shoulder-girdle-matrices/1');
  assert.deepEqual(pack.t, times);
  assert.equal(pack.frames.length, times.length);
}
const index = new Map(replay.meshes.map((mesh, i) => [mesh.id, i]));
const packageMeshIds = replay.meshes.filter(mesh => ['arm', 'hand', 'shoulder'].includes(mesh.group)).map(mesh => mesh.id);
assert.equal(packageMeshIds.length, 64);
assert.deepEqual([...retraction.meshIds].sort(), packageMeshIds.sort());
assert.deepEqual(zero.meshIds, retraction.meshIds);
const girdleSlots = retraction.meshIds.map(id => index.get(id));
const axialGroups = new Set(['CTNeck', 'CTThorax', 'CTSkull']);
const bodySlot = new Map(spine.meshKeys.flatMap((id, i) => {
  const [group, , body] = JSON.parse(id);
  return axialGroups.has(group) ? [[body, i]] : [];
}));
const slots = spine.meshKeys.map(id => index.get(id));
assert(slots.every(Number.isInteger) && new Set(slots).size === 118);
const offsetsDeg = {L1_L2_IVDjnt: 1, T12_L1_IVDjnt: 1};
for (let upper = 11; upper >= 4; upper--) offsetsDeg[`T${upper}_T${upper + 1}_IVDjnt`] = 1.5;
if (refinement) {
  delete offsetsDeg.T11_T12_IVDjnt;
  offsetsDeg.T3_T4_IVDjnt = 1.5;
  offsetsDeg.auxt1jnt = 1;
  offsetsDeg.aux7jnt = 1;
  offsetsDeg.aux6jnt = 1;
  offsetsDeg.aux1jnt = -3;
}

const anchors = {...spine.frames[0].anchors};
for (const joint of Object.keys(offsetsDeg)) {
  const {parent} = topology.joints.find(row => row.joint === joint);
  const slot = bodySlot.get(parent);
  assert(Number.isInteger(slot));
  // Carry the original joint point with its parent from the CT registration to the frontal stance.
  anchors[joint] = new Vector3().fromArray(anchors[joint])
    .applyMatrix4(matrix(spine.frames[0].matrices[slot]).invert())
    .applyMatrix4(matrix(replay.frames[0].matrices[slots[slot]])).toArray();
}

const fadeDepthFraction = 0.6;
const peak = Math.max(...replay.frames.map(frame => frame.pelvisDropMm));
const normalizedDepth = replay.frames.map(frame => frame.pelvisDropMm / (fadeDepthFraction * peak));
const weightAtFrame = i => {
  const x = Math.min(1, Math.max(0, normalizedDepth[i]));
  return x < 1 ? 1 - x ** 3 * (10 + x * (-15 + 6 * x)) : 0;
};
const packaged = replay.frames.map((frame, i) => {
  const a = retraction.frames[i], b = zero.frames[i];
  assert.equal(a.length, girdleSlots.length);
  assert.equal(b.length, girdleSlots.length);
  if (normalizedDepth[i] >= 1) {
    for (const [j, values] of a.entries()) {
      assert(values.every((value, k) => Math.abs(value - b[j][k]) <= 2e-9), 'Retraction still present in a deep frame');
    }
    return frame.matrices;
  }
  const matrices = [...frame.matrices];
  // The exporter also re-aims the arm with zero retraction. Transfer only the change from the zero export.
  for (const [j, slot] of girdleSlots.entries()) {
    matrices[slot] = matrix(a[j]).multiply(matrix(b[j]).invert()).multiply(matrix(matrices[slot])).toArray();
  }
  return matrices;
});
const track = {...spine, frames: spine.frames.map((frame, i) => ({...frame,
  matrices: slots.map(j => packaged[i][j]), ...(i === 0 && {anchors}),
}))};
const corrected = applyCtV5dR5StandingPosture({track, topology, offsetsDeg, weightAtFrame});
assert(corrected.standingPosture.maxPivotErrorMm < 1e-8);
const pitchDelta = (i, body) => {
  const slot = bodySlot.get(body);
  const change = matrix(corrected.frames[i].matrices[slot]).multiply(matrix(track.frames[i].matrices[slot]).invert());
  return MathUtils.radToDeg(Math.atan2(change.elements[4], change.elements[5]));
};
const frames = replay.frames.map((frame, i) => {
  if (!weightAtFrame(i)) return frame;
  const matrices = [...frame.matrices];
  for (const [j, slot] of slots.entries()) matrices[slot] = corrected.frames[i].matrices[j];
  return {...frame, matrices, visualTrunkDeg: frame.trunkDeg + pitchDelta(i, 'sternum'),
    visualLumbarFlexDeg: frame.lumbarFlexDeg + pitchDelta(i, 'lumbar1')};
});
assert.deepEqual(frames[0].matrices, frames.at(-1).matrices);
const exactDeepFrames = normalizedDepth.filter(depth => depth >= 1).length;
assert.equal(exactDeepFrames, 85);
assert(frames.every((frame, i) => normalizedDepth[i] < 1 || frame === replay.frames[i]));
const unchangedSlots = replay.meshes.flatMap((mesh, i) => {
  const [group, , body] = mesh.id.startsWith('[') ? JSON.parse(mesh.id) : [];
  return !group || group === 'CTPelvis' || ['sacrum', 'lumbar5', 'lumbar4', 'lumbar3', 'lumbar2'].includes(body) ? [i] : [];
});
assert(frames.every((frame, i) => unchangedSlots.every(j => frame.matrices[j] === replay.frames[i].matrices[j])));

const motion = prefix + JSON.stringify({...replay, frames}) + ';\n';
const report = {...previous, mode: 'fitted-girdle-sagittal-stance', motionSha256: digest(motion),
  sagittalPosture: {...corrected.standingPosture, sourceBuild, sourceMotionSha256, reviewCommentId: refinement ? 7488347168 : 7487470043,
    fadeDepthFraction, exactDeepFrames, unchangedMeshesPerFrame: unchangedSlots.length,
    retraction: {packageCommit, packageSha256, zeroPackageSha256, meshCount: girdleSlots.length,
      rotationDeg: 12, posteriorTiltDeg: 5, method: 'World transform of Claude retraction export relative to zero export'}},
};
const sourceBlend = 'const blend = key => frame[key] + (next[key] - frame[key]) * alpha;';
assert(viewer.includes(sourceBlend) && viewer.includes("blend('trunkDeg')") && viewer.includes("blend('lumbarFlexDeg')"));
const adjustedViewer = viewer.replace(sourceBlend, `const blend = (key, visualKey) => {
        const from = frame[visualKey] ?? frame[key];
        const to = next[visualKey] ?? next[key];
        return from + (to - from) * alpha;
      };`).replace("blend('trunkDeg')", "blend('trunkDeg', 'visualTrunkDeg')")
  .replace("blend('lumbarFlexDeg')", "blend('lumbarFlexDeg', 'visualLumbarFlexDeg')");
const geometry = files.filter(file => /^ct-geometry-\d+\.js$/.test(file));
assert.equal(geometry.length, 13);
await mkdir(output, {recursive: true});
await Promise.all([
  ...['index.html', 'three-offline.js', 'THREE-MIT-LICENSE.txt', ...geometry]
    .map(file => copyFile(join(control, file), join(output, file))),
  writeFile(join(output, 'viewer.js'), adjustedViewer),
  writeFile(join(output, 'mvp-report.json'), JSON.stringify(report, null, 2) + '\n'),
  writeFile(join(output, 'replay-data.js.tmp'), motion),
]);
await rename(join(output, 'replay-data.js.tmp'), join(output, 'replay-data.js'));
console.log(JSON.stringify({motionSha256: report.motionSha256, ...report.sagittalPosture}, null, 2));
