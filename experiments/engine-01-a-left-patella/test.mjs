// Checkout-only checks. Comparators are exercised with the public lower,
// the optional c05 shell and deliberately invalid files, never a private B.
import {test} from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,writeFileSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {execFileSync,spawnSync} from 'node:child_process';
import {inflateRawSync} from 'node:zlib';
import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import {openArchive} from '../engine-01-a-offline-player/archive.mjs';
import {importReplay} from '../engine-01-a-offline-player/importer.mjs';
import {forecast,verify,rightOnly,track,pins} from './source.mjs';
import {player,same} from './timeline.mjs';
import {consumer,checkView} from './consumer.mjs';
import {archive,compareLower,checkGeometry} from './compare.mjs';
import {controls} from './controls.mjs';

const {NINE_PROFILE:profile,LOWER:lower,CHECK_C05}=process.env;
const inputs={skip:!profile || !lower ? 'set NINE_PROFILE and LOWER' : false};
const digest='6da5550509095298bb4be9bf38240329824a42b5a8b4c5eca00e7740d067f4dc';
let cached;
const load=()=>cached??=forecast(profile,lower);

test('neither comparator can inspect a path before the sealed forecast',async()=>{
  const fake=Object.freeze({reportSha256:digest});
  const path=new Proxy({},{get(){throw Error('early-file-access');}});
  await assert.rejects(compareLower(fake,path),/^Error: forecast-required$/);
  await assert.rejects(archive(fake,'seek2',path),/^Error: forecast-required$/);
  await assert.rejects(forecast('a','b','target'),/source-arguments/);
});

test('only the masked right input is parsed until the forecast is sealed',inputs,async t=>{
  let right=0, left=0;
  const parse=JSON.parse;
  const spy=t.mock.method(JSON,'parse',function(raw,...args) {
    if (typeof raw==='string' || Buffer.isBuffer(raw)) {
      if (raw.includes('"bones_right"')) right++;
      if (raw.includes('"bones_left"') || raw.includes('"hip_centre_left"')) left++;
    }
    return parse(raw,...args);
  });
  const source=await load();
  verify(source);
  assert.equal(source.reportSha256,digest);
  assert.deepEqual([right,left],[1,0]);
  await compareLower(source,lower);
  assert.deepEqual([right,left],[2,1]);
  spy.mock.restore();
});

test('the 571 source pairs are immutable and bound to one issued drive',inputs,async()=>{
  const s=await load(), other=await forecast(profile,lower);
  assert.equal(s.reportSha256,other.reportSha256);
  const rows=rightOnly(lower);
  assert.equal(rows.length,571);
  assert.ok(rows.every(k=>!('bones_left' in k) && !('hip_centre_left' in k.pelvis)));
  assert.equal(track(rows.map(r=>r.bones_right.patella)),pins.right20);
  assert.ok(s.keys.every((v,i)=>same(v,s.samples[i].world) &&
    s.parents[i]===s.drive.frames[i].matrices[3] &&
    Object.isFrozen(v) && Object.isFrozen(s.clock[i]) && Object.isFrozen(s.locals[i])));
  assert.throws(()=>{s.samples[620].world[12]+=.01;},TypeError);
  assert.throws(()=>{s.parents[0][14]=1;},TypeError);
  assert.throws(()=>s.advance(0,0,40,other.parents[0],s.locals[0]),/computed-femur/);
  assert.throws(()=>s.advance(0,0,40,s.parents[0],other.locals[0]),/patella-local/);
  assert.throws(()=>s.consume(0,41,s.parents[0],other.keys[0]),/patella-receipt/);
  assert.throws(()=>s.consume(0,41,s.parents[0],s.keys[0],s.keys[0]),/patella-receipt/);
  verify(s);
});

test('hold includes 2.5 s, no child FK in the release interval, return and random access',inputs,async()=>{
  const s=await load(), actor=consumer(s);
  for (const t of [4.5,2.5,2.000001,2,2.25,1.999999,2.499999,2.500001,0]) {
    const {hit,world}=actor.seek(t);
    if (t>=2 && t<=2.5) {
      assert.ok(hit.held && !hit.u && hit.index===285 && same(world,s.keys[285]));
    } else if (t===0 || t===4.5) {
      assert.ok(!hit.held && same(world,s.keys[0]));
    } else {
      assert.ok(!hit.held && hit.u>0 && hit.u<1 && !same(world,s.keys[285]));
    }
  }
  assert.throws(()=>actor.seek(2.5,41),/one-time/);
  assert.throws(()=>actor.seek(-1),/sample-time/);
  assert.throws(()=>actor.seek(NaN),/seek-time/);
  const clock=s.clock.slice();
  clock[285]={...clock[285],holdUntil:undefined};
  assert.throws(()=>player(clock,s.keys),/schedule-hold/);
  assert.deepEqual([s.report.keys,s.report.midpoints,s.report.probes,s.report.orders,
    s.report.held,s.report.seeks],[571,570,8,3,6,3447]);
});

