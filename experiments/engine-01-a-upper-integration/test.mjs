// Source and integration negatives. No real or synthetic target is required.
import assert from 'node:assert/strict';
import {test} from 'node:test';
import {spawnSync} from 'node:child_process';
import {readFileSync} from 'node:fs';
import {fileURLToPath} from 'node:url';
import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import {SLOTS as thorax} from '../engine-01-a-thorax/thorax.mjs';
import {SLOTS as neck} from '../engine-01-a-cervical-source/cervical.mjs';
import {SLOTS as shoulder} from '../engine-01-a-shoulder-source/shoulder.mjs';
import {SLOTS as hand} from '../engine-01-a-forearm-hand-source/forearm.mjs';
import {prepare,slots,context,indices,checkClock,checkLayout,checkProfile,fingerprint} from './profile.mjs';
import {motion} from './feed.mjs';
import {openRecording,transport} from './view.mjs';
import {queries,orders} from './times.mjs';
import {coupledMap} from './channels.mjs';

const paths=process.argv.slice(2);
if (paths.length!==4) {
  console.error('Usage: node test.mjs THORAX NECK SHOULDER FOREARM');
  process.exit(1);
}
const files=paths.map(p=>readFileSync(p));
const targetHash='1c6f23cca3130c60bc621c34d40418ec52d53c4cd78618eec3002d2ec39b3ff9';
const groups=Object.entries({thorax,neck,shoulder,hand}).map(([tag,slots])=>({tag,slots}));
const prepared=await prepare(...files);
const {entries,frames,receipt}=prepared;
const objects=()=>indices.map(k=>{
  const o=new T.Object3D();
  o.name=entries.find(e=>e.slot===k)?.id??('context-'+k);
  o.matrixAutoUpdate=false;
  return o;
});

test('one clock, shared parent frames, ordered 115 identities and no output for 45 context slots',()=>{
  assert.deepEqual(context,[...indices.slice(0,42),107,127,128]);
  assert.deepEqual(entries.map(e=>e.slot),slots);
  assert.equal(new Set(entries.map(e=>e.id)).size,115);
  assert.equal(new Set([...slots,...context]).size,160);
  assert.equal(receipt.sharedParentKeys,571);
  assert.deepEqual(receipt.modules.map(m=>m.count),[42,9,6,58]);
  assert.equal(receipt.forecastSha256,targetHash);
  assert.equal(receipt.registeredFK+receipt.intermediateFK+receipt.seek2BKeys,0);
  assert.equal(receipt.keyMatrices+receipt.worldSamples,132135);
  for (const f of frames) {
    assert.equal(new Set(f.matrices).size,115);
    assert.ok(Object.isFrozen(f) && Object.isFrozen(f.matrices) && f.matrices.every(Object.isFrozen));
  }
  const times=queries(frames);
  assert.ok(orders(times).every(order=>new Set(order).size===1149));
  assert.throws(()=>{frames[285].matrices[0][1]=3;},TypeError);
  assert.throws(()=>{entries[0].id=entries[30].id;},TypeError);
});

test('missing, duplicate, context collision, role and side swaps including equal-pose families',()=>{
  const replace=(k,changes)=>entries.map(e=>e.slot===k?{...e,...changes}:e);
  assert.throws(()=>checkLayout(entries.slice(1)),/incomplete/);
  assert.throws(()=>checkLayout([...entries,entries[0]]),/duplicate/);
  assert.throws(()=>checkLayout(replace(42,{slot:107})),/role/);
  assert.throws(()=>checkLayout(replace(42,{tag:'hand'})),/role/);
  assert.throws(()=>checkLayout(replace(42,{id:entries.find(e=>e.slot===72).id})),/duplicate/);
  for (const [a,b] of [[42,72],[43,73],[54,84],[129,131],[133,134]]) {
    const at=k=>entries.find(e=>e.slot===k);
    const swapped=entries.map(e=>e.slot===a?{...e,id:at(b).id}:e.slot===b?{...e,id:at(a).id}:e);
    assert.throws(()=>checkLayout(swapped),/id-order/);
  }
});

