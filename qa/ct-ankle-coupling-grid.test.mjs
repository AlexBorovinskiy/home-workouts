import assert from 'node:assert/strict';
import test from 'node:test';
import {scanCtAnkleCoupling} from './ct-ankle-coupling-grid.mjs';

test('scans all requested pairs per side including both sampled endpoints', () => {
  const ranges = {
    r: {ankle: [-25, 23], subtalar: [-23, 9], nominalSubtalarMin: -15},
    l: {ankle: [-16, 21], subtalar: [-35, 8], nominalSubtalarMin: -15},
  };
  const sharedHits = ['TIBIA–TALUS'];
  const checked = new Set();
  const report = scanCtAnkleCoupling({ranges, check(side, ankle, subtalar) {
    const key = [side, ankle, subtalar].join(':');
    assert.ok(!checked.has(key));
    checked.add(key);
    return ankle === 8 && subtalar === -15 ? sharedHits : [];
  }});
  sharedHits.length = 0;
  assert.equal(report.stepDeg, 1);
  assert.equal(report.sides.r.sampleCount, 16 * 9);
  assert.equal(report.sides.l.sampleCount, 14 * 21);
  assert.equal(checked.size, 16 * 9 + 14 * 21);
  assert.deepEqual(report.sides.r.ankleRangeDeg, [8, 23]);
  assert.deepEqual(report.sides.l.subtalarRangeDeg, [-35, -15]);
  assert.deepEqual(report.sides.l.rows[0], {ankleDeg: 8, subtalarDeg: -35, hits: []});
  assert.deepEqual(report.sides.l.rows.at(-1), {ankleDeg: 21, subtalarDeg: -15, hits: []});
  for (const side of Object.values(report.sides)) {
    assert.equal(side.collisionCount, 1);
    assert.equal(side.clearCount, side.sampleCount - 1);
    assert.deepEqual(side.rows.find(row => row.hits.length)?.hits, ['TIBIA–TALUS']);
  }
});

test('includes fractional upper endpoints and a degenerate sampled interval', () => {
  const side = {ankle: [-16, 9.5], subtalar: [-15, 8], nominalSubtalarMin: -15};
  const {sides} = scanCtAnkleCoupling({ranges: {r: side, l: side}, check: () => []});
  assert.deepEqual(sides.r.rows.map(row => [row.ankleDeg, row.subtalarDeg]), [
    [8, -15], [9, -15], [9.5, -15],
  ]);
});
