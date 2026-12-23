// Invoke with two exact private projections. No target or synthetic pose inputs.
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {readFileSync} from 'node:fs';
import {fileURLToPath} from 'node:url';
import {test} from 'node:test';
import {createCervicalSource,SLOTS} from './cervical.mjs';

if (process.argv.length !== 4) {
  console.error('Usage: node test.mjs THORAX_PROJECTION C05_PLACEMENT');
  process.exit(1);
}
const [thorax,c05] = process.argv.slice(2);
const a=readFileSync(thorax), b=readFileSync(c05);
const source=await createCervicalSource(a,b);

test('ten source IDs and buffers, nine outputs, distinct skull and jaw roles',()=>{
  const records = Object.values(source.records);
  assert.equal(new Set(records.map(r=>r.mesh.id)).size,10);
  assert.equal(new Set(records.map(r=>r.buffer.positionsSha256)).size,10);
  assert.equal(SLOTS.reduce((total,k)=>total+source.records[k].buffer.positionCount,0),2405568);
  assert.ok(records.every(r=>r.mesh.id===r.mesh.geometry && !r.mesh.mirrorZ && r.buffer.index===null));
  assert.deepEqual(SLOTS.map(k=>source.mounts[k].parent),[108,126,125,124,123,122,121,120,134]);
  assert.deepEqual(SLOTS.map(k=>source.records[k].role),
    ['cerv7','cerv6','cerv5','cerv4','cerv3','cerv2','cerv1','skull','jaw']);
  assert.equal(Object.keys(source.ids).length,9);
  assert.equal(Object.keys(source.sample(0).world).length,9);
  assert.equal(source.ids[108],undefined);
  assert.equal(source.status,'unregistered');
  assert.equal(source.seek2BKeys+source.registeredFK+source.intermediateFK,0);
});

test('aligned S1 fails within the cycle, only skull and jaw follow the injected shift',()=>{
  const d=source.diagnose();
  assert.ok(d.directMaxAbs<1e-11 && d.endpointMaxAbs<1e-11 && d.endpointMm<1e-8);
  assert.ok(SLOTS.every(k=>d.incorrectMm[k]>1e-8));
  assert.ok(d.equalC05SkullAndJaw && d.skullShiftErrorMm<1e-8 && d.jawFollowErrorMm<1e-8);
  assert.ok(Math.abs(d.bypassMm-10)<1e-8);
  assert.deepEqual(d.affected,[134,133]);
  assert.equal(d.unchangedCervicalKeys,3997);
  assert.ok(d.rigidBetweenMm>0);
});

test('snapshot before await, immutable keys, mounts, clock and free samples',async()=>{
  const x=Buffer.from(a),y=Buffer.from(b);
  const pending=createCervicalSource(x,y);
  x.fill(0);
  y.fill(0);
  const local=await pending;
  for (const t of [0,1.23,2,2.25,2.5,2.55,4.5]) {
    const row=local.sample(t), other=source.sample(t);
    assert.ok(SLOTS.every(k=>row.world[k].equals(other.world[k])));
    assert.throws(()=>{row.world[133].elements[12]=0;},TypeError);
    assert.throws(()=>{row.world[134]=row.world[133];},TypeError);
  }
  assert.throws(()=>{local.mounts[133].parent=108;},TypeError);
  assert.throws(()=>{local.mounts[133].local.elements[0]=0;},TypeError);
  assert.throws(()=>{local.records[133].mesh.id=local.ids[134];},TypeError);
  assert.throws(()=>{local.clock[285].holdUntil=2;},TypeError);
});

