import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {mkdir, readFile, writeFile} from 'node:fs/promises';
import {join} from 'node:path';
import {Matrix4} from '../opensim-lab/vendor/three-anatomy.mjs';
import {buildCtV5dR4Spine, ctV5dR4ArchivedHip} from './ct-v5d-r4-spine.mjs';

const [r4File, standingFile, lumbarFile, topologyFile, symmetricFile, hipFile, output] = process.argv.slice(2);
assert(output, 'Usage: node check-ct-v5d-r4-spine.mjs R4_JSON STANDING_JSON LUMBAR_JSON TOPOLOGY_JSON SYMMETRIC_TRACK_JSON CT_HIP_JSON OUTPUT_DIRECTORY');

const hash = data => createHash('sha256').update(data).digest('hex');
const bytes = await Promise.all([r4File, standingFile, lumbarFile, topologyFile, symmetricFile, hipFile].map(file => readFile(file)));
const hashes = Object.fromEntries(['r4', 'standing', 'lumbar', 'topology', 'symmetric', 'hip'].map((key, i) => [key, hash(bytes[i])]));
assert.equal(hashes.r4, 'd411a8c2de9ffd6547c6a1e7bdcfaeef88f50bf2fd724f9f9911d8d438b6c289');
assert.equal(hashes.standing, '461f115e40c6066153e9171d3c9138d8641121de6adcaa41edd646352a89c701');
assert.equal(hashes.lumbar, '9239727d4443f53e30205dfd638dd2e5c6957a783aea3d0476279d8b2ed1acd4');
assert.equal(hashes.topology, 'fd72d8de483a798181c00e4da681d823a98e3cdd14efb6ac3eb3113435590ee8');
const [source, standingTrack, lumbarTrack, topology, symmetricTrack, hips] = bytes.map(value => JSON.parse(value));
const donorToSym = symmetricTrack.symmetricFrame.transform;
assert.equal(symmetricTrack.rigReference, standingTrack.rigReference);
assert.deepEqual(symmetricTrack.meshKeys, standingTrack.meshKeys);
assert.deepEqual(standingTrack.meshKeys, lumbarTrack.meshKeys);
assert.deepEqual(standingTrack.frames[0].matrices, lumbarTrack.frames[0].matrices);
const rightHipArchiveM = ctV5dR4ArchivedHip(standingTrack, hips, 'r');
const leftHipArchiveM = ctV5dR4ArchivedHip(standingTrack, hips, 'l');
const options = {source, standingTrack, lumbarTrack, topology, donorToSym, rightHipArchiveM, leftHipArchiveM, includeAnchors: true};
const tracks = Object.fromEntries([['rigid', 1], ['flexed', 0.95]].map(([key, pelvisShare]) =>
  [key, buildCtV5dR4Spine({...options, pelvisShare})]));
const symToDonor = new Matrix4().fromArray(donorToSym).invert();
const rows = {};
for (const [key, track] of Object.entries(tracks)) {
  let maxAttachmentErrorMm = 0, rightHipErrorMm = 0, leftHipErrorMm = 0, upperPitchErrorDeg = 0;
  for (const [i, frame] of track.frames.entries()) {
    const original = source.frames[i];
    assert.equal(frame.t, original.t);
    assert.equal(frame.holdUntil, original.hold_until);
    assert.equal(frame.pelvisDropMm, original.pelvis_drop_mm);
    assert.equal(frame.trunkDeg, original.pelvis.trunk_pitch_deg);
    assert.equal(frame.phase, original.phase);
    assert.equal(frame.direction, original.direction);
    maxAttachmentErrorMm = Math.max(maxAttachmentErrorMm, frame.maxAttachmentErrorMm);
    const rotation = new Matrix4().fromArray(frame.upperMove).multiply(symToDonor).elements;
    const pitch = Math.atan2(-rotation[1], rotation[0]) * 180 / Math.PI;
    upperPitchErrorDeg = Math.max(upperPitchErrorDeg, Math.abs(pitch - frame.trunkDeg));
    rightHipErrorMm = Math.max(rightHipErrorMm, frame.rightHipErrorMm);
    leftHipErrorMm = Math.max(leftHipErrorMm, frame.leftHipErrorMm);
  }
  assert(maxAttachmentErrorMm < 1e-6, 'The same parent/child attachment points must remain closed');
  assert(rightHipErrorMm < 1e-6, 'The registered pelvis must follow the right hip source');
  assert(upperPitchErrorDeg < 1e-8, 'The upper move must reach the source pitch target');
  const bottomIndex = track.frames.findIndex(({holdUntil}) => holdUntil !== undefined);
  const bottom = track.frames[bottomIndex];
  assert.equal(bottomIndex, 168);
  assert.equal(bottom.holdUntil, 2.5);
  assert.deepEqual(track.frames[0].matrices, track.frames.at(-1).matrices);
  rows[key] = {pelvisShare: track.pelvisShare, maxAttachmentErrorMm, rightHipErrorMm, leftHipErrorMm, upperPitchErrorDeg,
    bottomIndex, bottomTime: bottom.t, holdUntil: bottom.holdUntil, pelvisDropMm: bottom.pelvisDropMm,
    pelvisPitchDeg: bottom.pelvisPitchDeg, lumbarFlexDeg: bottom.lumbarFlexDeg, trunkPitchDeg: bottom.trunkDeg};
}
assert.deepEqual(tracks.rigid.meshKeys, tracks.flexed.meshKeys);
assert.deepEqual(tracks.rigid.frames[0].matrices, tracks.flexed.frames[0].matrices);
const report = {sourceCommit: 'a8f9c91ea43f1bb393fa35e50f4b77c4da915847', hashes,
  frameCount: source.frames.length, meshCount: tracks.rigid.meshKeys.length, anchorCount: tracks.rigid.anchorCount,
  scope: 'Stored r4 matrices, exact playback timing, and registered joint landmarks. Surface contacts are checked separately.',
  exactReturn: true, tracks: rows};
await mkdir(output, {recursive: true});
await Promise.all([
  writeFile(join(output, 'r4-spine-rigid.json'), JSON.stringify(tracks.rigid)),
  writeFile(join(output, 'r4-spine-flexed.json'), JSON.stringify(tracks.flexed)),
  writeFile(join(output, 'r4-spine-report.json'), JSON.stringify(report, null, 2) + '\n'),
]);
console.log(JSON.stringify(report, null, 2));
