// No target needed. Read the exact seven public blobs, then exercise the unmodified entry.
import assert from 'node:assert/strict';
import {execFileSync, spawnSync} from 'node:child_process';
import {mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {test} from 'node:test';
import {Matrix4} from '../../opensim-lab/vendor/three-anatomy.mjs';
import {createThoraxSource, CHEST, PATH, SLOTS} from './thorax.mjs';

const cwd = import.meta.dirname;
const projection = execFileSync('python3',['-I','-B','-c',
  "import runpy;runpy.run_path('source.py')['pipe']('')"],{cwd});
const source = await createThoraxSource(projection);
const close = (m,n) => m.elements.every((v,i)=>Math.abs(v-n.elements[i])<1e-11);
const equal = (a,b) => SLOTS.every(k=>a.world[k].equals(b.world[k]));

test('named transport boundary and exact full local chain across reverse seeks',()=>{
  const {placement} = JSON.parse(projection);
  const c = i => new Matrix4().fromArray(placement[i].world);
  assert.equal(Object.keys(source.ids).length,42);
  assert.equal(new Set(Object.values(source.ids)).size,42);
  assert.deepEqual(PATH,[107,106,105,104,103,102,111]);
  assert.equal(JSON.parse(source.ids[111])[2],'thoracic12');
  const mounts = CHEST.map(k=>c(111).invert().multiply(c(k)));
  const keys = source.clock.map(({t})=>source.sample(t));
  for (const a of keys.reverse()) {
    const b = source.sample(a.time);
    assert.ok(a.mode === 'key' && equal(a,b) && a.world !== b.world);
    assert.ok(Object.keys(a.world).length === 42 && Object.keys(a.locals).length === 6);
    assert.ok([107,120,127,128,129,130,131,132,133,134].every(i=>!Object.hasOwn(a.world,i)));
    const via = a.anchor.clone();
    for (const k of PATH.slice(1)) assert.ok(close(via.multiply(a.locals[k]),a.world[k]));
    CHEST.forEach((k,i)=>assert.ok(close(via.clone().multiply(mounts[i]),a.world[k])));
  }
});

test('hold includes 2.5 s, interpolation starts there, no interpolation of locals',()=>{
  const start = source.sample(2), next = source.clock[286].t;
  for (const t of [2.000001,2.25,2.5]) {
    const q = source.sample(t);
    assert.ok(q.time===t && q.held && q.u===0 && q.mode==='hold' && equal(start,q));
  }
  for (const t of [2.500001, (next+2.5)/2, 2.55]) {
    const q = source.sample(t);
    assert.ok(q.time===t && !q.held && q.mode==='world-interpolation' && q.locals===null && !equal(start,q));
    assert.equal(q.u,(t-2.5)/(next-2.5));
  }
  assert.ok(equal(source.sample(0),source.sample(4.5)));
  for (const t of [-1,Infinity,NaN,4.51]) assert.throws(()=>source.sample(t),/time/);
});

test('reject another parent, changed clock, rib swap, competing rows and mutable aliases',async()=>{
  // Keep Python number spelling. A JS re-encode alone would change the fingerprint.
  const variants = execFileSync('python3',['-I','-B','-c',`
import sys, json
raw = sys.stdin.buffer.read()
def encode(f):
    return json.dumps(f,separators=(',',':'),allow_nan=False).encode()
assert encode(json.loads(raw)) == raw
for case in range(4):
    f = json.loads(raw)
    p = f["placement"]
    if case == 0: p["111"], p["107"] = p["107"], p["111"]
    if case == 1: f["clock"][285]["holdUntil"] = 2
    if case == 2: p["135"], p["136"] = p["136"], p["135"]
    if case == 3: f["drive"][285]["up"] *= -1
    print(encode(f).decode())
`],{input:projection,maxBuffer:2<<20}).toString().trimEnd().split('\n');
  assert.equal(variants.length,4);
  for (const data of variants) {
    await assert.rejects(createThoraxSource(Buffer.from(data)),/source-identity/);
  }
  const start = source.sample(0);
  await assert.rejects(createThoraxSource(projection,start),/one-source/);
  assert.throws(()=>source.sample(0,start),/time/);
  assert.throws(()=>{ start.world[111].elements[12] = 0; },TypeError);
  assert.throws(()=>{ start.locals[106].identity(); },TypeError);
  assert.throws(()=>{ source.clock[285].holdUntil = 2; },TypeError);
});

test('source-only CLI calls the native core, closes wrong paths and reads sources first',t=>{
  const tmp = mkdtempSync(join(tmpdir(),'thorax-'));
  t.after(()=>rmSync(tmp,{recursive:true,force:true}));
  const r = JSON.parse(execFileSync(process.execPath,['check.mjs','--source-only'],
    {cwd,env:{...process.env,NODE_V8_COVERAGE:tmp}}));
  assert.ok(r.keys===571 && r.midpoints===570 && r.probes===8 && r.reference===null);
  assert.ok(r.seek2BKeys===0 && r.shoulderSlots===0 && r.registeredFK===0 && r.intermediateFK===0);
  assert.ok(r.controls.wrongParentMm>0 && r.controls.frozenOffsetsMm>0 && r.controls.ignoredHoldMm>0);
  assert.ok(r.controls.rigidBetweenMm > 1e-9);
  assert.ok(r.controls.localShiftMm.slice(0,5).every(n=>n>0) && r.controls.localShiftMm[5]<1e-9);
  const files = readdirSync(tmp).flatMap(f=>JSON.parse(readFileSync(join(tmp,f))).result);
  const core = files.find(x=>x.url === new URL('../../motion-core/kinematics.mjs',import.meta.url).href);
  for (const fn of ['composeMatrixPose','forwardKinematics']) {
    assert.equal(core.functions.find(f=>f.functionName===fn).ranges[0].count,1722);
  }
  const reject = (args,reason)=>{
    const run = spawnSync(process.execPath,['check.mjs',...args],{cwd,encoding:'utf8'});
    assert.ok(run.status===1 && !run.stdout && JSON.parse(run.stderr).reason===reason);
  };
  const wrong = join(tmp,'unexpected.js');
  reject(['--seek2',wrong],'mode');
  reject(['--source-only','--par-replay',wrong],'arguments');
  reject(['--par-replay',wrong,'--source-dir',tmp],'parSourcesBlob-file');
  writeFileSync(wrong,Buffer.alloc(22173151));
  reject(['--par-replay',wrong],'par-identity');
});
