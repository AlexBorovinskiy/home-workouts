import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {copyFile, mkdir, readFile, writeFile} from 'node:fs/promises';
import {join} from 'node:path';
import * as THREE from '../opensim-lab/vendor/three-anatomy.mjs';
import {applyCtV5dR4Appendages} from './ct-v5d-r4-appendages.mjs';
import {buildCtV5dR4Spine, ctV5dR4ArchivedHip} from './ct-v5d-r4-spine.mjs';
import {applyCtV5dR5StandingPosture} from './ct-v5d-r5-standing-posture.mjs';

const sourceCommit = 'cc7d6f65a1d58d902d168050c1b3f79180124bbf';
const pins = {
  'r5.json': '52d81a4d043f359e8cff160bc3247206e9ed98316db0f3cabd62f37a8bf6b88e',
  'trunk-ARMS.json': '28d23555f83cf82c65ceabe62beba20717cd63c51e649816ad4520793a9ce7c2',
  'standing.json': '461f115e40c6066153e9171d3c9138d8641121de6adcaa41edd646352a89c701',
  'lumbar.json': '9239727d4443f53e30205dfd638dd2e5c6957a783aea3d0476279d8b2ed1acd4',
  'ct-hip.json': '99ac7d7d833c44c13928aac85d27ff9295f8c6a5bcc0a31202019290ab5d2cbc',
  'plantar.json': '8348f8fb97852e1669727176a075cc5c9763b12147b9d1112e06378e0b0686ff',
  'symplane.json': 'e53927a9315c1ef5a527e6d69359bbc6160b5189ddee72cc9f345ea9e65e3573',
  'lower.js': 'f2c63619a5804dd8b2b03972a116fca30619b34dfe72c0f0b22f3a00d394e218',
};
const [input, output, mode, standingProfile] = process.argv.slice(2);
assert(input && output, 'Pass the pinned input directory and output directory');
const digest = bytes => createHash('sha256').update(bytes).digest('hex');
const json = bytes => JSON.parse(bytes.toString('utf8'));
const read = file => readFile(join(input, file));
const write = (file, value) => writeFile(join(output, file), JSON.stringify(value) + '\n');

const inputs = Object.fromEntries(await Promise.all(Object.entries(pins).map(async ([file, sha256]) => {
  const bytes = await read(file);
  assert.equal(digest(bytes), sha256, `Changed input ${file}`);
  return [file, bytes];
})));
const original = json(inputs['r5.json']);
const upperControl = json(inputs['trunk-ARMS.json']);
const standingTrack = json(inputs['standing.json']);
const lumbarTrack = json(inputs['lumbar.json']);
const hipReport = json(inputs['ct-hip.json']);
const topology = json(await readFile(new URL('../unified-rig/topology.json', import.meta.url)));
const targets = upperControl.rows.filter(row => row.schedule === 'arms_forward_ramp');
assert.equal(upperControl.source, 'results/squat_frames_v5d_r5.json');
assert.equal(targets.length, original.frames.length);
const source = {...original, frames: original.frames.map((row, i) => {
  const target = targets[i];
  assert.deepEqual([target.t, target.direction, target.drop_mm, target.hold_until],
    [row.t, row.direction, row.pelvis_drop_mm, row.hold_until ?? null], 'Leg and arm rows do not match');
  assert.equal(target.trunk_pitch_legs_deg, row.pelvis.trunk_pitch_deg);
  const pitch = row.pelvis_drop_mm === 0 ? 0 : target.trunk_pitch_deg;
  return {...row, pelvis: {...row.pelvis, trunk_pitch_deg: pitch, pelvis_pitch_deg_bounds: [pitch / 2, pitch]}};
})};

const {normal, offset} = json(inputs['symplane.json']).pelvis;
const alignment = new THREE.Matrix4().makeRotationFromQuaternion(new THREE.Quaternion().setFromUnitVectors(
  new THREE.Vector3(...normal).normalize(), new THREE.Vector3(0, 0, 1)));