test('absolute hold, release, return and no competing time input',()=>{
  const {sample,clock}=source;
  assert.equal(sample(2).mode,'key');
  for (const t of [2.000001,2.25,2.5]) {
    const row=sample(t);
    assert.ok(row.held && row.mode==='hold' && row.index===285 && row.u===0);
    assert.ok(SLOTS.every(k=>row.world[k].equals(sample(2).world[k])));
  }
  const released=sample(2.500001);
  assert.ok(!released.held && released.mode==='world-interpolation' && released.u>0 && released.u<1);
  assert.ok(!released.world[134].equals(sample(2).world[134]));
  assert.ok(SLOTS.every(k=>sample(clock.at(-1).t).world[k].equals(sample(0).world[k])));
  for (const t of [NaN,Infinity,-.1,4.50001,null,'2.25']) assert.throws(()=>sample(t),/^Error: time$/);
  assert.throws(()=>sample(1,2),/^Error: time$/);
});

test('reject missing, duplicate, swapped, edited roles, geometry, clock and additional inputs',async()=>{
  await assert.rejects(createCervicalSource(a),/two-source-files/);
  await assert.rejects(createCervicalSource(a,b,a),/two-source-files/);
  await assert.rejects(createCervicalSource(b,a),/placement-identity/);
  await assert.rejects(createCervicalSource(a,a),/placement-identity/);
  await assert.rejects(createCervicalSource(a,b.subarray(1)),/placement-identity/);
  const replace = (raw,from,to) => {
    const i=raw.indexOf(from);
    assert.ok(i>=0 && from.length===to.length);
    const changed=Buffer.from(raw);
    changed.write(to,i);
    return changed;
  };
  await assert.rejects(createCervicalSource(replace(a,'"holdUntil":2.5','"holdUntil":2.0'),b),/source-identity/);
  await assert.rejects(createCervicalSource(a,replace(b,'"slot":133','"slot":134')),/placement-identity/);
  await assert.rejects(createCervicalSource(a,replace(b,'"member":"ct-geometry-09','"member":"ct-geometry-08')),
    /placement-identity/);
  // Exchange mesh records whose C05 matrices agree exactly.
  const swap=JSON.parse(b);
  [swap.rows[8].mesh,swap.rows[9].mesh]=[swap.rows[9].mesh,swap.rows[8].mesh];
  await assert.rejects(createCervicalSource(a,Buffer.from(JSON.stringify(swap))),/placement-identity/);
});

test('CLI seals before target lookup, preserves hashes on error and rejects a broken source first',()=>{
  const cli = fileURLToPath(new URL('./check.mjs',import.meta.url));
  const run = (...args) => spawnSync(process.execPath,[cli,...args],{encoding:'utf8',timeout:30000});
  const args=['--projection',thorax,'--placement',c05];
  const pass=run(...args,'--source-only');
  assert.equal(pass.status,0);
  const [receipt,result]=pass.stdout.trim().split('\n').map(line=>JSON.parse(line));
  assert.equal(receipt.stage,'forecast-frozen');
  assert.equal(receipt.targetRead,false);
  assert.equal(receipt.keys+receipt.midpoints+receipt.probes,1149);
  assert.equal(receipt.held,6);
  assert.equal(receipt.reverseAndShuffled,2298);
  assert.equal(receipt.forecastSha256,result.forecastSha256);
  assert.equal(result.reference,null);
  const absent=fileURLToPath(new URL('./does-not-exist.par',import.meta.url));
  const missing=run(...args,'--par-replay',absent);
  assert.equal(missing.status,1);
  assert.deepEqual(JSON.parse(missing.stdout),receipt);
  assert.equal(JSON.parse(missing.stderr).reason,'par-file');
  const early=run('--projection',c05,'--placement',thorax,'--par-replay',absent);
  assert.equal(early.status,1);
  assert.equal(early.stdout,'');
  assert.equal(JSON.parse(early.stderr).reason,'projection-file');
  const duplicate=run(...args,'--par-replay',thorax);
  assert.equal(duplicate.status,1);
  assert.equal(duplicate.stdout,'');
  assert.equal(JSON.parse(duplicate.stderr).reason,'duplicate-path');
});
