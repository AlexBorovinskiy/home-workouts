import assert from 'node:assert/strict';
import {readFileSync, mkdtempSync, writeFileSync, rmSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {spawnSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';

const [source, fixture, baseline, changed] = process.argv.slice(2);
assert(changed, 'Usage: check-calf.mjs SOURCE FIXTURE CONTROL_OUTPUT CHANGED_OUTPUT');
const read = path => JSON.parse(readFileSync(path));
const [a,b] = [baseline,changed].map(dir => read(join(dir,'world-samples.json')));
const control = read(join(source,'results/calf_raise_v2.json'));
const reference = read(fixture);
assert.deepEqual(a.links,b.links);
assert.equal(a.links.length,24);
for (const samples of [a,b]) {
  assert.equal(samples.frames.length,161);
  for (const [i,row] of samples.frames.entries()) {
    assert.equal(row.t,reference.rows[i].t);
    assert.equal(row.phase,reference.rows[i].phase);
    assert.deepEqual(row.expected,reference.rows[i].expected);
  }
  assert.deepEqual(samples.frames[0].matrices,samples.frames.at(-1).matrices);
}
let maxControlError = 0, maxChangedTibiaMm = 0;
for (const [i,row] of a.frames.entries()) {
  for (const [j,id] of a.links.entries()) {
    const [side,bone] = id.split('/');
    const target = control.rows[i]['bones_'+side][bone];
    const matrix = row.matrices[j];
    maxControlError = Math.max(maxControlError,...matrix.map((v,k) => Math.abs(v-target[k])));
    if (bone === 'tibia') {
      const delta = [12,13,14].map(k => matrix[k] - b.frames[i].matrices[j][k]);
      maxChangedTibiaMm = Math.max(maxChangedTibiaMm,1000*Math.hypot(...delta));
    }
  }
}
assert(maxControlError < 1e-6);
assert(maxChangedTibiaMm > 1);
const scratch = mkdtempSync(join(tmpdir(),'check-calf-'));
try {
  const cli = fileURLToPath(new URL('./solve.mjs',import.meta.url));
  function run(input,param) {
    return spawnSync(process.execPath,[cli,'--calf-v2',source,input,param,join(scratch,'out')],{encoding:'utf8'});
  }
  const invalid = run(fixture,'-1');
  assert.equal(invalid.status,2);
  assert.equal(JSON.parse(invalid.stdout).status,'infeasible');
  reference.rows[80].expected = ['FL'];
  const missing = join(scratch,'missing.json');
  writeFileSync(missing,JSON.stringify(reference));
  const rejected = run(missing,'5');
  assert.equal(rejected.status,1);
  assert.match(rejected.stderr,/FR/);
  console.log({maxControlError,maxChangedTibiaMm,missingSupportExit:rejected.status,invalidExit:invalid.status});
} finally {
  rmSync(scratch,{recursive:true,force:true});
}
