import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {appendFileSync, existsSync, readFileSync, unlinkSync, writeFileSync} from 'node:fs';
import {join} from 'node:path';
import test from 'node:test';
import {launch, run, validateTimes} from './check.mjs';

for (const [times, singleSample, startsAtZero] of [
  [[0],    true,  true],
  [[0, 1], false, true],
  [[1],    true,  false],
  [[1, 2], false, false],
  [[],     false, false],
]) {
  test('validateTimes ' + JSON.stringify(times), () => {
    assert.deepEqual(validateTimes(times), {singleSample, startsAtZero});
  });
}

const sha = bytes => createHash('sha256').update(bytes).digest('hex');
const input = readFileSync(new URL('exercise.json', import.meta.url));
const manifest = JSON.parse(readFileSync(new URL('manifest.json', import.meta.url)));
const report = 'run-report.json', output = 'sample-times.json';

function refused(outcome, status, field, exit = 0) {
  assert.deepEqual([outcome.status, outcome.field, outcome.producerExit], [status, field, exit]);
  assert.ok(outcome.reason);
  assert.equal(outcome.result, null);
  assert.equal(outcome.report, undefined);
}

// Inject faults only after an actual successful child, before the receiver reads files.
function afterSuccess(change) {
  return run({invoke(dir) {
    const child = launch(dir);
    assert.equal(child.status, 0, child.stderr);
    change(dir, child);
    return child;
  }});
}

const old = {};
const good = afterSuccess((dir, child) => {
  old.dir = dir;
  old.stdout = child.stdout;
  old.report = readFileSync(join(dir, report));
  old.output = readFileSync(join(dir, output));
});

test('one synthetic sample, independently rehashed and linked to this invocation', () => {
  assert.equal(good.status, 'PASS');
  assert.equal(good.producerExit, 0);
  assert.equal(good.reportSha256, sha(old.report));
  assert.equal(good.report.outputSha256, sha(old.output));
  assert.equal(good.report.exerciseSha256, sha(input));
  assert.deepEqual(good.result, {...manifest, runId: good.report.runId, times: [0]});
  assert.deepEqual(good.report.upstreamTests, {singleSample: true, startsAtZero: true});
  assert.equal(existsSync(old.dir), false);
});

for (const [field, reason, overrides] of [
  ['manifest.exerciseVersion', 'unsupported version', {manifest: {...manifest, exerciseVersion: 'motion-core/exercise-v2'}}],
  ['manifest.exerciseVersion', 'missing version', {manifest: {...manifest, exerciseVersion: undefined}}],
  ['exercise.schema', 'unsupported version', {input: JSON.stringify({...JSON.parse(input), schema: 'unknown'})}],
  ['manifest.exerciseSha256', 'SHA-256 mismatch', {input: Buffer.concat([input, Buffer.from(' ')])}],
  ['manifest.producerSha256', 'SHA-256 mismatch', {manifest: {...manifest, producerSha256: '0'.repeat(64)}}],
]) test(`reject ${field} before launch for ${reason}`, () => {
  const outcome = run(overrides);
  refused(outcome, 'INPUT_REJECTED', field, null);
  assert.ok(outcome.reason.startsWith(reason));
});

for (const name of [report, output]) {
  for (const [fault, change] of [['missing', unlinkSync], ['empty', path => writeFileSync(path, '')],
    ['broken JSON', path => writeFileSync(path, '{')]]) {
    test(`exit 0 with ${fault} ${name}`, () => {
      refused(afterSuccess(dir => change(join(dir, name))), 'OUTPUT_REJECTED', name);
    });
  }
}

test('same inputs, stale report, output and matching stdout from a previous success', () => {
  const stale = afterSuccess((dir, child) => {
    assert.notEqual(dir, old.dir);
    writeFileSync(join(dir, report), old.report);
    writeFileSync(join(dir, output), old.output);
    child.stdout = old.stdout;
  });
  refused(stale, 'OUTPUT_REJECTED', 'report.runId');
  assert.notEqual(stale.runId, good.report.runId);
});

test('failed child with both previous files present never returns them', () => {
  const failed = run({invoke(dir) {
    writeFileSync(join(dir, report), old.report);
    writeFileSync(join(dir, output), old.output);
    const child = launch(dir); // exclusive creation collides with the earlier output
    assert.match(child.stderr, /EEXIST/);
    assert.deepEqual(readFileSync(join(dir, report)), old.report);
    assert.deepEqual(readFileSync(join(dir, output)), old.output);
    return child;
  }});
  refused(failed, 'INVOCATION_FAILED', 'producer', 1);
});

for (const [field, change] of [
  ['result.runId', dir => writeFileSync(join(dir, output), old.output)],
  ['report.outputSha256', dir => appendFileSync(join(dir, output), ' ')],
  ['exercise.json', dir => appendFileSync(join(dir, 'exercise.json'), ' ')],
  ['manifest.json', dir => writeFileSync(join(dir, 'manifest.json'), '{}')],
  ['stdout', (dir, child) => { child.stdout = old.stdout; }],
]) test('reject substituted ' + field, () => {
  refused(afterSuccess(change), 'OUTPUT_REJECTED', field);
});

for (const [key, value] of [['exerciseVersion', 'unknown'], ['exerciseSha256', '0'.repeat(64)], ['times', [1]]]) {
  test('substituted result.' + key + ' with a matching output hash', () => {
    const outcome = afterSuccess((dir, child) => {
      const path = join(dir, output);
      const bytes = JSON.stringify({...JSON.parse(readFileSync(path)), [key]: value});
      writeFileSync(path, bytes);
      child.stdout = JSON.stringify({...JSON.parse(child.stdout), outputSha256: sha(bytes)});
      writeFileSync(join(dir, report), child.stdout);
    });
    refused(outcome, 'OUTPUT_REJECTED', 'result.' + key);
  });
}

for (const [key, value] of [['exerciseVersion', 'unknown'], ['exerciseSha256', '0'.repeat(64)],
  ['status', 'infeasible'], ['upstreamTests', {}], ['upstreamTests', {singleSample: 1, startsAtZero: true}]]) {
  test('stdout and report agree but ' + key + ' is ' + JSON.stringify(value), () => {
    const outcome = afterSuccess((dir, child) => {
      child.stdout = JSON.stringify({...JSON.parse(child.stdout), [key]: value});
      writeFileSync(join(dir, report), child.stdout);
    });
    refused(outcome, 'OUTPUT_REJECTED', 'report.' + key);
  });
}

test('declared second sample produces exit 0 and solved with a failed check', () => {
  const exercise = JSON.parse(input);
  exercise.frames.push({...exercise.frames[0], t: 1});
  const bytes = Buffer.from(JSON.stringify(exercise));
  const outcome = run({input: bytes, manifest: {...manifest, exerciseSha256: sha(bytes)}});
  refused(outcome, 'CHECKS_FAILED', 'report.upstreamTests.singleSample');
});
