// Only the three authenticated projections. No target or simulated motion.
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {readFileSync} from 'node:fs';
import {fileURLToPath} from 'node:url';
import {test} from 'node:test';
import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import {worldSampler} from '../engine-01-a-offline-player/importer.mjs';
import {controls,diff} from './controls.mjs';
import {createForearmSource,SLOTS} from './forearm.mjs';

if (process.argv.length!==5) {
  console.error('Usage: node test.mjs THORAX_PROJECTION SHOULDER_PROJECTION FOREARM_PROJECTION');
  process.exit(1);
}
const [thorax,upper,forearm]=process.argv.slice(2);
const a=readFileSync(thorax), b=readFileSync(upper), c=readFileSync(forearm);
const source=await createForearmSource(a,b,c);
const {clock,records,sample,verifyBinding}=source;
const keys=clock.map(({t})=>sample(t));
const checks=controls(source,keys,b,c);

test('two humeral inputs, 58 outputs, separate IDs, reflected geometry and index order',()=>{
  assert.equal(source.status,'unregistered');
  assert.equal(source.registeredFK+source.intermediateFK+source.seek2BKeys,0);
  assert.deepEqual(Object.keys(keys[285].world).map(Number),SLOTS);
  assert.equal(SLOTS.length,58);
  assert.equal(new Set(SLOTS.map(k=>records[k].mesh.id)).size,58);
  assert.equal(new Set(SLOTS.map(k=>records[k].buffer.rawXYZ)).size,29);
  assert.equal(new Set(SLOTS.map(k=>records[k].buffer.localXYZ)).size,58);
  assert.equal(SLOTS.reduce((n,k)=>n+records[k].buffer.count,0),116480);
  assert.equal(SLOTS.reduce((n,k)=>n+records[k].buffer.indices.count,0),697974);
  for (let k=43;k<=71;k++) {
    const l=records[k], r=records[k+30];
    assert.ok(l.side==='left' && r.side==='right' && l.mesh.mirrorZ && !r.mesh.mirrorZ);
    assert.ok(l.mesh.geometry===r.mesh.id && r.mesh.geometry===r.mesh.id);
    assert.ok(l.buffer.rawXYZ===r.buffer.rawXYZ && l.buffer.localXYZ!==r.buffer.localXYZ);
    assert.ok(l.buffer.indices.bits===16 && r.buffer.indices.bits===16 &&
      l.buffer.indices.raw===r.buffer.indices.raw && l.buffer.indices.local!==r.buffer.indices.local);
    assert.ok(!keys[285].world[k].equals(keys[285].world[k+30]));
  }
});

test('AAH socket parent order, all carpals, five distinct rays and one thumb bridge per side',()=>{
  // Explicit expected table in C05 slot order, independent of the traversal.
  const parents=[44,42,47,45,43,45,47,47,47,45,52,45,45,45,45,53,54,55,56,57,58,59,60,61,62,64,65,66,67];
  const bodies='2R 2U 3C 3H 3L 3O 3P 3Q 3S 3T 4M1 4M2 4M3 4M4 4M5 5P1 5P2 5P3 5P4 5P5 6D1 6M2 6M3 6M4 6M5 7D2 7D3 7D4 7D5'.split(' ');
  for (const offset of [0,30]) {
    const prefix=offset?'RA':'LA';
    const rows=parents.map((_,i)=>records[43+offset+i]);
    assert.deepEqual(rows.map(r=>r.parent-offset),parents);
    assert.deepEqual(rows.map(r=>r.role),bodies.map(code=>prefix+code));
    assert.deepEqual([null,1,2,3,4,5].map(j=>rows.filter(r=>r.ray===j).length),[10,3,4,4,4,4]);
    for (const r of rows) {
      assert.equal(r.path[0].parent,records[r.parent].role);
      assert.equal(r.path.at(-1).child,r.role);
      assert.equal(r.path.length,r.slot===53+offset?2:1);
    }
    // A3S_A3P_W is the joint label. Its actual parent field is A3L.
    assert.equal(records[49+offset].path[0].joint,prefix+'3S_'+prefix+'3P_W');
    assert.equal(records[49+offset].path[0].parent,prefix+'3L');
    assert.equal(records[53+offset].path[0].child,prefix+'4M1_PHANT');
  }
});

