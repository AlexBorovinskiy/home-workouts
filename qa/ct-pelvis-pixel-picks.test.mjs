import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import fs from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import test from 'node:test';
import {loadPelvisPixelPicks} from './ct-pelvis-pixel-picks.mjs';

test('pins the view manifest and preserves valid partial pixel annotations', async t => {
  const directory = await fs.mkdtemp(path.join(os.tmpdir(), 'ct-pixel-picks-'));
  t.after(() => fs.rm(directory, {recursive: true, force: true}));
  const view = {
    file: 'ct-pelvis-left-lateral.png', side: 'L', meshId: 'CTPelvis/HIP_LEFT.stl',
    source: {sha256: 'a'.repeat(64)}, viewportPx: {left: 0, top: 0, width: 900, height: 900}
  };
  const manifest = JSON.stringify({
    version: 1, reference: {sequenceId: 'synthetic-rest', frameIndex: 0}, views: [view]
  });
  await fs.writeFile(path.join(directory, 'manifest.json'), manifest);
  const pick = {file: view.file, x: 140, y: 300, evidence: 'Synthetic annotation'};
  const input = {
    manifestFile: 'manifest.json', manifestSha256: createHash('sha256').update(manifest).digest('hex'),
    picks: {LASI: pick}
  };
  const inputPath = path.join(directory, 'picks.json');
  const write = value => fs.writeFile(inputPath, JSON.stringify(value));
  await write(input);
  const result = await loadPelvisPixelPicks(inputPath);
  assert.deepEqual(result.annotations, [{
    label: 'LASI', view, pixel: {x: 140, y: 300}, evidence: 'Synthetic annotation'
  }]);
  assert.deepEqual(result.missingLabels, ['RASI', 'LPSI', 'RPSI']);

  await write({...input, picks: {RASI: pick}});
  await assert.rejects(loadPelvisPixelPicks(inputPath), /matching isolated view/);
  await write({...input, picks: {LASI: {...pick, y: 900}}});
  await assert.rejects(loadPelvisPixelPicks(inputPath), /inside the pickable view/);
  await write({...input, manifestSha256: '0'.repeat(64)});
  await assert.rejects(loadPelvisPixelPicks(inputPath), /SHA256 mismatch/);
});
