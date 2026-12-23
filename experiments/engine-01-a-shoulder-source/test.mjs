// Two exact source projections. No par target, private factor export or simulated motion.
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {readFileSync} from 'node:fs';
import {fileURLToPath} from 'node:url';
import {test} from 'node:test';
import {controls} from './controls.mjs';
import {createShoulderSource,SLOTS} from './shoulder.mjs';
import {worldSampler} from '../engine-01-a-offline-player/importer.mjs';
import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';

if (process.argv.length!==4) {
  console.error('Usage: node test.mjs THORAX_PROJECTION SHOULDER_PROJECTION');
  process.exit(1);
}
const [thorax,upper]=process.argv.slice(2);
const a=readFileSync(thorax), b=readFileSync(upper);
const source=await createShoulderSource(a,b);
const {records,clock,sample}=source;
const keys=clock.map(({t})=>sample(t));
const checks=await controls(source,keys,a,b);

test('six separately placed roles, three source buffers and correct local winding',()=>{
  assert.deepEqual(SLOTS,[129,130,42,131,132,72]);
  assert.deepEqual(SLOTS.map(k=>records[k].role),
    ['LA_clavicle','LA_scapula','LA1H','RA_clavicle','RA_scapula','RA1H']);
  assert.equal(new Set(Object.values(source.ids)).size,6);
  assert.equal(new Set(SLOTS.map(k=>records[k].buffer.localXYZ)).size,6);
  assert.equal(Object.keys(sample(2).world).length,6);
  for (const [l,r] of [[129,131],[130,132],[42,72]]) {
    const x=records[l],y=records[r];
    assert.ok(x.mesh.mirrorZ && !y.mesh.mirrorZ && x.side==='left' && y.side==='right');
    assert.ok(x.mesh.geometry===y.mesh.id && x.mesh.id!==y.mesh.id && y.mesh.geometry===y.mesh.id);
    assert.ok(x.buffer.rawXYZ===y.buffer.rawXYZ && x.buffer.localXYZ!==y.buffer.localXYZ);
    assert.ok(!keys[285].world[l].equals(keys[285].world[r]));
    if (l===42) {
      assert.ok(x.buffer.indices.raw===y.buffer.indices.raw && x.buffer.indices.local!==y.buffer.indices.local);
    } else assert.ok(x.buffer.indices===null && y.buffer.indices===null);
  }
  assert.equal(source.status,'unregistered');
  assert.equal(source.registeredFK+source.intermediateFK+source.seek2BKeys,0);
});

test('two producer routes, isolated shifts and agreement with coefficient formula',()=>{
  assert.deepEqual(checks.routing,{routes:2,isolatedPlacements:6,deepKey:285});
  assert.deepEqual(SLOTS.filter(k=>records[k].route==='lp2-l1'),[129,130,131,132]);
  assert.deepEqual(SLOTS.filter(k=>records[k].route==='lp2-shoulder-ramp'),[42,72]);
  assert.ok(checks.directMaxAbs<1e-11 && checks.sharedTrunkMaxAbs<1e-11);
  assert.ok([42,72].every(k=>checks.deepWeldMm[k]>1e-8));
});

test('matching endpoints do not protect the deep key against reapplication and side substitution',()=>{
  assert.ok(checks.endpointMaxAbs<1e-11);
  assert.ok(SLOTS.every(k=>checks.deepRepeatMm[k]>1e-8));
  assert.ok([129,130,42].every(k=>checks.deepSideSwapMm[k]>1e-8));
  const h=checks.mirroredRight[42];
  assert.ok(h.deepParentFrameMm>1e-8 && h.deepChildFrameMm>1e-8);
  // In par A the four girdle tracks share one producer transform. A calibrated
  // mirror can pass numerically. Role and source identity remain mandatory.
  for (const k of [129,130]) {
    assert.ok(checks.mirroredRight[k].parentFrameMm<1e-8 && checks.mirroredRight[k].childFrameMm<1e-8);
  }
});

