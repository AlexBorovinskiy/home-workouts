import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {copyFile, mkdir, readFile, readdir, writeFile} from 'node:fs/promises';
import {join, resolve} from 'node:path';
import {applyCtV5dR5StandingPosture} from './ct-v5d-r5-standing-posture.mjs';

const [control, spineFile, profileFile, output] = process.argv.slice(2);
assert(control && spineFile && profileFile && output,
  'Pass the 44cbce7 player, registered spine track, Claude frontal profile and an output directory');
assert.notEqual(resolve(control), resolve(output), 'Write the updated replay to a separate directory');
const digest = value => createHash('sha256').update(value).digest('hex');
const prefix = 'window.CT_REPLAY = ';
const [script, spine, profileBytes, report, entries, topology] = await Promise.all([
  readFile(join(control, 'replay-data.js'), 'utf8'), readFile(spineFile).then(JSON.parse),
  readFile(profileFile), readFile(join(control, 'mvp-report.json')).then(JSON.parse), readdir(control),
  readFile(new URL('../unified-rig/topology.json', import.meta.url)).then(JSON.parse),
]);
const sourceBuild = '44cbce772fdd6dd9e725359963a8c4114645a08d';
const sourceMotionSha256 = digest(script);
const expectedMotion = report.armAdduction ?
  'b22d7fe56ed1990eec7cd731dd9024809c6358571bacb790776a28e82d268a10' :
  'e487fe6d6c4e7ab74698caaf542ad1cc5e3f42052f13688b6118375873a2ca51';
assert.equal(sourceMotionSha256, expectedMotion, 'Unexpected source replay');
assert.equal(sourceMotionSha256, report.motionSha256, 'Source report identifies a different replay');
assert(script.startsWith(prefix) && script.endsWith(';\n'));
const replay = JSON.parse(script.slice(prefix.length, -2));
const profile = JSON.parse(profileBytes);
const {correction} = profile;
const trunkJoints = new Map([
  ['L5-L4', 'L4_L5_IVDjnt'], ['L4-L3', 'L3_L4_IVDjnt'],
  ['L3-L2', 'L2_L3_IVDjnt'], ['L2-L1', 'L1_L2_IVDjnt'],
  ['T12-L1', 'T12_L1_IVDjnt'], ['T11-T12', 'T11_T12_IVDjnt'],
]);
assert.equal(correction.joints.length, 4);
assert.equal(new Set(correction.joints).size, correction.joints.length);
assert(correction.joints.every(joint => trunkJoints.has(joint)));
assert(Number.isFinite(correction.left_lateral_bend_deg_each) && correction.left_lateral_bend_deg_each > 0);
const offsetsDeg = Object.fromEntries(correction.joints
  .map(joint => [trunkJoints.get(joint), -correction.left_lateral_bend_deg_each]));
const neckJoints = new Map([['C7-C6', 'aux7jnt'], ['C6-C5', 'aux6jnt'], ['C5-C4', 'aux5jnt'], ['C4-C3', 'aux4jnt']]);
assert(correction.right_bends_deg === undefined || correction.right_bend_c6_c5_deg === undefined,
  'Use one cervical profile format');
const neck = correction.right_bends_deg ?? {'C6-C5': correction.right_bend_c6_c5_deg ?? 0};
for (const [joint, angle] of Object.entries(neck)) {
  assert(neckJoints.has(joint) && Number.isFinite(angle) && angle >= 0);
  if (angle) offsetsDeg[neckJoints.get(joint)] = angle;
}
assert.equal(replay.frames.length, 337);
assert.deepEqual(spine.frames.map(frame => frame.t), replay.frames.map(frame => frame.t));
const index = new Map(replay.meshes.map((mesh, i) => [mesh.id, i]));
const slots = spine.meshKeys.map(id => index.get(id));
assert(slots.every(Number.isInteger) && new Set(slots).size === 118);
const axialRows = spine.meshKeys.flatMap((id, i) => /^(lumbar[1-5]|thoracic(?:[1-9]|1[0-2]))$/.test(JSON.parse(id)[2]) ? [i] : []);
assert.equal(axialRows.length, 17);
const track = {...spine, frames: spine.frames.map((frame, i) => {
  const matrices = slots.map(j => replay.frames[i].matrices[j]);
  // The profile uses the registered pivots of this exact lumbar replay.
  for (const j of axialRows) assert.deepEqual(matrices[j], frame.matrices[j]);
  return {...frame, matrices};
})};
const corrected = applyCtV5dR5StandingPosture({track, topology, offsetsDeg, standingAxis: [1, 0, 0]});
assert(corrected.standingPosture.maxPivotErrorMm < 1e-8);
const frames = replay.frames.map((frame, i) => {
  const matrices = [...frame.matrices];
  for (const [j, at] of slots.entries()) matrices[at] = corrected.frames[i].matrices[j];
  return {...frame, matrices};
});
assert.deepEqual(frames[0].matrices, frames.at(-1).matrices);
const motion = prefix + JSON.stringify({...replay, frames}) + ';\n';
const geometry = entries.filter(file => /^ct-geometry-\d+\.js$/.test(file));
assert(geometry.length);
const files = ['index.html', 'viewer.js', 'three-offline.js', 'THREE-MIT-LICENSE.txt', ...geometry];
const resultReport = {
  ...report, mode: 'fitted-girdle-frontal-alignment-trial', motionSha256: digest(motion),
  standingPosture: {
    ...corrected.standingPosture, sourceBuild, sourceMotionSha256,
    profileCommit: 'efa2f40a48b51a61ec442db7b4e5c2b000e1b23e', profileSha256: digest(profileBytes),
    ...(profile.reviewCommentId && {reviewCommentId: profile.reviewCommentId}),
  },
};
await mkdir(output, {recursive: true});
await Promise.all([
  ...files.map(file => copyFile(join(control, file), join(output, file))),
  writeFile(join(output, 'replay-data.js'), motion),
  writeFile(join(output, 'mvp-report.json'), JSON.stringify(resultReport, null, 2) + '\n'),
]);
console.log(JSON.stringify(resultReport.standingPosture, null, 2));
