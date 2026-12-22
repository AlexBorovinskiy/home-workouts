// Viewer path only. A seek2 profile can be tested here without opening the target.
import assert from 'node:assert/strict';
import {lstatSync, readFileSync} from 'node:fs';
import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import {digest} from './archive.mjs';
import {clockFixture, loadInput} from './check.mjs';
import {importReplay} from './importer.mjs';
import {profileSource} from './sacrum.mjs';
import {createSourceComparison} from './sync.mjs';
import {auditTimes} from './weld-check.mjs';

async function profile(kind, path) {
  const stat = lstatSync(path);
  assert.ok(stat.isFile() && stat.size <= 100000, 'profile-file');
  const raw = readFileSync(path);
  const source = await profileSource(kind, raw);
  await assert.rejects(profileSource(kind), /profile-required/);
  await assert.rejects(profileSource(kind === 'c05' ? 'seek2' : 'c05', raw), /profile-kind/);
  for (const token of ['"driver":"','"t":','"holdUntil":','"pitchDeg":','"midM":[']) {
    const copy = Uint8Array.from(raw), offset = raw.indexOf(token);
    assert.ok(offset >= 0, 'fixture');
    copy[offset + token.length] ^= 1;
    await assert.rejects(profileSource(kind, copy), /profile-identity/);
  }
  const t = source.clock[1].t, frame = source.sample(t);
  assert.throws(() => source.solve(null, t), /sacrum-source/);
  assert.throws(() => source.solve({...frame}, t), /sacrum-source/);
  assert.throws(() => source.solve(frame, 0), /sacrum-desync/);
  assert.throws(() => source.sample(t, frame.world), /sacrum-no-override/);
  return {raw, source};
}

async function subsetProfile(path) {
  const {source} = await profile('seek2', path);
  const rows = [], seen = new Set();
  auditTimes(source.clock, t => {
    rows.push(source.solve(source.sample(t), t));
    seen.add(t);
  });
  assert.ok(rows.length === 1150 && seen.size === 1149);
  const fingerprint = body => digest(new Float64Array(rows.flatMap(p => p[body].elements)));
  const sacrum = await fingerprint('sacrum'), pelvis = await fingerprint('pelvis');
  // Node/V8 Float64LE, pinned to the two source-only hashes of bc1de484.
  assert.equal(sacrum, 'e89fb861d003bb59888894d97004a5d2d644545f56614b81806183b47f9ab101');
  assert.equal(pelvis, '3ef8b8b5b964c877b56901c1edb728dd851df016105540dd47939c81564c83e1');
  return {scope:source.provenance.scope, solves:rows.length, uniqueTimes:seen.size,
    sacrum, pelvis, seek2Archives:0, renderedMeshes:0, fullRegisteredFK:0};
}

