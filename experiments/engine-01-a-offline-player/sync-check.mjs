// Native Node entry for the same comparison used by the two browser views.
import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {lstatSync, readFileSync} from 'node:fs';
import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import {digest, clockDigest} from './archive.mjs';
import {clockFixture, loadInput} from './check.mjs';
import {importReplay, worldPlayback} from './importer.mjs';
import {readProducer} from './knee.mjs';
import {checkSampleClock, createComparison} from './sync.mjs';
import {auditWeld, publicSacrum, publicTracks, subsetSacrum, weldControls} from './weld-check.mjs';

const core = '63a1954bfad0e5ec25b329adfa90b109fb534c81';
const coreHash = 'a5f3b7394efb4d3a91ca58b4060ab7b768ec623483bf53b103f3715d6759442b';

function need(ok, reason) {
  if (!ok) throw new Error(reason);
}

function local(file) {
  const st = lstatSync(file);
  need(st.isFile() && st.size > 0 && st.size <= 16 * 1024 * 1024, 'donor-file');
  return readFileSync(file);
}

async function checkProducer() {
  const raw = execFileSync('git', ['--no-lazy-fetch', '--no-replace-objects', 'cat-file', 'blob',
    '643b9b0ca99fe01cfcf00577054637bb0aa9ea2f'], {cwd: import.meta.dirname, maxBuffer: 3000000,
    stdio: ['ignore', 'pipe', 'ignore']});
  const rows = await readProducer(raw);
  raw[0] ^= 1;
  await assert.rejects(() => readProducer(raw), /identity-lower/);
  return {scope:'producer-clock-only', keys:rows.length, clock:await clockDigest(rows), computed:0};
}

async function controls(input, data, pair) {
  const denied = [];
  const at = time => data.playback.seek(time);
  const solve = time => pair.sample(at(time), time);
  const reject = (label, fn, reason) => {
    assert.throws(fn, e => e.message === reason);
    denied.push(label);
  };
  const {parent, child} = solve(2);
  const external = data.objects[parent], original = data.objects[child], mesh = pair.scene.children[child];
  const pose = at(2);
  reject('other-time', () => pair.sample(pose,2.25), 'time-desync');
  reject('other-index', () => pair.sample({...pose,index:pose.index-1},2), 'time-desync');
  reject('hold-alpha', () => pair.sample({...pose,u:.5},2), 'time-desync');
  assert.equal(mesh.visible, false);
  external.name = 'thigh-l';
  reject('parent-id', () => solve(2), 'external-parent');
  external.name = 'thigh-r';
  external.matrix.copy(data.objects[parent+1].matrix);
  reject('wrong-parent-matrix', () => pair.sample(pose,2), 'external-parent');
  solve(2);
  const fromCore = mesh.matrix.clone();
  assert.notStrictEqual(original.matrix, mesh.matrix);
  // Alter only the reference. A hidden replay copy would now move the prediction too.
  original.matrix.elements[12] += .01;
  const divergent = pair.sample(pose,2);
  assert.ok(Math.abs(divergent.translationMm - 10) < 1e-9 && mesh.matrix.equals(fromCore));
  solve(2);
  mesh.matrix = original.matrix;
  reject('reference-alias', () => pair.verify(pose), 'engine-substitution');
  solve(2);
  mesh.matrix = mesh.matrix.clone();
  reject('bit-identical-copy', () => pair.verify(pose), 'engine-substitution');
  solve(2.25);
  mesh.matrix = original.matrix;
  mesh.visible = true;
  reject('gap-fallback', () => pair.verify(at(2.25)), 'engine-gap');
  solve(2);
  reject('stale-view', () => pair.verify(at(0)), 'time-desync');
  const stale = at(2);
  at(0);
  reject('stale-parent', () => pair.sample(stale,2), 'external-parent');
  const shifted = clockFixture(data.frames), old = shifted[1].t;
  shifted[1].t += .001;
  reject('shifted-clock', () => checkSampleClock(data.frames, shifted, at(old), old), 'time-desync');
  const offKey = worldPlayback(T, [], shifted).seek(old);
  reject('shifted-pose', () => pair.sample(offKey, old), 'time-desync');
  await assert.rejects(() => createComparison({...input,kind:'seek2'},data), /source-origin/);
  denied.push('demo-as-B');
  await assert.rejects(() => createComparison(input,data,{}), /unsupported-pair/);
  denied.push('foreign-donor');
  solve(0);
  await data.capture();
  return {denied, perturbedTargetMm:divergent.translationMm};
}

