import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { join } from 'node:path';

const [folder, archivedFile] = process.argv.slice(2);
assert(folder && archivedFile, 'Pass the trial results and pinned axial surface report');
const read = file => readFile(file, 'utf8').then(JSON.parse);
const [rigid, flexed, surfaces, archived, support, rigidSupport] = await Promise.all([
  ...['ct-bilateral-axial-track', 'ct-bilateral-lumbar-track', 'axial-surface'].map(
    name => read(join(folder, name + '.json')),
  ),
  read(archivedFile),
  read(join(folder, 'bilateral-lumbar-support.json')),
  read(join(folder, 'bilateral-axial-support.json')),
]);
assert.equal(flexed.rigReference, rigid.rigReference);
assert.equal(flexed.floorY, rigid.floorY);
assert.equal(flexed.meshKeys.length, 160);
assert.deepEqual(flexed.meshKeys, rigid.meshKeys);
assert.equal(flexed.frames.length, 17);
assert.equal(flexed.frames.length, surfaces.tracks.flexed.length);
assert.equal(surfaces.pairTestsPerFrame, 9);
assert.deepEqual(surfaces.registrations, archived.registrations);
assert.deepEqual(surfaces.baseline, archived.baseline);
assert.deepEqual(surfaces.tracks.rigid, archived.tracks.rigid);
const stable = rigid.meshKeys.flatMap((key, slot) => {
  const [group, , body] = JSON.parse(key);
  return ['CTLower', 'CTFemur', 'CTPelvis'].includes(group) || body === 'sacrum' ? [slot] : [];
});
assert.equal(stable.length, 45);
assert.deepEqual(flexed.frames[0].matrices, rigid.frames[0].matrices);
assert.deepEqual(flexed.frames.at(-1).matrices, rigid.frames.at(-1).matrices);
for (const [i, frame] of flexed.frames.entries()) {
  const ref = rigid.frames[i];
  assert.equal(frame.t, ref.t);
  assert.equal(frame.ankleAdvanceDeg, ref.ankleAdvanceDeg);
  assert.equal(frame.lumbarFlexDeg, ref.ankleAdvanceDeg);
  assert(frame.maxAttachmentErrorMm < 1e-8, 'A connected anchor separated during flexion');
  for (const slot of stable) assert.deepEqual(frame.matrices[slot], ref.matrices[slot]);
}
const frames = surfaces.tracks.flexed;
const changes = frames.flatMap(({t, relativeToRigid}) =>
  relativeToRigid.changedIntersectingTriangleCounts.map(row => ({t, ...row})));
const increases = changes.filter(({before, after}) => after > before);
const added = frames.flatMap(({t, relativeToRigid}) => relativeToRigid.added.map(pair => ({t, pair})));
const cleared = frames.flatMap(({t, relativeToRigid}) => relativeToRigid.cleared.map(pair => ({t, pair})));
const directionDisagreement = frames.reduce((sum, frame) =>
  sum + frame.pairs.filter(pair => pair.directionDisagrees).length, 0);
const truncated = frames.reduce((sum, frame) =>
  sum + frame.pairs.filter(pair => pair.truncated).length, 0);
const peak = flexed.frames.findIndex(frame => frame.lumbarFlexDeg === flexed.lumbarFlexion.maxDeg);
assert(peak > 0);
assert(flexed.frames[peak].matrices.some((matrix, i) =>
  matrix.some((value, j) => value !== rigid.frames[peak].matrices[i][j])));
console.log(JSON.stringify({
  status: 'diagnostic candidate',
  meshCount: flexed.meshKeys.length,
  frameCount: flexed.frames.length,
  stableMatricesPerFrame: stable.length,
  pairCount: surfaces.pairTestsPerFrame,
  directedCasts: 2 * frames.length * surfaces.directedCastsPerFrame,
  maxFlexDeg: flexed.lumbarFlexion.maxDeg,
  maxAttachmentErrorMm: Math.max(...flexed.frames.map(frame => frame.maxAttachmentErrorMm)),
  standingCrossings: surfaces.baseline.filter(pair => pair.hit).map(pair => pair.pair),
  comparison: {
    added, cleared, increasedCountSamples: increases.length,
    firstIncrease: increases[0] ?? null, changedCountSamples: changes.length,
    directionDisagreement, truncated,
    peak: frames[peak].pairs.map(pair => ({
      pair: pair.pair, rigidHits: surfaces.tracks.rigid[peak].pairs.find(row => row.pair === pair.pair).triangleHits ?? 0,
      flexedHits: pair.triangleHits ?? 0, segmentBoundsWorldMm: pair.segmentBoundsWorldMm ?? null,
    })),
  },
  support: {
    rigidMinimumCompressedMm: rigidSupport.minimumCompressedShellMarginMm,
    flexedMinimumCompressedMm: support.minimumCompressedShellMarginMm,
    rigidPeakCompressedMm: rigidSupport.samples[peak].worstCompressedShellMarginMm,
    flexedPeakCompressedMm: support.samples[peak].worstCompressedShellMarginMm,
    flexedFirstOutside: support.firstOutside,
  },
}, null, 2));
