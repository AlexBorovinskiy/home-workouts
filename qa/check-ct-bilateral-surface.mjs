import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {join} from 'node:path';

const [folder] = process.argv.slice(2);
assert(folder, 'Pass the bilateral CT results directory');
const read = async name => JSON.parse(await readFile(join(folder,name),'utf8'));
const [candidate, report, summary] = await Promise.all([
  read('bilateral-articulation.json'), read('bilateral-surface.json'), read('summary.json'),
]);
assert.equal(report.schema,'ct-bilateral-surface-v1');
assert.equal(report.rigReference,candidate.rigReference);
assert.deepEqual(report.inputsSha256,candidate.inputsSha256);
assert.deepEqual(report.pairTestsPerSample,{right:105,left:105,crossSide:441,hipSeating:2});
assert.equal(report.samples.length,9);
assert.equal(summary.sampled,9);
assert.equal(summary.accepted,report.samples.filter(sample => sample.accepted).length);
assert.deepEqual(report.firstRejected,report.samples.find(sample => !sample.accepted) ?? null);
assert.deepEqual(summary.firstRejected,report.firstRejected);
assert.equal(report.gallery.length,45);
assert.equal(new Set(report.gallery.map(row => row.file)).size,45);
const views = ['front','side','oblique','hips','knees'];
const sides = ['r','l'];
for (const [index, sample] of report.samples.entries()) {
  assert.equal(sample.ankleAdvanceDeg,index*.25);
  for (const side of sides) {
    const row = sample.legs[side];
    assert.equal(row.footMatrixError,0);
    assert(Number.isFinite(row.groundGapMm));
    assert.equal(typeof row.hip.allowed,'boolean');
  }
  const matches = report.gallery.filter(row => row.ankleAdvanceDeg === sample.ankleAdvanceDeg);
  assert.deepEqual(matches.map(row => row.view),views);
  for (const row of matches) {
    assert.equal(row.accepted,sample.accepted);
    assert.match(row.file,/^bilateral-[0-9]{3}-(front|side|oblique|hips|knees)\.jpg$/);
    const bytes = await readFile(join(folder,row.file));
    assert(bytes.length>1000&&bytes[0]===0xff&&bytes[1]===0xd8&&bytes.at(-2)===0xff&&bytes.at(-1)===0xd9);
  }
}
const firstRejected = report.samples.findIndex(sample => !sample.accepted);
const allowedCount = firstRejected < 0 ? report.samples.length : firstRejected;
if (allowedCount < 2) {
  assert.equal(summary.trackFrames,0);
  await assert.rejects(read('bilateral-track.json'),{code:'ENOENT'});
} else {
  const track = await read('bilateral-track.json');
  assert.equal(track.rigReference,candidate.rigReference);
  assert.equal(track.floorY,candidate.planeYM);
  assert.equal(track.meshKeys.length,44);
  assert.equal(new Set(track.meshKeys).size,44);
  assert.equal(track.frames.length,2*allowedCount-1);
  assert.equal(summary.trackFrames,track.frames.length);
  assert.deepEqual(track.frames[0].matrices,track.frames.at(-1).matrices);
  for (const [index, frame] of track.frames.entries()) {
    const matched = candidate.samples[Math.min(index,track.frames.length-1-index)];
    assert.equal(frame.ankleAdvanceDeg,matched.ankleAdvanceDeg);
    assert.equal(frame.t,index*.15);
    const matrices = sides.flatMap(side => [...matched.sides[side].matrices,matched.pelvisMatrices[side]]);
    assert.deepEqual(frame.matrices,matrices);
  }
}
console.log('Verified bilateral CT surface sample grid, captured views, and exact accepted track closure.');
