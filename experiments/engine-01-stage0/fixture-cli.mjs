// Synthetic subprocess only. Echo times without computing a pose.
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFileSync, writeFileSync} from 'node:fs';

const sha = bytes => createHash('sha256').update(bytes).digest('hex');
const request = JSON.parse(readFileSync('manifest.json'));
const {runId} = request;
assert.match(runId, /^[0-9a-f-]{36}$/, 'runId missing, use check.mjs');
const input = readFileSync('exercise.json');
const {schema, frames} = JSON.parse(input);
const identity = {runId, exerciseVersion: schema, exerciseSha256: sha(input),
  producerSha256: sha(readFileSync(new URL(import.meta.url)))};
assert.deepEqual(identity, request);
const times = frames.map(frame => frame.t);
const output = JSON.stringify({...identity, times}) + '\n';
const report = {...identity, status: 'solved', outputSha256: sha(output),
  upstreamTests: {singleSample: times.length === 1, startsAtZero: times[0] === 0}};
writeFileSync('sample-times.json', output, {flag: 'wx'});
writeFileSync('run-report.json', JSON.stringify(report, null, 2) + '\n', {flag: 'wx'});
console.log(JSON.stringify(report));
