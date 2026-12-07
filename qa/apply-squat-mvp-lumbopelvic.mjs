import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {copyFile, mkdir, readFile, readdir, rename, writeFile} from 'node:fs/promises';
import {join, resolve} from 'node:path';
import {MathUtils, Matrix4, Vector3} from '../opensim-lab/vendor/three-anatomy.mjs';
import {buildCtV5dR4JointOrder} from './ct-v5d-r4-spine.mjs';

const [control, spineFile, r5File, profileFile, shoulderFile, fitted, output] = process.argv.slice(2);
assert(output && resolve(output) !== resolve(control),
  'Pass the d902eca player, registered spine, r5 source, MVP-11 profile, shoulder landmarks, 44cbce7 player and an output directory');
const motionPin = 'a46ed9fe329e25531f91ab8c6c1dd3f1e78e30fdbcf018a7b7c97f8720312163';
const digest = value => createHash('sha256').update(value).digest('hex');
const prefix = 'window.CT_REPLAY = ';
const worldAxis = new Vector3(0, 0, 1);
const matrix = value => new Matrix4().fromArray(value);
async function load(file, sha, isReplay = false) {
  let data = await readFile(file, 'utf8');
  assert.equal(digest(data), sha, file);
  if (isReplay) {
    assert(data.startsWith(prefix) && data.endsWith(';\n'));
    data = data.slice(prefix.length, -2);
  }
  return JSON.parse(data);
}
const profilePin = '992736069a1a99c51b873d61670cb9d0f77690251e81256df1c34d0512f569cf';
const [replay, registered, r5, profile, landmarks, fit, previous, files, topology] = await Promise.all([
  load(join(control, 'replay-data.js'), motionPin, true),
  load(spineFile, 'afe88bbcad49a35b915d9396503c205af2bfbd8412bfcbe1ef46d154f0497726'),
  load(r5File, '52d81a4d043f359e8cff160bc3247206e9ed98316db0f3cabd62f37a8bf6b88e'),
  load(profileFile, profilePin),
  load(shoulderFile, '628d107d92f75bbd8957211c7ef54d8303b285a99a842d102aa9d840c985ca1e'),
  load(join(fitted, 'replay-data.js'), 'e487fe6d6c4e7ab74698caaf542ad1cc5e3f42052f13688b6118375873a2ca51', true),
  readFile(join(control, 'mvp-report.json'), 'utf8').then(JSON.parse), readdir(control),
  readFile(new URL('../unified-rig/topology.json', import.meta.url), 'utf8').then(JSON.parse),
]);
assert.equal(previous.motionSha256, motionPin);
assert.deepEqual(fit.meshes, replay.meshes);
const rows = profile.rows.candidate;
assert.equal(replay.frames.length, 337);
for (const track of [registered.frames, r5.frames, rows]) {
  assert.deepEqual(track.map(row => row.t), replay.frames.map(row => row.t));
}
const bodySlots = new Map();
const pelvisSlots = [];
const armSlots = {R: [], L: []};
for (const [i, mesh] of replay.meshes.entries()) {
  if (!mesh.id.startsWith('[')) continue;
  const [group, side, body] = JSON.parse(mesh.id);
  if (group === 'CTPelvis') pelvisSlots.push(i);
  else bodySlots.set(body, i);
  if (group === 'AAH') armSlots[side === 'right' ? 'R' : 'L'].push(i);
}
assert.equal(pelvisSlots.length, 2);
assert.equal(armSlots.R.length, 30);
assert.equal(armSlots.L.length, 30);
const readPose = (frame, body) => matrix(frame.matrices[bodySlots.get(body)]);
const ghR = new Vector3().fromArray(landmarks.sides.R.info.landmarks_thorax_mm.GH0).multiplyScalar(.001)
  .applyMatrix4(readPose(fit.frames[0], 'sternum')).applyMatrix4(readPose(fit.frames[0], 'RA1H').invert());
