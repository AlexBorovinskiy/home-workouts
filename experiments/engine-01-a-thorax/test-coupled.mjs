// Deliberately synthetic. No projection, real coupled file, B, Git or Python required.
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {createHash} from 'node:crypto';
import {mkdtempSync,rmSync,writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join,resolve} from 'node:path';
import {test} from 'node:test';
import {Matrix4,Vector3,Quaternion} from '../../opensim-lab/vendor/three-anatomy.mjs';
import {SLOTS} from './thorax.mjs';
import {checkHeader,COUPLED_BYTES,createCoupledForecast} from './coupled.mjs';
import {compareWorld,forecastWorld} from './coupled-world.mjs';

const range = (p,n) => Array.from({length:n},(_,i)=>p+i);
const slots = [...range(102,5),...range(108,12),...range(135,25)];
const names = ['T','L1','L2','L3','L4','L5'];
const ids = Object.fromEntries(slots.map(k=>[k,'synthetic-'+k]));
const progress = i => 1-Math.sqrt(1-Math.min(i,570-i)/285);
const clock = range(0,571).map(i=>{
  const p = progress(i);
  return {t:i<=285?2*p:4.5-2*p,phase:i<=285?'descent':'ascent',pelvisDropMm:80*p,
    ...(i===285?{holdUntil:2.5}:{})};
});
const index = new Map(clock.map((row,i)=>[row.t,i]));
function original(i,k) {
  const s = progress(i);
  return new Matrix4().makeRotationY(.23+.002*k+.65*s).multiply(new Matrix4().makeRotationX(.2*s))
    .setPosition(.01*k+.1*s,.25-.5*s,.3*s*s);
}
function factor(i,j) {
  const s = progress(i);
  return new Matrix4().makeRotationZ((.42+.09*j)*s).multiply(new Matrix4().makeRotationX(.25*s*s))
    .setPosition(.018*(j+1)*s,.07*s*s,-.16*s).toArray();
}
const side = () => Object.fromEntries(['C','S','H','radius','ulna','K'].map(k=>[k,new Matrix4().toArray()]));
const rows = clock.map((c,i)=>({...c,trunkDeg:5*progress(i),lumbarFlexDeg:-9*progress(i),
  delta:{...Object.fromEntries(names.map((key,j)=>[key,factor(i,j)])),L:side(),R:side()}}));
const base = {clock,sample(t) {
  // A synthetic key provider with no interpolation capability or reference path.
  const i = index.get(t);
  assert.notEqual(i,undefined,'asked the base for non-key data');
  return {mode:'key',index:i,time:t,u:0,held:i===285,
    world:Object.fromEntries(slots.map(k=>[k,original(i,k)]))};
}};

// Independent column-major product, without Matrix4.multiply or the consumer's channel table.
function product(a,b) {
  const out = [];
  for (let c=0;c<4;c++) for (let r=0;r<4;r++) {
    let x = 0;
    for (let k=0;k<4;k++) x+=a[4*k+r]*b[4*c+k];
    out.push(x);
  }
  return out;
}
function expected(i,k) {
  return product(factor(i,k<=106?k-101:0),original(i,k).elements);
}
function between(left,right,u) {
  if (!u) return left;
  const unpack = values => {
    const p = new Vector3(), q = new Quaternion(), s = new Vector3();
    new Matrix4().fromArray(values).decompose(p,q,s);
    return {p,q,s};
  };
  const a = unpack(left), b = unpack(right);
  return new Matrix4().compose(a.p.lerp(b.p,u),a.q.slerp(b.q,u),a.s.lerp(b.s,u)).toArray();
}
function reference() {
  const meshes = [], frames = [];
  for (const k of slots) meshes[k] = {id:ids[k]};
  for (const [i,c] of clock.entries()) {
    const matrices = [];
    for (const k of slots) matrices[k] = expected(i,k);
    frames.push({...c,matrices,trunkDeg:rows[i].trunkDeg,lumbarFlexDeg:rows[i].lumbarFlexDeg});
  }
  return {meshes,frames};
}
const differs = (a,b) => a.some((x,i)=>Math.abs(x-b[i])>1e-11);
const predicted = forecastWorld(base,rows);
const {keys,midpoints,probes} = predicted.batches;

