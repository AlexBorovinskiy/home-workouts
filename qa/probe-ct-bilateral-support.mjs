import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFile} from 'node:fs/promises';
import {auditCtBilateralSupport} from './ct-bilateral-support.mjs';

const names = ['track', 'articulation', 'planted', 'hip', 'softStance', 'wholeBodyTrack'];
const paths = process.argv.slice(2);
assert(paths.length === 5 || paths.length === 6,
  'Pass bilateral-track, bilateral-articulation, planted-leg, ct-hip and soft-contact-stance JSON, with optional whole-body track JSON');
const files = await Promise.all(paths.map(file => readFile(file)));
const input = Object.fromEntries(files.map((file, i) => [names[i], JSON.parse(file)]));
const report = auditCtBilateralSupport(input);
const inputsSha256 = Object.fromEntries(files.map((file, i) => [names[i], createHash('sha256').update(file).digest('hex')]));
console.log(JSON.stringify({...report, inputsSha256}, null, 2));