test('every local is a C05 quotient and every key matches the flat producer',()=>{
  const reference=Object.fromEntries([...JSON.parse(b).placements,...JSON.parse(c).placements]
    .map(r=>[r.slot,new T.Matrix4().fromArray(r.world)]));
  for (const k of SLOTS) {
    const p=records[k].parent;
    const local=reference[p].clone().invert().multiply(reference[k]);
    if (p===42 || p===72) continue; // Boundary checked by independent drive and routing controls.
    for (const {world} of keys) assert.ok(diff(world[p].clone().multiply(local),world[k])<1e-11);
  }
  assert.ok(checks.directMaxAbs<1e-11);
  assert.ok(checks.endpointMaxAbs<1e-11 && checks.deepRepeatMinMm>1e-8 && checks.deepFailures===58);
  assert.ok(checks.deepSideMinMm>1e-8);
});

test('equal motion does not certify parentage, per-node asymmetric probes isolate each subtree',()=>{
  assert.ok(checks.indistinguishableMaxAbs<1e-11);
  assert.deepEqual(checks.routing,{deepKey:285,isolatedInputs:60,shifted:382,unchanged:3098});
  assert.equal(checks.bindingRefusals,306);
  // Preserve full ID and pose. Only the local buffer, parent or ray changes.
  for (const row of JSON.parse(c).placements) {
    const k=row.slot;
    assert.equal(verifyBinding(k,row),true);
    const other=records[k<72?k+30:k-30];
    for (const patch of [{buffer:other.buffer},{parent:other.parent},{slot:other.slot},
      {path:[]},{side:other.side},{mesh:{...row.mesh,geometry:records[43].mesh.id}}]) {
      assert.throws(()=>verifyBinding(k,{...row,...patch}),/instance-binding/);
    }
  }
  for (const k of [54,84]) {
    const x=records[k], y=records[k+1];
    assert.ok(x.parent===y.parent && x.ray!==y.ray);
    assert.throws(()=>verifyBinding(k,{...x,ray:y.ray}),/instance-binding/);
    assert.throws(()=>verifyBinding(k,{...x,mesh:{...y.mesh,id:x.mesh.id},buffer:y.buffer}),/instance-binding/);
  }
});

test('hold and return, 570 active half-steps use each completed world curve',()=>{
  const sampler=worldSampler(T);
  let distinguishable=0;
  const refs=JSON.parse(c).placements;
  const ref=k=>new T.Matrix4().fromArray(refs.find(r=>r.slot===k).world);
  const wristFromRadius=ref(43).invert().multiply(ref(47));
  for (let i=0;i<570;i++) {
    const t=((clock[i].holdUntil ?? clock[i].t)+clock[i+1].t)/2;
    const row=sample(t);
    assert.ok(row.index===i && row.mode==='world-interpolation' && Math.abs(row.u-.5)<1e-10);
    for (const k of SLOTS) {
      const m=sampler(new T.Matrix4(),keys[i].world[k].elements,keys[i+1].world[k].elements,row.u);
      assert.ok(m.equals(row.world[k]));
    }
    if (diff(row.world[43].clone().multiply(wristFromRadius),row.world[47])>1e-11) distinguishable++;
  }
  assert.ok(distinguishable>0);
  for (const t of [2,2.000001,2.25,2.499999,2.5]) {
    const row=sample(t);
    assert.ok(row.held && row.index===285 && row.u===0 && row.world===keys[285].world);
  }
  assert.ok(!sample(2.500001).held && sample(2.500001).u>0);
  for (let i=0;i<285;i++) {
    assert.ok(SLOTS.every(k=>keys[i].world[k].equals(keys[570-i].world[k])));
  }
  for (const t of [NaN,Infinity,-.01,4.5001,'2',null]) assert.throws(()=>sample(t),/^Error: time$/);
  assert.throws(()=>sample(2,keys[285]),/^Error: time$/);
});

