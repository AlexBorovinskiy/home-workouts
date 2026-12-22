// Node companion for the same importer used by the actual player and snapshot button.
import {execFileSync} from 'node:child_process';
import {constants, openSync, closeSync, fstatSync, lstatSync, readFileSync, writeFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {fileURLToPath} from 'node:url';
import {inflateRawSync} from 'node:zlib';
import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import {digest, identify, openArchive} from './archive.mjs';
import {importReplay} from './importer.mjs';
import {demoInput} from './demo.mjs';

const c05Blob = 'bdb796e4981658004197f34541ecdd5084b69aea';
const vendorHash = '100a695a1f790c119eb782ba37f86ff3fa5aefedda4dfec4b601973b14ba5f66';
const self = fileURLToPath(import.meta.url);

function requireInput(ok, code) {
  if (!ok) throw new Error(code);
}

export function publicBytes() {
  try {
    return execFileSync('git', ['--no-lazy-fetch', '--no-replace-objects', 'cat-file', 'blob', c05Blob],
      {cwd: import.meta.dirname, stdio: ['ignore', 'pipe', 'ignore'], maxBuffer: 51_000_000,
        env: {...process.env, GIT_TERMINAL_PROMPT:'0'}});
  } catch {
    throw new Error('public-object-unavailable');
  }
}

function localArchive(path, kind) {
  requireInput(lstatSync(path).isFile(), 'archive-file');
  const fd = openSync(path, constants.O_RDONLY | (constants.O_NOFOLLOW || 0));
  try {
    const info = fstatSync(fd);
    requireInput(info.isFile() && identify(info.size) === kind, 'wrong-source');
    return readFileSync(fd);
  } finally {
    closeSync(fd);
  }
}

export async function loadInput(kind, file) {
  const vendor = new URL('../../opensim-lab/vendor/three-anatomy.mjs', import.meta.url);
  requireInput(await digest(readFileSync(vendor)) === vendorHash, 'three-version');
  if (kind === 'demo') return demoInput(T);
  const data = file ? localArchive(file, kind) : publicBytes();
  return openArchive(data, kind, bytes => inflateRawSync(bytes));
}

// Detached negative fixtures carry timing only. No source frame or matrix aliases.
export function clockFixture(frames) {
  return frames.map(({t, phase, pelvisDropMm, holdUntil}) => ({t, phase, pelvisDropMm, holdUntil}));
}

// Verify copying and timing against each source key, never infer a registration.
export function checkPlayback(data) {
  const {frames, playback, objects, scene} = data;
  function at(time, index, held) {
    const state = playback.seek(time);
    requireInput(state.index === index && state.time === time && state.u === 0 && state.held === held,
      'pose-clock');
    scene.updateMatrixWorld(true);
    objects.forEach((mesh, j) => {
      const row = frames[index].matrices[j];
      requireInput(mesh.isMesh && mesh.parent === scene &&
        row.every((v, k) => v === mesh.matrix.elements[k] && v === mesh.matrixWorld.elements[k]), 'world-copy');
    });
  }
  const bottom = playback.bottom, f = frames[bottom];
  requireInput(f.holdUntil === 2.5 && playback.end === 4.5 &&
    frames.filter(frame => frame.holdUntil !== undefined).length === 1, 'hold-shape');
  frames.forEach((frame, index) => at(frame.t, index, index === bottom));
  at((f.t + f.holdUntil) / 2, bottom, true);
  at(f.holdUntil, bottom, true);
  const first = playback.seek((f.holdUntil + frames[bottom + 1].t) / 2);
  requireInput(!first.held && first.index === bottom && Math.abs(first.u - .5) < 1e-10, 'resume');
  at(0, 0, false);
  return {keys: frames.length, bottom, holdUntil: f.holdUntil, end: playback.end,
    sourceKeyCopies: frames.length * objects.length};
}

async function main(args) {
  if (args.length === 1 && args[0] === '--help') {
    console.log('node check.mjs (--demo | --public-c05 | --c05 ZIP | --seek2 ZIP) [--snapshot NEW.json]');
    return;
  }
  const flag = args.shift();
  const kind = {'--public-c05':'c05', '--c05':'c05', '--seek2':'seek2', '--demo':'demo'}[flag];
  const file = ['--c05', '--seek2'].includes(flag) ? args.shift() : null;
  const output = args.length === 2 && args[0] === '--snapshot' ? args[1] : null;
  requireInput(typeof kind === 'string' && (file === null || file) && (!args.length || output), 'arguments');
  const input = await loadInput(kind, file);
  const data = await importReplay(T, input);
  try {
    const time = checkPlayback(data);
    const {records, ...counts} = await data.capture();
    if (output) writeFileSync(output, JSON.stringify(records), {flag: 'wx', mode: 0o600});
    console.log(JSON.stringify({status: kind === 'demo' ? 'DEMO_ONLY' : 'LIVE_MESH_DIGEST_MATCH',
      source: kind, replaySha256: data.sourceHash, clockSha256JS: data.clockHash,
      node: process.version, three: T.REVISION, ...counts, ...time,
      registeredFKKeys: 0, registeredMidpoints: 0, registeredExtra: 0}));
  } finally {
    data.dispose();
  }
}

if (process.argv[1] && resolve(process.argv[1]) === self) {
  main(process.argv.slice(2)).catch(error => {
    const reason = /^[a-z0-9-]{1,48}$/.test(error.message) ? error.message : 'local-io-or-format';
    console.error(JSON.stringify({status: 'REJECTED', reason, registeredFKKeys: 0}));
    process.exitCode = 1;
  });
}