test('reject phase, depth, retiming and lost hold even with a palindromic clock',async()=>{
  for (const change of [{phase:'other'},{pelvisDropMm:0},{holdUntil:2},{holdUntil:undefined}]) {
    await assert.rejects(checkClock(frames.map((r,i)=>i===285?{...r,...change}:r)),/clock/);
  }
  const wrong=frames.map((r,i)=>i===1||i===569 ? {...r,t:r.t+(i===1 ? .0001 : -.0001)} : r);
  assert.equal(wrong[1].t+wrong[569].t,4.5);
  await assert.rejects(checkClock(wrong),/clock/);
});

test('reject reapplying a world transform with both endpoints unchanged',()=>{
  const at=(f,k)=>new T.Matrix4().fromArray(f.matrices[slots.indexOf(k)]);
  const origin=at(frames[0],108).invert();
  const twice=frames.map((f,i)=>{
    if (i===0 || i===570) return f;
    const double=at(f,108).multiply(origin).multiply(at(f,134));
    const row=f.matrices.slice();
    row[slots.indexOf(134)]=Object.freeze(double.toArray());
    return Object.freeze({...f,matrices:Object.freeze(row)});
  });
  assert.ok(!at(twice[285],134).equals(at(frames[285],134)));
  assert.throws(()=>fingerprint(twice,groups),/key-digest-neck/);
});

test('single authenticated writer even when replacement equals the allocated pose',()=>{
  const bad=objects();
  bad[42].name=bad[72].name;
  assert.throws(()=>motion(prepared,bad),/view-binding/);
  const sameBuffer=objects();
  sameBuffer[133].matrix=sameBuffer[134].matrix;
  assert.throws(()=>motion(prepared,sameBuffer),/view-binding/);
  const early=objects();
  early[72].matrix.fromArray(frames[0].matrices[slots.indexOf(72)]);
  assert.throws(()=>motion(prepared,early),/view-binding/);
  const right=objects(), driver=motion(prepared,right);
  assert.throws(()=>motion(prepared,right),/view-binding/);
  assert.throws(()=>driver.seek(2,frames[285]),/one-time|time/);
  for (const bad of [NaN,-.001,Infinity,4.6,'2']) assert.throws(()=>driver.seek(bad),/^Error: time$/);
  const old=driver.seek(2),hit=driver.seek(2.25);
  assert.throws(()=>driver.verify(old),/stale-event/);
  for (const k of slots) {
    const m=right[k];
    assert.throws(()=>m.matrix.copy(m.matrix),/foreign-write/);
    assert.throws(()=>m.matrixWorld.copy(m.matrix),/foreign-write/);
  }
  assert.equal(driver.verify(hit),true);
  const original=right[43].matrix.elements;
  right[43].matrix.elements=original.slice();
  assert.throws(()=>driver.verify(hit),/writer-state/);
  right[43].matrix.elements=original;
  assert.equal(driver.verify(hit),true);
  const owner=right[43];
  right[43]=owner.clone();
  assert.throws(()=>driver.verify(hit),/consumer-changed/);
  assert.throws(()=>driver.seek(2.25),/consumer-changed/);
  right[43]=owner;
  assert.equal(driver.verify(driver.seek(2.25)),true);
});

test('continuity at the hold boundary, free scrubbing, pause and restart',()=>{
  const right=objects(), driver=motion(prepared,right);
  let pose=driver.seek(0);
  const p=transport({get pose(){return pose;},seek:t=>pose=driver.seek(t)});
  p.jump(1.999999);
  p.play(1000);
  const frozen=p.tick(1001);
  assert.ok(frozen.held && frozen.u===0 && frozen.index===285);
  p.pause();
  assert.ok(p.tick(2000)===frozen);
  p.jump(2.25);
  p.play(3000);
  assert.equal(p.tick(3250).held,true);
  assert.ok(p.tick(3250.001).u>0);
  assert.equal(p.tick(5250).time,4.5);
  assert.ok(!p.playing);
  p.play(7000);
  assert.equal(pose.time,0);
  assert.ok(p.tick(7001).u>0);
  const x=p.jump(1.2345);
  assert.ok(!p.playing && p.tick(9000)===x);
  assert.ok(context.every(k=>right[k].matrix.equals(new T.Matrix4())));
});