const heelIndex = standingTrack.meshKeys.findIndex(key => JSON.parse(key)[4] === 'CALCANEUS_RIGHT.stl');
assert(heelIndex >= 0);
const sole = json(inputs['plantar.json']).regions.find(region => region.id === 'r-heel').centerLocalM;
const heel = new THREE.Vector3(...sole).applyMatrix4(new THREE.Matrix4().fromArray(standingTrack.frames[0].matrices[heelIndex]));
alignment.setPosition(0, heel.y - heel.clone().applyMatrix4(alignment).y, -offset);
const donorToSym = alignment.toArray();
const options = {source, standingTrack, lumbarTrack, topology, donorToSym, includeAnchors: true,
  rightHipArchiveM: ctV5dR4ArchivedHip(standingTrack, hipReport, 'r'),
  leftHipArchiveM: ctV5dR4ArchivedHip(standingTrack, hipReport, 'l')};
const flexed = buildCtV5dR4Spine({...options, pelvisShare: 0.95});
const rigid = buildCtV5dR4Spine({...options, pelvisShare: 1});
const bottomIndex = flexed.frames.findIndex(frame => frame.holdUntil !== undefined);
assert.equal(bottomIndex, 168);
const spineReport = {
  sourceCommit, sourceRevision: original.schema.revision, timing: original.timing, frameCount: flexed.frames.length,
  meshCount: flexed.meshKeys.length, anchorCount: flexed.anchorCount, pelvisShare: flexed.pelvisShare,
  bottomIndex, bottomTime: flexed.frames[bottomIndex].t, holdUntil: flexed.frames[bottomIndex].holdUntil,
  pelvisDropMm: flexed.frames[bottomIndex].pelvisDropMm, pelvisPitchDeg: flexed.frames[bottomIndex].pelvisPitchDeg,
  lumbarFlexDeg: flexed.frames[bottomIndex].lumbarFlexDeg, trunkPitchDeg: flexed.frames[bottomIndex].trunkDeg,
  maxAttachmentErrorMm: Math.max(...flexed.frames.map(frame => frame.maxAttachmentErrorMm)),
  rightHipErrorMm: Math.max(...flexed.frames.map(frame => frame.rightHipErrorMm)),
  leftHipErrorMm: Math.max(...flexed.frames.map(frame => frame.leftHipErrorMm)), inputs: pins,
};
await mkdir(output, {recursive: true});
await Promise.all([write('spine-rigid.json', rigid), write('spine-flexed.json', flexed), write('spine-report.json', spineReport)]);
console.log(JSON.stringify(spineReport));
if (mode === '--spine-only') process.exit(0);

const assets = json(await read('upper-assets.json'));
assert.equal(assets.schema, 'ct-v5d-upper-assets-v1');
assert.equal(assets.rigReference, flexed.rigReference);
assert.equal(assets.archivedAxialRegistrationsVerified, 9);
assert.deepEqual(assets.meshKeys, flexed.meshKeys);
assert.deepEqual(assets.meshes.map(row => row.id), flexed.meshKeys);
const moving = {...flexed, frames: flexed.frames.map((frame, i) => ({...frame, shoulderFlexDeg: targets[i].shoulder_flexion_deg}))};
// CT-mesh clearance calibrations for the r5 visual replay, opt-in for comparison.
const standingAlignment = mode === '--standing-alignment';
assert(!standingAlignment || standingProfile, 'Pass a JSON object of standing joint offsets in degrees');
const calibrateNeck = standingAlignment || mode === '--upper-clearance';
const rightArmSwivel = calibrateNeck || mode === '--shoulder-clearance' ? {
  startDeg: 30,
  fullDeg: moving.frames[bottomIndex].shoulderFlexDeg - moving.frames[bottomIndex].trunkDeg,
  angleDeg: 13,
} : null;
const articulated = applyCtV5dR4Appendages({
  THREE, track: moving, reference: json(await read('appendage-reference.json')), rightArmSwivel,
  cervicalWeights: calibrateNeck ? [7, 7, 19, 12, 11, 13, 19, 12] : undefined,
});
const joined = standingAlignment ? applyCtV5dR5StandingPosture({
  track: articulated, topology, offsetsDeg: json(await readFile(standingProfile)),
}) : articulated;

const prefix = 'window.CT_REPLAY = ';
const lowerText = inputs['lower.js'].toString('utf8');
assert(lowerText.startsWith(prefix) && lowerText.endsWith(';\n'));
const archive = JSON.parse(lowerText.slice(prefix.length, -2));
const lower = archive.meshes.filter(mesh => mesh.group !== 'pelvis');
const lowerIds = new Set(lower.map(mesh => mesh.geometry));
assert.equal(lower.length, 42);
const lowerGroups = new Set(['tibia', 'fibula', 'talus', 'calcaneus', 'femur', 'patella']);
const upperGroups = {CTPelvis: 'pelvis', CTNeck: 'spine', CTThorax: 'thorax', CTSkull: 'skull', CTShoulder: 'shoulder'};
const upper = assets.meshes.map(({id, group, body}) => ({id, geometry: id, mirrorZ: false,
  group: upperGroups[group] ?? (/^[RL]A[12]/.test(body) ? 'arm' : 'hand')}));