async function audit(kind, file, donors) {
  const input = await loadInput(kind, file);
  const data = await importReplay(T, input);
  let pair;
  try {
    pair = await createComparison(input, data, donors);
    const frames = data.frames;
    const halves = pair.pelvisOutputs.length;
    const report = {scope:kind === 'demo' ? 'synthetic-74-to-80' : kind + '-external-107-to-pelvis',
      core, node:process.version, three:T.REVISION, clock:data.clockHash, keys:frames.length,
      computedPerKey:halves + Number(!!pair.output), originalPerKey:data.objects.length - halves - Number(!!pair.output),
      fullRegisteredFK:0, verdict:null};
    if (halves) {
      report.weld = auditWeld(data, pair);
      report.source = data.sourceHash;
      report.objects = (await data.capture()).sha256;
      if (kind === 'c05') report.controls = await weldControls(data, pair);
      if (!pair.output) return report;
      report.scope += '-and-external-19-to-0';
    }
    let maxAbs = 0, maxTranslationMm = 0, disabled = 0;
    const probe = t => {
      const pose = data.playback.seek(t);
      const summary = pair.sample(pose,t);
      pair.scene.updateMatrixWorld(true);
      need(pair.verify(pose) === summary && summary.time === t && summary.index === pose.index,
        'synchronization');
      return summary;
    };
    const gap = t => {
      const observation = probe(t);
      need(observation.engineCount === halves && observation.knee.method === null &&
        observation.maxAbs === null && observation.translationMm === null &&
        !pair.scene.children[observation.child].visible, 'gap-substitution');
      disabled++;
    };
    for (let i = 0; i < frames.length; i++) {
      const t = frames[i].t, r = probe(t);
      need(r.index === i && r.engineCount === halves + 1 && r.knee.method === 'composeMatrixPose' &&
        r.sourceCount === data.objects.length - halves - 1 && r.parent === (kind === 'demo' ? 74 : 19) &&
        r.child === (kind === 'demo' ? 80 : 0), 'single-child');
      const child = pair.scene.children[r.child];
      need(child.visible && child.matrix !== data.objects[r.child].matrix &&
        child.matrixWorld.equals(child.matrix), 'child-object');
      maxAbs = Math.max(maxAbs,r.maxAbs);
      maxTranslationMm = Math.max(maxTranslationMm,r.translationMm);
      if (i+1 < frames.length) {
        const mid = (t + frames[i+1].t)/2;
        need(pair.keyTime(mid) === t && pair.keyTime(t) === t, 'stepped-clock');
        gap(mid);
      }
    }
    for (const t of [2.25, 2.5 - 1e-8, 2.5, 2.5 + 1e-8, (2.5 + frames[data.playback.bottom + 1].t)/2]) gap(t);
    report.knee = {keys:frames.length, disabled, maxAbs, maxTranslationMm};
    if (kind === 'demo') {
      need(maxAbs < 1e-12 && maxTranslationMm < 1e-9, 'demo-geometry');
      report.controls = await controls(input, data, pair);
    }
    return report;
  } finally {
    pair?.dispose();
    data.dispose();
  }
}

async function main(args) {
  need(await digest(readFileSync(new URL('../../motion-core/kinematics.mjs',import.meta.url))) === coreHash,
    'core-version');
  if (args.length === 1 && args[0] === '--producer-clock') return checkProducer();
  if (args.length === 1 && args[0] === '--demo') return audit('demo');
  if (args.length === 1 && args[0] === '--public-c05') return audit('c05');
  if (args.length === 1 && args[0] === '--public-tracks') {
    return {core, node:process.version, three:T.REVISION, ...await publicTracks()};
  }
  if (args.length === 1 && args[0] === '--public-sacrum') {
    return {core, node:process.version, three:T.REVISION, ...await publicSacrum()};
  }
  if (args[0] === '--sacrum-subset') {
    const paths = [args[1]];
    const rest = args.slice(2);
    if (rest[0] === '--source-dir') paths.push(rest.splice(0,2)[1]);
    const path = p => p && !p.startsWith('--');
    const only = rest.length === 1 && rest[0] === '--source-only';
    need(paths.every(path) && (only || (rest.length === 2 && rest[0] === '--seek2' && path(rest[1]))),
      'arguments');
    return {core, node:process.version, three:T.REVISION, ...await subsetSacrum(paths, only ? null : rest[1])};
  }
  if (args.length === 2 && args[0] === '--seek2') return audit('seek2', args[1]);
  if (args.length === 5 && args[0] === '--seek2') {
    return audit('seek2', args[1], {track:local(args[2]), knee:local(args[3]), lower:local(args[4])});
  }
  throw new Error('arguments');
}

main(process.argv.slice(2)).then(result => console.log(JSON.stringify(result))).catch(err => {
  const reason = /^[a-z0-9-]{1,48}$/.test(err.message) ? err.message : 'input-or-check';
  console.error(JSON.stringify({status:'BLOCKED', reason, verdict:null}));
  process.exitCode = 1;
});