test('pin and snapshot all sources before awaiting, never accept a clone as a sealed drive',async()=>{
  const inputs=files.map(b=>Buffer.from(b));
  const p=prepare(...inputs);
  for (const item of inputs) item.fill(0);
  const other=await p;
  assert.equal(other.receipt.forecastSha256,receipt.forecastSha256);
  assert.ok(other.frames[285]!==frames[285] && other.entries!==entries);
  for (let i=0;i<4;i++) {
    const bad=files.map(b=>Buffer.from(b));
    bad[i][bad[i].length-1]^=1;
    await assert.rejects(prepare(...bad),/identity/);
  }
  await assert.rejects(prepare(...files,frames),/four-files/);
  await assert.rejects(prepare(...files.slice(0,3)),/four-files/);
  const clone={...prepared};
  assert.throws(()=>checkProfile(clone),/unsealed/);
  let reads=0;
  const absent=()=>{reads++;throw Error('no-replay');};
  await assert.rejects(openRecording(clone,absent),/unsealed/);
  assert.equal(reads,0);
  await assert.rejects(openRecording(prepared,()=>files[0],absent),/par-identity/);
  assert.equal(reads,0);
  await assert.rejects(openRecording(prepared,absent),/no-replay/);
  assert.equal(reads,1);
});

test('future correction map is descriptor-only and matches the 571-key producer partition',()=>{
  const map=coupledMap(prepared);
  assert.equal(map.active,false);
  assert.equal(map.sha256,'c77402b49d5615c204a19992b5f3bd78a68e4c7d36ffe3e358394a70a57a4097');
  assert.equal(map.columns.length,115);
  assert.equal(new Set(map.columns).size,18);
  assert.equal(map.columns.filter(k=>k==='T').length,46);
  for (const side of ['L','R']) assert.equal(map.columns.filter(k=>k===side+'.K').length,27);
  assert.throws(()=>coupledMap(prepared,files[0]),/descriptor-only/);
});

test('CLI receipt precedes optional target access, no fallback on invalid sources',()=>{
  const path=fileURLToPath(new URL('./check.mjs',import.meta.url));
  const run=(...args)=>spawnSync(process.execPath,[path,...args],{encoding:'utf8',timeout:60000});
  const args=['--projection',paths[0],'--neck',paths[1],'--upper',paths[2],'--forearm',paths[3]];
  const early=run(...args.slice(0,7),path,'--par-replay',path+'.absent');
  assert.equal(early.status,1);
  assert.equal(early.stdout,'');
  assert.equal(JSON.parse(early.stderr).reason,'file');
  const unknown=run(...args,'--seek2',path+'.absent');
  assert.equal(unknown.status,1);
  assert.equal(unknown.stdout,'');
  assert.equal(JSON.parse(unknown.stderr).reason,'arguments');
  const late=run(...args,'--par-replay',path+'.absent');
  assert.equal(late.status,1);
  assert.deepEqual(JSON.parse(late.stdout),receipt);
  assert.equal(JSON.parse(late.stderr).reason,'file');
  const ok=run(...args,'--source-only');
  assert.equal(ok.status,0);
  const [start,end]=ok.stdout.trim().split('\n').map(line=>JSON.parse(line));
  assert.deepEqual(start,receipt);
  assert.equal(start.targetRead,false);
  assert.equal(end.comparison,null);
  assert.equal(end.forecastSha256,targetHash);
});