test('input snapshot before await and immutable keys, clock, bindings and samples',async()=>{
  const inputs=[a,b,c].map(x=>Buffer.from(x));
  const pending=createForearmSource(...inputs);
  for (const item of inputs) item.fill(0);
  const copy=await pending;
  for (const t of [0,1.2,2,2.5,2.55,4.5]) {
    const row=copy.sample(t), original=sample(t);
    assert.ok(SLOTS.every(k=>row.world[k].equals(original.world[k])));
    assert.throws(()=>{row.world[45].elements[0]=0;},TypeError);
    assert.throws(()=>{row.world[75]=row.world[45];},TypeError);
  }
  assert.throws(()=>{copy.records[43].mesh.id=records[73].mesh.id;},TypeError);
  assert.throws(()=>{copy.records[44].buffer.indices.count=0;},TypeError);
  assert.throws(()=>{copy.records[53].path[0].child=records[54].role;},TypeError);
  assert.throws(()=>{copy.clock[285].holdUntil=2;},TypeError);
});

test('refuse stale clocks, changed topology, same-ID mutations and foreign pose channels',async()=>{
  await assert.rejects(createForearmSource(a,b),/three-source-files/);
  await assert.rejects(createForearmSource(a,b,c,keys[285]),/three-source-files/);
  await assert.rejects(createForearmSource(a,b,c.subarray(1)),/forearm-identity/);
  await assert.rejects(createForearmSource(b,a,c),/upper-identity/);
  await assert.rejects(createForearmSource(b,b,c),/source-identity/);
  function edit(bytes,from,to) {
    const i=bytes.indexOf(from);
    assert.ok(i>=0 && from.length===to.length && from!==to);
    const edited=Buffer.from(bytes);
    edited.write(to,i);
    return edited;
  }
  await assert.rejects(createForearmSource(a,edit(b,'"holdUntil":2.5','"holdUntil":2.0'),c),/upper-identity/);
  await assert.rejects(createForearmSource(edit(a,'"holdUntil":2.5','"holdUntil":2.0'),b,c),/source-identity/);
  for (const [from,to] of [['"parent":44','"parent":74'],['"role":"LA2R"','"role":"RA2R"'],
    ['"ray":2','"ray":3'],['"mirrorZ":true','"mirrorZ":null'],['LA4M1_PHANT','RA4M1_PHANT'],
    [records[43].buffer.indices.local,records[73].buffer.indices.local],
    [records[54].buffer.localXYZ,records[55].buffer.localXYZ]]) {
    await assert.rejects(createForearmSource(a,b,edit(c,from,to)),/forearm-identity/);
  }
});

test('CLI freezes all times before optional target access and refuses incomplete inputs',()=>{
  const cli=fileURLToPath(new URL('./check.mjs',import.meta.url));
  const run=(...args)=>spawnSync(process.execPath,[cli,...args],{encoding:'utf8',timeout:30000});
  const args=['--projection',thorax,'--upper',upper,'--forearm',forearm];
  const ok=run(...args,'--source-only');
  assert.equal(ok.status,0);
  const [receipt,result]=ok.stdout.trim().split('\n').map(v=>JSON.parse(v));
  assert.equal(receipt.stage,'forecast-frozen');
  assert.equal(receipt.targetRead,false);
  assert.equal(receipt.keys+receipt.midpoints+receipt.probes,1149);
  assert.equal(receipt.held,6);
  assert.equal(receipt.seekOrders,3);
  assert.equal(receipt.seekSamples,3447);
  assert.equal(receipt.forecastSha256,result.forecastSha256);
  assert.equal(result.reference,null);
  const absent=fileURLToPath(new URL('./absent.par',import.meta.url));
  const missing=run(...args,'--par-replay',absent);
  assert.equal(missing.status,1);
  assert.deepEqual(JSON.parse(missing.stdout),receipt);
  assert.equal(JSON.parse(missing.stderr).reason,'par-file');
  const early=run(...args.slice(0,5),absent,'--par-replay',absent+'-2');
  assert.equal(early.status,1);
  assert.equal(early.stdout,'');
  assert.equal(JSON.parse(early.stderr).reason,'forearm-file');
  const dup=run(...args,'--par-replay',thorax);
  assert.equal(dup.status,1);
  assert.equal(dup.stdout,'');
  assert.equal(JSON.parse(dup.stderr).reason,'duplicate-path');
});
