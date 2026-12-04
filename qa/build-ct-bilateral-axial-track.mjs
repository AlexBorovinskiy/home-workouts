import {createHash} from 'node:crypto';
import {readFile} from 'node:fs/promises';
import {extendCtBilateralAxialTrack} from './ct-bilateral-axial-track.mjs';

const paths = process.argv.slice(2);
if (paths.length !== 3) throw Error('Pass the verified bilateral track, articulation and soft-contact JSON files');
const input = await Promise.all(paths.map(file => readFile(file)));
const [track, candidate, softContact] = input.map(bytes => JSON.parse(bytes));
const result = extendCtBilateralAxialTrack({track, candidate, softContact});
const inputsSha256 = Object.fromEntries(['track', 'articulation', 'softContact'].map((key, index) =>
  [key, createHash('sha256').update(input[index]).digest('hex')]));
console.log(JSON.stringify({...result, inputsSha256}));