test('bad mounts still match endpoints, radial-only change keeps rotation and shift affects 41',inputs,async()=>{
  const q=controls(await load(),lower);
  assert.deepEqual([q.invalidRoutesRejected,q.equalWritesRejected,q.staleHoldRejected],[15,1149,true]);
  for (const bad of [q.femurBasisUnderTibia,q.reflectionOmitted,q.frozenLocal,q.frozenRadial]) {
    assert.ok(bad.endpointsMaxAbs<1e-12 && bad.heldDifferences===6);
    assert.ok([bad.keys,bad.midpoints,bad.probes].every(g=>g.maxAbs>1e-8));
  }
  assert.equal(q.edge.changed41,1149);
  assert.equal(q.edge.unchangedKeyHash,pins.previousKeys);
  assert.equal(q.edge.precedingTracks,23);
  assert.equal(q.seek2BKeys,0);
});

test('lower is a separate same-producer comparison with actual replay substitution rejected',inputs,async()=>{
  const q=await compareLower(await load(),lower);
  assert.deepEqual([q.scope,q.referenceWritesRejected,q.lowerKeys,q.seek2BKeys],
    ['same-producer-lower',1149,571,0]);
  for (const g of [q.patella41,q.parent40]) {
    assert.deepEqual(Object.values(g).map(v=>v.count),[571,570,8]);
    assert.ok(Object.values(g).every(v=>v.maxAbs<1e-8));
  }
});

test('CLI rejects corrupt inputs before the seal and a missing target only after the seal',inputs,t=>{
  const dir=mkdtempSync(join(tmpdir(),'patella-test-'));
  t.after(()=>rmSync(dir,{recursive:true,force:true}));
  const wrongLower=join(dir,'wrong-lower'),wrongDrive=join(dir,'wrong-drive'),missing=join(dir,'missing');
  writeFileSync(wrongLower,Buffer.alloc(2943105));
  writeFileSync(wrongDrive,Buffer.alloc(433809));
  const main=['--drive',profile,'--lower',lower];
  for (const [args,reason,after] of [
    [['--drive',profile,'--source-only'],'arguments',false],
    [[...main,'--seek2',missing,'--source-only'],'arguments',false],
    [[...main,'--seek2',lower],'distinct-files',false],
    [['--drive',profile,'--lower',wrongLower,'--seek2',missing],'lower-identity',false],
    [['--drive',wrongDrive,'--lower',lower,'--seek2',missing],'profile-identity',false],
    [[...main,'--seek2',missing],'file-or-size',true]
  ]) {
    const r=spawnSync(process.execPath,['cli.mjs',...args],{cwd:import.meta.dirname,encoding:'utf8'});
    assert.equal(r.status,1);
    assert.equal(r.stdout,'');
    const logs=r.stderr.trim().split('\n').map(x=>JSON.parse(x));
    assert.equal(logs.length,after?2:1);
    if (after) {
      assert.equal(logs[0].stage,'forecast-frozen');
      assert.equal(logs[0].reportSha256,digest);
    }
    assert.deepEqual(logs.at(-1),{blocked:true,stage:after?'seek2':'inputs',reason,verdict:null});
  }
});

test('original c05 geometry witness, distinct roles and detached output',
  {skip:inputs.skip || (CHECK_C05==='1'?false:'set CHECK_C05=1 with the local c05 object')},async()=>{
    const s=await load();
    const blob='bdb796e4981658004197f34541ecdd5084b69aea';
    const raw=execFileSync('git',['--no-lazy-fetch','--no-replace-objects','cat-file','blob',blob],
      {cwd:import.meta.dirname,maxBuffer:50581611});
    const input=await openArchive(raw,'c05',inflateRawSync);
    const data=await importReplay(T,input);
    try {
      const witness=checkGeometry(input,data);
      assert.deepEqual(witness.roles.map(x=>[x.slot,x.id,x.mirrorZ]),
        [[19,'femur-r',false],[20,'patella-r',false],[40,'femur-l',true],[41,'patella-l',true]]);
      assert.ok(witness.mirrorAndWinding && witness.uniqueBuffers===4);
      const before=track(data.objects.map(o=>o.matrix.elements));
      assert.equal(checkView(s,data.objects[41]).seeks,3447);
      assert.equal(track(data.objects.map(o=>o.matrix.elements)),before);
      assert.throws(()=>consumer(s,data.objects[20]),/patella-view/);
      const meshes=input.meshes.slice();
      for (const wrong of [{id:'patella-r'},{mirrorZ:false},{geometry:'femur'}]) {
        meshes[41]={...input.meshes[41],...wrong};
        assert.throws(()=>checkGeometry({...input,meshes},data),/geometry-41/);
      }
      // Substitute only the position bytes in a throwaway descriptor.
      // Keep the left name, count, slot, winding metadata and reflection flag.
      const objects=data.objects.slice(), scene={children:objects};
      for (const {slot} of witness.roles) objects[slot]={...objects[slot],isMesh:true,parent:scene};
      const original=objects[41].geometry;
      objects[41].geometry={
        userData:original.userData,getIndex:()=>null,
        getAttribute:key=>objects[20].geometry.getAttribute(key)
      };
      assert.throws(()=>checkGeometry(input,{...data,scene,objects}),/geometry-41/);
      assert.equal((await data.capture()).sha256,data.initial.sha256);
      verify(s);
    } finally {data.dispose();}
  });