const gh = {R: ghR, L: ghR.clone().multiply(new Vector3(1, 1, -1))};
const shoulderSlots = ['RA_clavicle', 'RA_scapula', 'LA_clavicle', 'LA_scapula'].map(body => bodySlots.get(body));
assert(shoulderSlots.every(Number.isInteger));
const registeredSlots = new Map(registered.meshKeys.map((id, i) => [JSON.parse(id)[2], i]));
const registeredPose = (frame, body) => matrix(frame.matrices[registeredSlots.get(body)]);
const nativeStanding = registered.frames[0];
const oldThoraxInverse = registeredPose(nativeStanding, 'sternum').invert();
const pitch = pose => MathUtils.radToDeg(-Math.atan2(pose.elements[1], pose.elements[0]));
const levels = new Map([['lumbar5', 'L5-S1'], ['lumbar4', 'L4-L5'], ['lumbar3', 'L3-L4'],
  ['lumbar2', 'L2-L3'], ['lumbar1', 'L1-L2']]);
const descendants = new Set(['sacrum']);
const branch = buildCtV5dR4JointOrder(topology).filter(({parent, child}) => {
  if (!descendants.has(parent)) return false;
  descendants.add(child);
  return true;
});
assert(descendants.has('sternum') && descendants.has('skull'));
const hinges = new Map(branch.filter(({child}) => levels.has(child)).map(({parent, child, joint}) => {
  const nativeChild = registeredPose(nativeStanding, child);
  const inverseChild = nativeChild.clone().invert();
  const nativeParent = registeredPose(nativeStanding, parent);
  const inverseParent = nativeParent.clone().invert();
  return [child, {point: new Vector3().fromArray(nativeStanding.anchors[joint]).applyMatrix4(inverseChild),
    axis: worldAxis.clone().transformDirection(inverseChild),
    nativeParent, inverseParent, oldLocalInverse: inverseParent.clone().multiply(nativeChild).invert()}];
}));
function rotationAbout(point, axis, degrees) {
  const rotation = new Matrix4().makeRotationAxis(axis, MathUtils.degToRad(degrees));
  return rotation.setPosition(point.clone().sub(point.clone().applyMatrix4(rotation)));
}
let maxHipAxisResidualMm = 0, maxSpineAnchorResidualMm = 0, maxWorldPitchErrorDeg = 0;
const frames = replay.frames.map((frame, i) => {
  const row = rows[i];
  const native = registered.frames[i];
  assert.equal(row.drop_mm, frame.pelvisDropMm);
  const lumbarFlex = [...levels.values()].reduce((sum, level) => sum + row.lumbar_levels_deg[level], 0);
  assert(Math.abs(lumbarFlex - row.lumbar_flex_deg) < 1e-10);
  assert(Math.abs(row.pelvis_pitch_deg + lumbarFlex - row.trunk_up_deg) < 1e-10);
  if (frame.pelvisDropMm === 0) {
    assert(Math.abs(row.trunk_up_deg) < 1e-10);
    return frame;
  }
  const hipR = new Vector3().fromArray(r5.frames[i].pelvis.hip_centre_right);
  const hipL = new Vector3().fromArray(r5.frames[i].pelvis.hip_centre_left);
  const axis = hipR.clone().sub(hipL).normalize();
  assert(axis.distanceTo(worldAxis) < 1e-9, 'Expected symmetric r5 hip axis');
  const pelvic = rotationAbout(hipR, axis, native.pelvisPitchDeg - row.pelvis_pitch_deg);
  for (const hip of [hipL, hipR]) {
    maxHipAxisResidualMm = Math.max(maxHipAxisResidualMm, 1000 * hip.clone().applyMatrix4(pelvic).distanceTo(hip));
  }
  const changes = new Map([['sacrum', pelvic]]);
  for (const {parent, child} of branch) {
    const inherited = changes.get(parent);
    const hinge = hinges.get(child);
    if (!hinge) {
      changes.set(child, inherited);
      continue;
    }
    const oldLocal = registeredPose(native, parent).invert().multiply(registeredPose(native, child));
    const oldFlex = pitch(oldLocal.multiply(hinge.oldLocalInverse)
      .premultiply(hinge.nativeParent).multiply(hinge.inverseParent));
    const applied = readPose(frame, child);
    // Right-multiplication changes the native lumbar flexion under the existing posture offsets.
    const flex = rotationAbout(hinge.point, hinge.axis, oldFlex - row.lumbar_levels_deg[levels.get(child)]);
    const correction = inherited.clone().multiply(applied).multiply(flex).multiply(applied.clone().invert());
    const point = hinge.point.clone().applyMatrix4(applied);
    maxSpineAnchorResidualMm = Math.max(maxSpineAnchorResidualMm,
      1000 * point.clone().applyMatrix4(correction).distanceTo(point.applyMatrix4(inherited)));
    changes.set(child, correction);
  }
  const sternum = changes.get('sternum');
  const matrices = [...frame.matrices];
  for (const [body, change] of changes) {
    if (bodySlots.has(body)) matrices[bodySlots.get(body)] = readPose(frame, body).premultiply(change).toArray();
  }
  for (const slot of pelvisSlots) matrices[slot] = matrix(frame.matrices[slot]).premultiply(pelvic).toArray();
  for (const slot of shoulderSlots) matrices[slot] = matrix(frame.matrices[slot]).premultiply(sternum).toArray();
  for (const side of ['R', 'L']) {
    const centre = gh[side].clone().applyMatrix4(readPose(frame, side + 'A1H'));
    const shift = centre.clone().applyMatrix4(sternum).sub(centre);
    for (const slot of armSlots[side]) {
      const pose = matrix(frame.matrices[slot]);
      matrices[slot] = pose.setPosition(new Vector3().setFromMatrixPosition(pose).add(shift)).toArray();
    }
  }
  const oldPitch = pitch(readPose(frame, 'sternum').multiply(oldThoraxInverse));
  const newPitch = pitch(matrix(matrices[bodySlots.get('sternum')]).multiply(oldThoraxInverse));
  const expectedPitch = row.trunk_up_deg + oldPitch - native.trunkDeg;
  maxWorldPitchErrorDeg = Math.max(maxWorldPitchErrorDeg, Math.abs(newPitch - expectedPitch));
  const lumbarCorrection = pitch(matrix(matrices[bodySlots.get('lumbar1')]).multiply(readPose(frame, 'lumbar1').invert()));
  const pelvisCorrection = row.pelvis_pitch_deg - native.pelvisPitchDeg;
  return {...frame, matrices, pelvisPitchDeg: row.pelvis_pitch_deg, visualTrunkDeg: newPitch,
    visualLumbarFlexDeg: frame.lumbarFlexDeg + lumbarCorrection - pelvisCorrection};
});
assert(maxHipAxisResidualMm < 1e-8 && maxSpineAnchorResidualMm < 1e-8);
assert(maxWorldPitchErrorDeg < .5, `World trunk pitch residual ${maxWorldPitchErrorDeg}°`);
assert.deepEqual(frames[0].matrices, frames.at(-1).matrices);
const motion = prefix + JSON.stringify({...replay, frames}) + ';\n';
const report = {...previous, mode: 'mvp11-lumbopelvic-on-d902eca', motionSha256: digest(motion),
  lumbopelvic: {inputBuild: 'd902eca9071b05e2ebe6c711a87b7599ec77f070', inputMotionSha256: motionPin,
    contractCommentId: 7481661826, profileCommit: 'dd6087248d443ff7b0846c36aca2ac479dfb57b4', profileSha256: profilePin,
    maxHipAxisResidualMm, maxSpineAnchorResidualMm, maxWorldPitchErrorDeg,
    bottomPelvisPitchDeg: frames[168].pelvisPitchDeg, bottomLumbarFlexDeg: frames[168].visualLumbarFlexDeg,
    bottomWorldTrunkPitchDeg: frames[168].visualTrunkDeg,
    arms: 'The sternum transports the glenohumeral centers. Each arm retains its world orientation.'},
};
await mkdir(output, {recursive: true});
await Promise.all([
  ...files.filter(file => /^(?:ct-geometry-\d+\.js|index\.html|viewer\.js|three-offline\.js|THREE-MIT-LICENSE\.txt)$/.test(file))
    .map(file => copyFile(join(control, file), join(output, file))),
  writeFile(join(output, 'mvp-report.json'), JSON.stringify(report, null, 2) + '\n'),
  writeFile(join(output, 'replay-data.js.tmp'), motion),
]);
await rename(join(output, 'replay-data.js.tmp'), join(output, 'replay-data.js'));
console.log(JSON.stringify({motionSha256: report.motionSha256, ...report.lumbopelvic}, null, 2));