test('synthetic only: 42 slots, 571 left-multiplied keys, 570 midpoints, 8 hold/release probes',t=>{
  assert.deepEqual(SLOTS,slots);
  assert.deepEqual([keys.length,midpoints.length,probes.length],[571,570,8]);
  assert.deepEqual(probes.map(r=>r.time),[1.999999,2.000001,2.25,2.499999,2.5,2.500001,2.55,
    (2.5+clock[286].t)/2]);
  const ref = reference(), h = createHash('sha256');
  for (const group of [keys,midpoints,probes]) {
    for (const [i,f] of group.entries()) {
      const t = f.time, j = clock.findLastIndex(c=>c.t<=t);
      const start = j===285 ? 2.5 : clock[j].t;
      const u = t<=start ? 0 : (t-start)/(clock[j+1].t-start);
      if (group===keys) assert.equal(t,clock[i].t);
      if (group===midpoints) assert.equal(t,(clock[i].t+clock[i+1].t)/2);
      assert.equal(f.index,j);
      assert.equal(f.held,t>=2 && t<=2.5);
      assert.equal(f.u,u);
      assert.equal(f.matrices.length,42);
      for (const [n,k] of slots.entries()) {
        const m = between(ref.frames[j].matrices[k],ref.frames[j+1]?.matrices[k],u);
        assert.ok(!differs(m,f.matrices[n]),'independent world oracle');
        const b = Buffer.alloc(128);
        m.forEach((x,r)=>b.writeDoubleLE(x,8*r));
        h.update(b);
      }
    }
    if (group===keys) assert.equal(h.copy().digest('hex'),predicted.keySha256);
  }
  assert.equal(h.digest('hex'),predicted.allSha256);
  const stats = compareWorld(predicted,ids,ref);
  assert.equal(Object.values(stats).reduce((n,q)=>n+q.thorax+q.lumbar,0),48258);
  assert.ok(Object.values(stats).every(q=>q.maxAbs===0 && q.maxOriginMm===0));
  assert.deepEqual(keys[0].matrices,keys.at(-1).matrices);
  t.diagnostic('Synthetic only, 48258 matrices, SHA-256 '+predicted.allSha256);
});

test('noncommuting order, level swap, replay fallback and a separately interpolated delta diverge',()=>{
  const ref = reference(), bottom = ref.frames[285], m = bottom.matrices;
  const d = rows[285].delta.T, old = original(285,111).toArray(), ok = m[111];
  for (const bad of [product(old,d),old]) {
    m[111] = bad;
    assert.throws(()=>compareWorld(predicted,ids,ref),/target-difference/);
  }
  m[111] = ok;
  // A valid rigid swap passes matrix shape checks. The independent oracle must still catch it.
  const swapped = rows.map(q=>({...q,delta:{...q.delta,L1:q.delta.L5,L5:q.delta.L1}}));
  assert.throws(()=>compareWorld(forecastWorld(base,swapped),ids,ref),/target-difference/);
  const n = slots.indexOf(111), at = probes.at(-1);
  const wrong = product(between(d,rows[286].delta.T,at.u),between(old,original(286,111).toArray(),at.u));
  assert.ok(differs(wrong,at.matrices[n]));
  assert.ok(differs(between(ok,ref.frames[286].matrices[111],.25/(clock[286].t-2)),probes[2].matrices[n]));
  assert.deepEqual(probes[4].matrices,keys[285].matrices);
  assert.ok(differs(probes[5].matrices[n],ok));
  delete bottom.holdUntil;
  assert.throws(()=>compareWorld(predicted,ids,ref),/target-key/);
  bottom.holdUntil = 2.5;
  ref.meshes[103].id = ids[102];
  assert.throws(()=>compareWorld(predicted,ids,ref),/target-id/);
});

