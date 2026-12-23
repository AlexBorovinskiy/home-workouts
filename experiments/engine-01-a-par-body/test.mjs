// The six real sources only. No existing recording or private fixture is needed.
import assert from 'node:assert/strict';
import {test} from 'node:test';
import {fileURLToPath} from 'node:url';
import {resolve} from 'node:path';
import {spawnSync} from 'node:child_process';
import {mkdtempSync,readFileSync,writeFileSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {prepare,sizes} from '../engine-01-a-upper-integration/profile.mjs';
import {prepareLower,read} from './lower.mjs';
import {route,join,sameInstant,forecast} from './join.mjs';
import {all,rolesCheck,clockCheck,sourcePins} from './contract.mjs';
import {openBank,seal} from './bank.mjs';
import {openPair} from './pair.mjs';

const paths=process.argv.slice(2).map(p=>resolve(p));
assert.equal(paths.length,6,'Usage: node test.mjs THORAX NECK SHOULDER FOREARM DIR45 LOWER');
const top=await prepare(...sizes.map((n,i)=>read(paths[i],n,sourcePins.projections[i])));
const legs=await prepareLower(paths[4],paths[5]);
const lower=legs.slots, upper=top.entries.map(e=>e.slot);
const raw=await join(top,legs), bank=await openBank(raw);

test('two exact producers supply 160 unique columns, with no writable aliases',()=>{
  const columns=route(lower,upper);
  assert.equal(columns.filter(c=>c.isLower).length,45);
  assert.equal(bank.receipt.recordedRight,0);
  assert.equal(bank.receipt.targetRead,false);
  for (const [i,frame] of bank.frames.entries()) {
    assert.equal(new Set(frame.matrices).size,160);
    for (const k of all) {
      const {isLower,j}=columns[k];
      const src=(isLower?legs.drive:top).frames[i].matrices[j];
      assert.ok(Object.isFrozen(frame.matrices[k]));
      assert.ok(src.every((x,c)=>Object.is(x,frame.matrices[k][c])));
    }
  }
  assert.throws(()=>{bank.frames[285].matrices[107][12]+=1;},TypeError);
});

test('missing, duplicate, and reassigned slot at each interface',()=>{
  for (const [a,b] of [[41,42],[107,106],[107,108],[127,126],[128,129]]) {
    assert.throws(()=>route(lower.filter(k=>k!==a),upper),/missing-slot/);
    assert.throws(()=>route(lower,upper.filter(k=>k!==b)),/missing-slot/);
    assert.throws(()=>route(lower,[...upper,a]),/duplicate-slot/);
    assert.throws(()=>route(lower.map(k=>k===a?b:k),upper.map(k=>k===b?a:k)),/seam-owner/);
  }
});

test('different IDs with equal motion, left/right flips, mirror flags and wrong group',async()=>{
  const rows=bank.roles;
  for (const [i,j] of [[127,128],[4,5],[33,34],[42,72],[129,131]]) {
    const copy=rows.map(r=>r.slice());
    for (const f of [5,6]) [copy[i][f],copy[j][f]]=[copy[j][f],copy[i][f]];
    await assert.rejects(rolesCheck(copy),/role-digest/);
  }
  const mutate=(k,n,v)=>rows.map((r,j)=>j===k?r.map((x,i)=>i===n?v:x):r);
  await assert.rejects(rolesCheck(mutate(127,2,'right')),/ownership/);
  await assert.rejects(rolesCheck(mutate(128,4,true)),/ownership/);
  await assert.rejects(rolesCheck(mutate(107,3,'pelvis')),/role-digest/);
  await assert.rejects(rolesCheck(mutate(108,1,'conditioned')),/ownership/);
  await assert.rejects(rolesCheck(mutate(129,5,rows[131][5])),/duplicate/);
  assert.ok(bank.frames.every(r=>r.matrices[127].every((x,i)=>x===r.matrices[128][i])));
});

test('phase, time, depth and hold are a single contract, including symmetric retiming',async()=>{
  const f=bank.frames[285];
  for (const change of [{t:2.00001},{phase:'other'},{pelvisDropMm:f.pelvisDropMm+.1},
    {holdUntil:2.499},{holdUntil:undefined}]) {
    const other={...f,...change};
    assert.throws(()=>sameInstant(f,other),/seam-clock/);
    await assert.rejects(clockCheck(bank.frames.map((r,i)=>i===285?other:r)),/clock/);
  }
  await assert.rejects(clockCheck(bank.frames.map((r,i)=>i===71||i===499?
    {...r,t:r.t+(i===71?.0001:-.0001)}:r)),/clock/);
  assert.throws(()=>sameInstant(bank.frames[284],bank.frames[285]),/seam-clock/);
});

test('wrong shared-world correction at the seam is detected despite matching endpoints',()=>{
  for (const slot of [107,108]) {
    const rows=bank.frames.slice(), f=rows[285], m=f.matrices.slice();
    m[slot]=m[slot].slice();
    m[slot][13]+=.001;
    rows[285]={...f,matrices:m};
    assert.throws(()=>forecast(rows,lower,upper),/upper-keys|split-forecast/);
  }
});

test('clones and byte substitutions cannot get a recording reader',async()=>{
  let reads=0;
  const forbidden=()=>{reads++;throw Error('unexpected-reader');};
  await assert.rejects(openPair({...bank},forbidden),/unverified-bank/);
  await assert.rejects(join({...top},legs),/unsealed/);
  await assert.rejects(join(top,{...legs}),/lower-source/);
  const index=raw.indexOf(10)+1;
  for (const i of [10,index+128*(285*160+107),raw.length-1]) {
    const bad=Buffer.from(raw);
    bad[i]^=1;
    await assert.rejects(openBank(bad),/bank-identity/);
  }
  await assert.rejects(openBank(raw.subarray(1)),/bank-input/);
  const tmp=Buffer.from(raw);
  const promise=openBank(tmp);
  tmp.fill(0);
  assert.equal((await promise).receipt.profile,seal.sha256);
  assert.equal(reads,0);
});

test('real CLI blocks incomplete sources, changed lower, wrong target and reused output',()=>{
  const folder=mkdtempSync(resolve(tmpdir(),'par-body-'));
  const script=fileURLToPath(new URL('./check.mjs',import.meta.url));
  const path=resolve(folder,'unavailable'), target=resolve(folder,'invalid');
  const options=['--projection','--neck','--upper','--forearm','--legs','--lower'];
  const args=options.flatMap((flag,i)=>[flag,paths[i]]);
  function run(list,before) {
    const r=spawnSync(process.execPath,[script,...list],{encoding:'utf8'});
    assert.equal(r.status,1);
    const fault=JSON.parse(r.stderr);
    assert.equal(fault.blocked,true);
    assert.equal(fault.verdict,null);
    if (before) assert.equal(r.stdout,'');
    else assert.deepEqual(JSON.parse(r.stdout),bank.receipt);
    return fault.reason;
  }
  try {
    assert.equal(run([...args.slice(0,-1),path,'--par-replay',path],true),'file-alias');
    assert.equal(run([...args,'--seek2',path],true),'arguments');
    const corrupt=readFileSync(paths[5]);
    corrupt[corrupt.length-1]^=1;
    writeFileSync(target,corrupt,{flag:'wx',mode:0o600});
    const error=run([...args.slice(0,-1),target,'--par-replay',path],true);
    assert.match(error,/lower|producer/);
    assert.equal(run([...args,'--par-replay',path],false),'file-size');
    assert.equal(run([...args,'--save-bank',target],false),'input-or-runtime');
    assert.ok(corrupt.equals(readFileSync(target)));
  } finally { rmSync(folder,{recursive:true,force:true}); }
});