async function exercise(kind, raw) {
  const demo = kind === 'demo', slots = demo ? [0,1,2] : [107,127,128];
  const input = await loadInput(kind);
  const data = await importReplay(T, input);
  const pair = await createSourceComparison(input, data, raw);
  const meshes = slots.map(i => pair.scene.children[i]);
  assert.ok(pair.continuous && !pair.output && pair.sacrumOutput === meshes[0]);
  const counts = {}, metrics = {sacrumMaxAbs:0, bodyMaxMm:0};
  auditTimes(data.frames, (t, group) => {
    const p = data.playback.seek(t);
    const r = pair.sample(p,t);
    const [a,b,c] = meshes;
    assert.ok(pair.verify(p) === r && r.sacrum.slot === slots[0] && r.knee === null &&
      r.sacrum.method === 'composeMatrixPose' && r.pelvis.method === 'composeMatrixPose' &&
      r.pelvis.external === null && r.engineCount === 3 && r.sourceCount === data.objects.length-3 &&
      r.bodyCount === 2 && (demo || b.matrix === c.matrix) && a.matrix !== b.matrix, 'view');
    assert.ok(meshes.every((m,i) => m.visible && m.matrix !== data.objects[slots[i]].matrix &&
      Object.isFrozen(m.matrix.elements) && m.matrixWorld.equals(m.matrix)), 'objects');
    const sample = counts[group] ??= {times:0, held:0};
    sample.times++;
    if (p.held) sample.held++;
    assert.equal(r.pelvis.sampling, data.frames[p.index].t === t ? 'key' : p.held ? 'hold' : 'interpolated');
    metrics.sacrumMaxAbs = Math.max(metrics.sacrumMaxAbs, r.sacrum.error.maxAbs);
    metrics.bodyMaxMm = Math.max(metrics.bodyMaxMm,...r.pelvis.errors.map(e => e.translationMm));
    if (!demo || group === 'keys') {
      assert.ok(r.pelvis.errors.every(e => e.translationMm < .01 && e.rotationMaxAbs < 1e-6), 'weld');
    }
  });
  assert.ok(metrics.sacrumMaxAbs < 1e-12);
  assert.equal(counts.keys.times, demo ? 33 : 337);
  assert.equal(counts.temporalMidpoints.times, counts.keys.times-1);
  // Perturb only a disposable LEFT working matrix, never any source frame.
  const t = 2.25, p = data.playback.seek(t);
  pair.sample(p,t);
  const predicted = meshes.map(m => m.matrix.clone());
  const anchor = data.objects[slots[0]];
  anchor.matrix.elements[12] += .01;
  const changed = pair.sample(p,t);
  assert.ok(Math.abs(changed.sacrum.error.translationMm - 10) < 1e-8 &&
    meshes.every((m,i) => m.matrix.equals(predicted[i])), 'recorded-107-leak');
  data.playback.seek(t);
  pair.sample(p,t);
  for (const [i,m] of meshes.entries()) {
    for (const fake of [m.matrix.clone(), data.objects[slots[i]].matrix]) {
      m.matrix = fake;
      assert.throws(() => pair.verify(p), /engine-substitution/);
      pair.sample(p,t);
    }
  }
  if (!demo) {
    const [left,right] = pair.pelvisOutputs;
    [left.geometry,right.geometry] = [right.geometry,left.geometry];
    assert.throws(() => pair.verify(p), /weld-binding/);
    [left.geometry,right.geometry] = [right.geometry,left.geometry];
    await assert.rejects(createSourceComparison({...input},data,raw), /source-origin/);
  } else {
    await assert.rejects(createSourceComparison(input,data,new Uint8Array()), /profile-kind/);
  }
  for (const patch of [{time:2}, {held:false}, {u:.5}, {index:p.index+1}, {depth:p.depth+1}]) {
    assert.throws(() => pair.sample({...p,...patch},t), /time-desync|profile-clock/);
    assert.ok(meshes.every(m => !m.visible), 'stale-visible');
  }
  const frames = clockFixture(data.frames);
  frames[data.playback.bottom].holdUntil -= .01;
  await assert.rejects(createSourceComparison({...input,frames},{...data,frames},raw), /profile-clock/);
  pair.sample(p,t);
  assert.equal((await data.capture()).sha256, data.initial.sha256);
  pair.dispose();
  data.dispose();
  return {kind, counts, ...metrics, leftPerturbationMm:10, computedMeshes:3, bodies:2,
    originalMeshes:input.meshes.length-3, seek2Archives:0, fullRegisteredFK:0};
}

try {
  const [mode, path, ...extra] = process.argv.slice(2);
  assert.ok(!extra.length && ((mode === '--demo' && !path) ||
    (['--public-c05','--subset-profile'].includes(mode) && path)), 'arguments');
  const report = mode === '--subset-profile' ? await subsetProfile(path)
    : mode === '--demo' ? await exercise('demo') : await exercise('c05', (await profile('c05',path)).raw);
  console.log(JSON.stringify(report));
} catch (err) {
  const reason = /^[a-z0-9-]{1,48}$/.test(err.message) ? err.message : 'validation';
  console.error(JSON.stringify({status:'BLOCKED', reason, verdict:null}));
  process.exitCode = 1;
}