test('frozen snapshots keep both hashes stable and do not alias a source row or working matrix',()=>{
  assert.ok(Object.isFrozen(predicted) && Object.isFrozen(predicted.batches));
  for (const batch of [keys,midpoints,probes]) {
    assert.ok(Object.isFrozen(batch));
    assert.ok(batch.every(r=>Object.isFrozen(r) && Object.isFrozen(r.matrices) &&
      r.matrices.every(Object.isFrozen)));
    assert.throws(()=>{batch[0].matrices[0][0]=9;},TypeError);
  }
  const f = structuredClone(rows);
  const future = forecastWorld(base,f);
  f[285].delta.T.fill(0);
  f[285].holdUntil = 2.01;
  assert.deepEqual(future.batches.keys[285],keys[285]);
  assert.equal(future.allSha256,predicted.allSha256);
  assert.equal(future.keySha256,predicted.keySha256);
  assert.throws(()=>forecastWorld({...base,sample:t=>({...base.sample(t),time:t+.01})},rows),/base-time/);
});

test('varying every shoulder and arm group leaves all 42 outputs unchanged',()=>{
  const trial = structuredClone(rows);
  for (const [i,row] of trial.entries()) {
    for (const side of ['L','R']) for (const [j,key] of Object.keys(row.delta[side]).entries()) {
      row.delta[side][key] = factor(i,6+j+(side==='R'?6:0));
    }
  }
  assert.equal(forecastWorld(base,trial).allSha256,predicted.allSha256);
});

test('public header pins: no default profile, omitted assumptions, extra fields or alternate generator',()=>{
  const baseReplaySha256 = 'd7bbda7e7f5c13cee52cf670ec9ba0e657feba956e6c377d794a8bc01c08d662';
  const meta = {schema:'shoulder01.coupled/1',kind:'sensitivity',baseReplaySha256,
    sourceCommit:'52660aa992b9c9d488b968d9b26e6b4e219cdadf',
    inputs:{
      'replay-data.js':baseReplaySha256,
      'squat_frames_glideBs3par.json':'643b9b0ca99fe01cfcf00577054637bb0aa9ea2f',
      'trunk_arms_glideBs3par.json':'183cf8ec791235d2ee717efc020c150ad0237bbd',
      'lumbopelvic_glideBs3par_lp2.json':'25e3f991596a0315fa88af70d2e71460b161cb2f',
      builder:'368d3b457df0e29b4f6a1fcdadd59a3671d813f2'
    },assumptions:Array(6).fill('synthetic'),balance:'synthetic',frames:[]};
  checkHeader(meta);
  for (const patch of [{schema:'shoulder01.coupled/2'},{kind:'neutral'},{kind:'coupled'},
    {sourceCommit:meta.inputs.builder},{baseReplaySha256:'f'.repeat(64)},{profile:'par'},
    {balance:''},{assumptions:[]},{assumptions:[...meta.assumptions.slice(0,5),null]},
    {inputs:{...meta.inputs,extra:'b'.repeat(40)}}]) {
    assert.throws(()=>checkHeader({...meta,...patch}));
  }
  for (const k in meta.inputs) {
    assert.throws(()=>checkHeader({...meta,inputs:{...meta.inputs,[k]:'0'.repeat(meta.inputs[k].length)}}),
      /input-pins/);
  }
});