const meshes = [...lower, ...upper];
assert.equal(meshes.length, 160);
const frames = joined.frames.map((frame, i) => {
  const row = original.frames[i];
  const legs = lower.map(mesh => {
    const bones = mesh.mirrorZ ? row.bones_left : row.bones_right;
    return bones[lowerGroups.has(mesh.geometry) ? mesh.geometry : 'forefoot'];
  });
  return {t: frame.t, holdUntil: frame.holdUntil, phase: row.direction === 'descent' ? 'descent' : 'return',
    matrices: [...legs, ...frame.matrices], pelvisDropMm: frame.pelvisDropMm, kneeFlexDeg: row.joints.knee_flex_deg,
    patellaFlexDeg: row.joints.patellar_flexion_deg, trunkDeg: frame.trunkDeg,
    lumbarFlexDeg: frame.lumbarFlexDeg, pelvisPitchDeg: frame.pelvisPitchDeg};
});
assert.deepEqual(frames[0].matrices, frames.at(-1).matrices);
const bottom = joined.frames[bottomIndex];
const upperReport = {
  bent: spineReport, meshCount: meshes.length, patellaCount: lower.filter(mesh => mesh.geometry === 'patella').length,
  appendageMethod: joined.appendages, bottomAppendages: bottom.appendages,
  ...(joined.standingPosture && {standingPosture: joined.standingPosture}),
  maxArmClosureMm: Math.max(...joined.frames.flatMap(frame => frame.appendages ?
    Object.values(frame.appendages.jointClosureMm).flatMap(Object.values) : [0])),
  upperAssetManifestSha256: digest(await read('upper-assets.json')),
};
const payload = {schema: 'claude-v5d-ct-replay-v1', modelRevision: 5, sourceCommit,
  geometry: [], meshes, frames, floorY: archive.floorY};
await writeFile(join(output, 'replay-data.js'), prefix + JSON.stringify(payload) + ';\n');

const scripts = [];
let chunk = [], size = 0;
async function flush() {
  if (!chunk.length) return;
  const file = `ct-geometry-${String(scripts.length).padStart(2, '0')}.js`;
  await writeFile(join(output, file), `window.CT_REPLAY.geometry.push(${chunk.join(',')});\n`);
  scripts.push(file);
  chunk = [];
  size = 0;
}
async function add(row) {
  const string = JSON.stringify(row);
  if (size + string.length > 16 * 1024 * 1024) await flush();
  chunk.push(string);
  size += string.length;
}
for (const row of archive.geometry.filter(asset => lowerIds.has(asset.id))) await add(row);
for (const row of assets.meshes) {
  const positions = await read(row.positionsFile);
  assert.equal(digest(positions), row.positionsSha256, `Changed upper CT surface ${row.id}`);
  let indices;
  if (row.indexCount) {
    const bytes = await read(row.indicesFile);
    assert.equal(digest(bytes), row.indicesSha256, `Changed upper CT triangles ${row.id}`);
    indices = {indicesLE: bytes.toString('base64'), indexBits: row.indexType === 'u16' ? 16 : 32, indexCount: row.indexCount};
  }
  await add({id: row.id, positionCount: row.positionCount, positionsF32LE: positions.toString('base64'),
    positionsSha256: row.positionsSha256, ...indices});
}
await flush();
const template = new URL('../experiments/ankle-recalibration/replay/', import.meta.url);
const templateHtml = await readFile(new URL('index.html', template), 'utf8');
await writeFile(join(output, 'index.html'), templateHtml.replace('<!-- CT_GEOMETRY_SCRIPTS -->',
  scripts.map(file => `<script defer src="${file}"></script>`).join('\n')));
await Promise.all([copyFile(new URL('viewer.js', template), join(output, 'viewer.js')),
  copyFile(join(input, 'three-offline.js'), join(output, 'three-offline.js')),
  copyFile(join(input, 'THREE-MIT-LICENSE.txt'), join(output, 'THREE-MIT-LICENSE.txt')),
  write('mvp-report.json', upperReport)]);
