import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFile, writeFile} from 'node:fs/promises';
import {resolve} from 'node:path';

const [atlasFile, replayFile, bundleFile, outputFile] = process.argv.slice(2);
assert(atlasFile && replayFile && bundleFile && outputFile,
  'Pass the pinned ankle atlas HTML, planted-leg.json, JavaScript bundle and output HTML path');

const hash = data => createHash('sha256').update(data).digest('hex');
const [atlasHtml, replayBytes, bundle, template] = await Promise.all([
  readFile(atlasFile, 'utf8'), readFile(replayFile), readFile(bundleFile, 'utf8'),
  readFile(new URL('./ct-linked-ankle-replay.html', import.meta.url), 'utf8'),
]);
const atlasSha256 = hash(atlasHtml);
const reportSha256 = hash(replayBytes);
assert.equal(atlasSha256, 'e0d2b051537015a19a0f986f1b2cff87e5d74da9c550fc7c7b0740f0d0a3d559');
assert.equal(reportSha256, 'a9494b6e5fcde7b2ba7013f134d940492ca27f9d360467a2a6bf3aa68fa7a341');
const embeddedAtlas = atlasHtml.match(/<script type="application\/json" id="atlas-data">([\s\S]*?)<\/script>/);
assert(embeddedAtlas, 'Missing the registered CT triangle payload');
const atlas = JSON.parse(embeddedAtlas[1]);
const report = JSON.parse(replayBytes);
assert.equal(report.rigReference, atlas.referenceSequence);
assert.equal(report.schema, 'ct-planted-leg-v1');
assert(Number.isFinite(report.planeYM));
const input = {floorYM:report.planeYM, source:{atlasSha256, reportSha256, rigReference:report.rigReference}, sides:{}};

for (const side of ['r', 'l']) {
  const row = report.sides[side];
  const {track, footMeshKeys} = row;
  assert.equal(track.rigReference, report.rigReference);
  assert.deepEqual(track.meshKeys, row.meshKeys);
  assert.equal(new Set(track.meshKeys).size, track.meshKeys.length);
  assert.equal(track.frames.length, 65);
  const first = track.frames[0];
  assert.equal(first.t, 0);
  assert.equal(first.angleDeg, row.standingAnkleDeg);
  assert.deepEqual(first.matrices, track.frames.at(-1).matrices);
  const checked = new Map(row.samples.filter(sample => sample.accepted).map(sample => [sample.angleDeg, sample]));
  const fixed = footMeshKeys.map(key => track.meshKeys.indexOf(key));
  assert.equal(fixed.length, 16);
  assert(fixed.every(index => index >= 0));
  const meshes = atlas.sides[side].meshes;
  assert.deepEqual(meshes.map(mesh => mesh.name), ['TIBIA', 'FIBULA', 'TALUS', 'CALCANEUS']);
  const trackFiles = track.meshKeys.map(key => JSON.parse(key)[4]);
  const indices = meshes.map(mesh => {
    const bytes = Buffer.from(mesh.positionsF32LE, 'base64');
    assert.equal(bytes.length, mesh.triangles * 9 * 4);
    assert.equal(hash(bytes), mesh.positionsSha256);
    const index = trackFiles.indexOf(mesh.id);
    assert(index >= 0, mesh.id);
    return index;
  });
  const frames = track.frames.map((frame, i) => {
    const sample = checked.get(frame.angleDeg);
    assert(sample && sample.intersectionPairs.length === 0);
    assert.deepEqual(frame.matrices, sample.matrices);
    assert.equal(frame.t, i * .075);
    for (const index of fixed) assert.deepEqual(frame.matrices[index], first.matrices[index]);
    for (const matrix of frame.matrices) {
      assert.equal(matrix.length, 16);
      assert(matrix.every(Number.isFinite));
    }
    return {t:frame.t, angleDeg:frame.angleDeg, matrices:indices.map(index => frame.matrices[index])};
  });
  for (const offset of [.5, 1]) assert(frames.some(frame => frame.angleDeg === first.angleDeg + offset));
  input.sides[side] = {meshes, frames, range:row.acceptedRangeDeg,
    contact:row.support.activePatchIds.map(id => id.slice(2)), ankleAxis:checked.get(first.angleDeg).ankleAxis};
}

const data = JSON.stringify(input).replaceAll('<', '\\u003c');
const html = template.replace('<!--REPLAY_JSON-->', () => data)
  .replace('<!--REPLAY_SCRIPT-->', () => bundle.replaceAll('</script', '<\\/script'));
await writeFile(outputFile, html);
console.log(`Built ${resolve(outputFile)} from 8 verified mesh buffers and two exact 65-frame tracks.`);
console.log('HTML SHA256 ' + hash(html));