test('bad clock, hold, phase, depth, return and malformed world deltas fail before any base sampling',()=>{
  const never = {clock,sample(){throw new Error('premature-sample');}};
  function reject(change,pattern,i=1) {
    const trial = rows.slice();
    trial[i] = structuredClone(rows[i]);
    change(trial[i]);
    assert.throws(()=>forecastWorld(never,trial),pattern);
  }
  assert.throws(()=>forecastWorld(never,rows.slice(1)),/key-count/);
  reject(f=>{f.t+=.00001;},/paired-clock/);
  reject(f=>{f.phase='descent';},/paired-clock/,286);
  reject(f=>{f.pelvisDropMm+=.1;},/paired-clock/);
  reject(f=>{delete f.holdUntil;},/row-fields/,285);
  reject(f=>{f.holdUntil=2.499999;},/paired-clock/,285);
  reject(f=>{f.holdUntil=2.5;},/row-fields/,284);
  reject(f=>{f.lumbarFlexDeg=Infinity;},/axis-fields/);
  reject(f=>{f.trunkDeg+=1;},/paired-return/,286);
  reject(f=>{f.delta.L3[12]+=.001;},/paired-return/,569);
  reject(f=>{f.delta.L6=f.delta.L1;},/delta-fields/);
  reject(f=>{delete f.delta.T;},/delta-fields/);
  reject(f=>{delete f.delta.L.K;},/side-fields/);
  reject(f=>{f.delta.R.H.push(0);},/side-fields/);
  for (const name of names) {
    reject(f=>{f.delta[name][10]=NaN;},/delta-vector/);
    reject(f=>{f.delta[name][0]='1';},/delta-vector/);
    reject(f=>{f.delta[name].pop();},/delta-vector/);
    reject(f=>{f.delta[name][7]=.1;},/delta-layout/);
    reject(f=>{f.delta[name][0]+=1e-5;},/delta-rigid/);
    reject(f=>{f.delta[name]=new Matrix4().makeScale(1,-1,1).toArray();},/delta-rigid/);
  }
  const moved = rows.map(f=>({...f,delta:{...f.delta,T:factor(25,0)}}));
  assert.throws(()=>forecastWorld(never,moved),/delta-stance/);
  const noL2 = rows.map(f=>({...f,delta:{...f.delta,L2:factor(0,2)}}));
  assert.throws(()=>forecastWorld(base,noL2),/unchanged-group/);
});

test('real entry rejects missing, wrong and synthetic bytes before any access to the reference',async()=>{
  const cwd = import.meta.dirname;
  const dir = mkdtempSync(join(tmpdir(),'thorax-negative-'));
  try {
    const dummy = join(dir,'wrong'), short = join(dir,'short'), denied = join(dir,'unreadable');
    const projection = join(dir,'projection'), absent = join(dir,'absent');
    const bytes = Buffer.alloc(COUPLED_BYTES);
    writeFileSync(dummy,bytes);
    writeFileSync(short,'synthetic');
    writeFileSync(projection,Buffer.alloc(234176));
    await assert.rejects(createCoupledForecast(new Uint8Array(),bytes),/coupled-identity/);
    await assert.rejects(createCoupledForecast(null,bytes,{}),/source-count/);
    // Even stat on the target is denied by Node. Any premature file check changes the failure.
    const flags = ['--permission',...[resolve(cwd,'../..'),dummy,short,projection,absent]
      .map(path=>'--allow-fs-read='+path)];
    const invoke = args => spawnSync(process.execPath,[...flags,...args],{cwd,encoding:'utf8'});
    const proof = invoke(['-e',"try{require('node:fs').lstatSync(process.argv[1])}catch(e){console.log(e.code)}",denied]);
    assert.equal(proof.stdout.trim(),'ERR_ACCESS_DENIED');
    function blocked(input,reason,mode=['--seek2',denied],tail=[]) {
      const p = invoke(['check-coupled.mjs',...mode,'--projection',projection,'--coupled',input,...tail]);
      assert.equal(p.status,1);
      assert.equal(p.stdout,'');
      assert.deepEqual(JSON.parse(p.stderr),{blocked:true,reason,seek2BKeys:0,registeredFK:0});
    }
    blocked(absent,'coupled-file');
    blocked(short,'coupled-size');
    blocked(dummy,'coupled-identity');
    blocked(dummy,'coupled-identity',['--source-only']);
    blocked(dummy,'arguments',['--source-only'],['--seek2',denied]);
    blocked(dummy,'arguments',['--seek2',denied],['--coupled',short]);
    blocked(dummy,'same-path',['--seek2',dummy]);
    blocked(dummy,'mode',['--synthetic']);
  } finally {
    rmSync(dir,{recursive:true,force:true});
  }
});