test('hold, release and all 570 active half-steps use completed world keys',()=>{
  const sampler=worldSampler(T);
  for (let i=0;i<570;i++) {
    const t=((clock[i].holdUntil ?? clock[i].t)+clock[i+1].t)/2;
    const row=sample(t);
    assert.ok(row.index===i && row.mode==='world-interpolation' && Math.abs(row.u-.5)<1e-10);
    for (const k of SLOTS) {
      const m=sampler(new T.Matrix4(),keys[i].world[k].elements,keys[i+1].world[k].elements,row.u);
      assert.ok(m.equals(row.world[k]));
    }
  }
  for (const t of [2,2.000001,2.25,2.499999,2.5]) {
    const row=sample(t);
    assert.ok(row.held && row.index===285 && row.u===0 && row.world===keys[285].world);
  }
  assert.ok(!sample(2.500001).held && sample(2.500001).u>0);
  assert.ok(SLOTS.every(k=>keys[0].world[k].equals(keys.at(-1).world[k])));
  for (const t of [NaN,Infinity,-.01,4.5001,'2',null]) assert.throws(()=>sample(t),/^Error: time$/);
  assert.throws(()=>sample(2,keys[285]),/^Error: time$/);
});

test('input snapshot before await and immutable source, clock, key and midpoint outputs',async()=>{
  const x=Buffer.from(a),y=Buffer.from(b);
  const pending=createShoulderSource(x,y);
  x.fill(0);
  y.fill(0);
  const copy=await pending;
  for (const t of [0,1.2,2,2.5,2.55,4.5]) {
    const row=copy.sample(t), original=sample(t);
    assert.ok(SLOTS.every(k=>row.world[k].equals(original.world[k])));
    assert.throws(()=>{row.world[42].elements[0]=0;},TypeError);
    assert.throws(()=>{row.world[129]=row.world[131];},TypeError);
  }
  assert.throws(()=>{copy.records[42].mesh.id=source.ids[72];},TypeError);
  assert.throws(()=>{copy.records[42].buffer.indices.count=0;},TypeError);
  assert.throws(()=>{copy.clock[285].holdUntil=2;},TypeError);
});

test('refuse missing, extra, re-timed, changed-side and changed-buffer inputs',async()=>{
  await assert.rejects(createShoulderSource(a),/two-source-files/);
  await assert.rejects(createShoulderSource(a,b,keys[285]),/two-source-files/);
  await assert.rejects(createShoulderSource(a,b.subarray(1)),/upper-identity/);
  await assert.rejects(createShoulderSource(b,a),/upper-identity/);
  await assert.rejects(createShoulderSource(b,b),/source-identity/);
  function change(old,next) {
    const i=b.indexOf(old);
    assert.ok(i>=0 && old.length===next.length && old!==next);
    const edited=Buffer.from(b);
    edited.write(next,i);
    return edited;
  }
  for (const [from,to] of [['"slot":129','"slot":131'],['"role":"LA1H"','"role":"RA1H"'],
    ['"mirrorZ":true','"mirrorZ":null'],['"holdUntil":2.5','"holdUntil":2.0'],
    ['"worldDeg":90.0','"worldDeg":80.0'],['"chunk":"ct-geometry-01','"chunk":"ct-geometry-07'],
    [records[42].buffer.indices.local,records[72].buffer.indices.local]]) {
    await assert.rejects(createShoulderSource(a,change(from,to)),/upper-identity/);
  }
});

test('source-only CLI receipt precedes any optional reference failure',()=>{
  const cli=fileURLToPath(new URL('./check.mjs',import.meta.url));
  const run=(...args)=>spawnSync(process.execPath,[cli,...args],{encoding:'utf8',timeout:30000});
  const args=['--projection',thorax,'--upper',upper];
  const ok=run(...args,'--source-only');
  assert.equal(ok.status,0);
  const [receipt,result]=ok.stdout.trim().split('\n').map(v=>JSON.parse(v));
  assert.equal(receipt.stage,'forecast-frozen');
  assert.equal(receipt.targetRead,false);
  assert.equal(receipt.keys+receipt.midpoints+receipt.probes,1149);
  assert.equal(receipt.held,6);
  assert.equal(receipt.reverseAndShuffled,2298);
  assert.equal(receipt.forecastSha256,result.forecastSha256);
  assert.equal(result.reference,null);
  const absent=fileURLToPath(new URL('./absent.par',import.meta.url));
  const missing=run(...args,'--par-replay',absent);
  assert.equal(missing.status,1);
  assert.deepEqual(JSON.parse(missing.stdout),receipt);
  assert.equal(JSON.parse(missing.stderr).reason,'par-file');
  const early=run('--projection',upper,'--upper',thorax,'--par-replay',absent);
  assert.equal(early.status,1);
  assert.equal(early.stdout,'');
  assert.equal(JSON.parse(early.stderr).reason,'projection-file');
  const dup=run(...args,'--par-replay',thorax);
  assert.equal(dup.status,1);
  assert.equal(dup.stdout,'');
  assert.equal(JSON.parse(dup.stderr).reason,'duplicate-path');
});
