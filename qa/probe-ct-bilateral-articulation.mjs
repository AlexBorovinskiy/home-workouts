import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFile} from 'node:fs/promises';
import {buildCtBilateralArticulation} from './ct-bilateral-articulation.mjs';

const [plantedPath, hipPath, kneePath] = process.argv.slice(2);
assert(plantedPath && hipPath && kneePath, 'Pass the verified planted-leg, hip and knee report JSON paths');
const files = await Promise.all([plantedPath, hipPath, kneePath].map(file => readFile(file)));
const [planted, hip, knee] = files.map(file => JSON.parse(file));
const result = buildCtBilateralArticulation({
  planted, hip, knee, ankleAdvancesDeg: Array.from({length: 9}, (_, i) => i * .25), maxAddedKneeDeg: 6,
});
const inputsSha256 = Object.fromEntries(['planted', 'hip', 'knee'].map((key, i) => [key, createHash('sha256').update(files[i]).digest('hex')]));
console.log(JSON.stringify({
  ...result, inputsSha256,
  scope: 'CT mesh placements with two fixed feet, a shared pelvis and calibrated patellar tethers. Mesh surface clearance and whole-body support are pending.',
}, null, 2));
