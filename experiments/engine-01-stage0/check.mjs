import {spawnSync} from 'node:child_process';
import {createHash, randomUUID} from 'node:crypto';
import {lstatSync, mkdtempSync, readFileSync, rmSync, writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {fileURLToPath} from 'node:url';
import {isDeepStrictEqual} from 'node:util';

const supported = 'motion-core/exercise-v1';
const sha = bytes => createHash('sha256').update(bytes).digest('hex');
const source = name => readFileSync(new URL(name, import.meta.url));

function requireField(ok, field, reason) {
  if (!ok) throw Object.assign(new Error(reason), {field});
}

function checkVersion(value, field) {
  requireField(value !== undefined, field, 'missing version');
  requireField(value === supported, field, `unsupported version, expected ${supported}`);
}

function parse(bytes, name) {
  try { return JSON.parse(bytes); }
  catch { requireField(false, name, 'invalid JSON'); }
}

function read(dir, name) {
  const path = join(dir, name);
  const info = lstatSync(path, {throwIfNoEntry: false});
  requireField(info, name, 'missing file');
  requireField(info.isFile() && info.nlink === 1, name, 'expected a regular file with one link');
  const bytes = readFileSync(path);
  requireField(bytes.toString().trim(), name, 'empty file');
  return bytes;
}

export function launch(dir) {
  return spawnSync(process.execPath, ['fixture-cli.mjs'], {cwd: dir, env: {}, encoding: 'utf8'});
}

// The receiver derives both checks from the verified samples alone.
export function validateTimes(times) {
  return {singleSample: times.length === 1, startsAtZero: times[0] === 0};
}

// Only the controls supply overrides. The command always uses the adjacent fixture.
export function run({manifest, input, invoke = launch} = {}) {
  const runId = randomUUID();
  let dir, producerExit = null, status = 'INPUT_REJECTED';
  try {
    manifest ??= parse(source('manifest.json'), 'manifest.json');
    checkVersion(manifest?.exerciseVersion, 'manifest.exerciseVersion');
    input ??= source('exercise.json');
    const producer = source('fixture-cli.mjs');
    const exercise = parse(input, 'exercise.json');
    checkVersion(exercise?.schema, 'exercise.schema');
    requireField(exercise.mechanism === 'parent-delta-samples-v1', 'exercise.mechanism', 'unsupported mechanism');
    const identity = {runId, exerciseVersion: supported, exerciseSha256: sha(input), producerSha256: sha(producer)};
    for (const key of ['exerciseSha256', 'producerSha256']) {
      requireField(identity[key] === manifest[key], 'manifest.' + key, 'SHA-256 mismatch');
    }

    dir = mkdtempSync(join(tmpdir(), 'engine-01-stage0-'));
    writeFileSync(join(dir, 'manifest.json'), JSON.stringify(identity));
    writeFileSync(join(dir, 'exercise.json'), input);
    writeFileSync(join(dir, 'fixture-cli.mjs'), producer);
    status = 'INVOCATION_FAILED';
    const child = invoke(dir);
    producerExit = child.status;
    requireField(!child.error && producerExit === 0, 'producer', child.error?.code ?? child.signal ?? 'nonzero exit');

    status = 'OUTPUT_REJECTED';
    for (const [name, digest] of [['exercise.json', identity.exerciseSha256], ['fixture-cli.mjs', identity.producerSha256]]) {
      requireField(sha(read(dir, name)) === digest, name, 'changed during run');
    }
    const request = parse(read(dir, 'manifest.json'), 'manifest.json');
    requireField(isDeepStrictEqual(request, identity), 'manifest.json', 'changed during run');
    const reportBytes = read(dir, 'run-report.json');
    const report = parse(reportBytes, 'run-report.json');
    const bytes = read(dir, 'sample-times.json');
    const result = parse(bytes, 'sample-times.json');
    for (const [label, object] of [['report', report], ['result', result]]) {
      for (const [key, value] of Object.entries(identity)) {
        requireField(object?.[key] === value, label + '.' + key, 'does not match current run');
      }
    }
    requireField(isDeepStrictEqual(report, parse(child.stdout, 'stdout')), 'stdout', 'report mismatch');
    requireField(report.status === 'solved', 'report.status', 'expected solved');
    requireField(sha(bytes) === report.outputSha256, 'report.outputSha256', 'SHA-256 mismatch');
    requireField(isDeepStrictEqual(result.times, exercise.frames.map(f => f.t)), 'result.times', 'sample mismatch');
    const checks = validateTimes(result.times);
    requireField(isDeepStrictEqual(report.upstreamTests, checks), 'report.upstreamTests',
      'expected both boolean checks to match result.times');
    status = 'CHECKS_FAILED';
    for (const [key, passed] of Object.entries(checks)) {
      requireField(passed, 'report.upstreamTests.' + key, 'check failed');
    }
    return {status: 'PASS', producerExit, reportSha256: sha(reportBytes), report, result};
  } catch (error) {
    return {status, producerExit, runId, field: error.field ?? error.code, reason: error.message, result: null};
  } finally {
    if (dir) rmSync(dir, {recursive: true, force: true});
  }
}

if (import.meta.main ?? (process.argv[1] === fileURLToPath(import.meta.url))) {
  const outcome = process.argv.length === 2 ? run() : {status: 'INPUT_REJECTED',
    producerExit: null, field: 'argv', reason: 'check.mjs takes no arguments', result: null};
  console.log(JSON.stringify(outcome, null, 2));
  if (outcome.status !== 'PASS') process.exitCode = 1;
}
