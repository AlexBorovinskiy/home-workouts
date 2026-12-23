// The full two-pane test uses a generated robot. The optional c05 test
// attaches the real drive to geometry only. No test reads original B.
import {test} from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,readFileSync,writeFileSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {inflateRawSync} from 'node:zlib';
import {execFileSync,spawnSync} from 'node:child_process';
import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import {openArchive} from '../engine-01-a-offline-player/archive.mjs';
import {importReplay,snapshotScene} from '../engine-01-a-offline-player/importer.mjs';
import {queries} from '../engine-01-a-left-preview/chain-view.mjs';
import {checkGeometry} from '../engine-01-a-left-patella/compare.mjs';
import {observe} from '../engine-01-a-nine-preview/floor.mjs';
import {openDemo as openPrevious,realBindings} from '../engine-01-a-23-preview/scenes.mjs';
import * as prior from '../engine-01-a-23-preview/distal.mjs';
import {profileSha,proof,size,header,offset} from './patella-format.mjs';
import {openRecording,openDemo,context,indices} from './assembly.mjs';
import {slots,projectProfile,motion,hashes,checkProfile} from './patella.mjs';
import {audit} from './audit.mjs';
import {controls} from './controls.mjs';

const {NINE_PROFILE,LOWER,CHECK_C05}=process.env;
const source={skip:!NINE_PROFILE || !LOWER?'set NINE_PROFILE and LOWER':false};
const same=(a,b)=>a.elements.every((v,k)=>Object.is(v,b.elements[k]));

test('full comparison, 20 remains context and 41 has a distinct highlighted object',async t=>{
  const p=await openDemo();
  t.after(()=>p.dispose());
  assert.deepEqual(slots,[...prior.slots,41]);
  assert.ok(context.includes(20) && !context.includes(41) && context.length===136);
  assert.equal(p.right[41].geometry,p.left[41].geometry);
  assert.notEqual(p.right[41].geometry,p.right[20].geometry);
  assert.equal(p.left[20].material,p.right[20].material);
  assert.notEqual(p.left[41].material,p.right[41].material);
  p.seek(2.25);
  const r=await audit(p);
  assert.equal(p.pose.time,2.25);
  assert.deepEqual([r.orders,r.seeks,r.heldCount,r.floorSamples,r.seek2BKeys,r.intermediateFK],
    [3,3447,6,1149,0,0]);
  assert.deepEqual(r.groups.map(g=>[g.times,g.left,g.right,g.previous,g.added,g.recorded,g.control20]),
    [[571,91360,91360,13133,571,77656,571],[570,91200,91200,13110,570,77520,570],
      [8,1280,1280,184,8,1088,8]]);
  assert.ok(r.deepMaxAbs41<1e-8 && r.groups.every(g=>g.maxAbs41<1e-8));
  const before=p.right.map(o=>o.matrixWorld.clone());
  const original=p.left.map(o=>o.material);
  for (const slot of [...p.distal,null]) for (const on of [false,true]) {
    p.inspect(slot);
    p.highlight(on);
    p.verify(p.pose);
    assert.ok(indices.every(i=>original[i]===p.left[i].material &&
      same(p.right[i].matrixWorld,before[i]) &&
      (p.left[i].material!==p.right[i].material)===(on && slots.includes(i))));
  }
  // Separate geometric witnesses. Only a disposable copy of a distal
  // view moves. The original heel must remain distinguishable.
  const other=p.right.map(o=>({geometry:o.geometry,matrixWorld:o.matrixWorld.clone()}));
  const measure=observe({...p,left:p.right,right:other});
  assert.deepEqual(measure(),{heel:0,representative:0,distal:0});
  other[26].matrixWorld.elements[13]-=.01;
  const delta=measure();
  assert.ok(delta.heel===0 && delta.representative===0 && delta.distal>0);
});

test('the 23 previous robot tracks and all unrelated objects are unchanged by ID',async t=>{
  const p=await openDemo(), q=await openPrevious();
  t.after(()=>{p.dispose();q.dispose();});
  const oldIndex=p.left.map(o=>q.left.findIndex(b=>b.name===o.name));
  assert.equal(new Set(oldIndex).size,160);
  assert.ok(oldIndex.every(j=>j>=0));
  assert.ok(prior.slots.every(i=>i===oldIndex[i]));
  assert.ok(indices.every(i=>p.data.initial.records[i].positionHash===
    q.data.initial.records[oldIndex[i]].positionHash));
  let preserved=0;
  for (const time of queries(p.drive.frames)) {
    p.seek(time);
    q.seek(time);
    for (const i of indices) {
      // Only the two synthetic covers have a new robot command.
      if (i===20 || i===41) continue;
      const j=oldIndex[i];
      assert.ok(same(p.left[i].matrixWorld,q.left[j].matrixWorld) &&
        same(p.right[i].matrixWorld,q.right[j].matrixWorld));
      preserved++;
    }
  }
  assert.equal(preserved,158*1149);
  assert.equal(q.drive.keys,p.drive.previousKeys);
  assert.equal(q.drive.samples,p.drive.previousSamples);
});

test('deep-phase counterexamples, wrong roles, equal replay and late 40 fail',async()=>{
  const r=await controls();
  assert.deepEqual([r.lateParent,r.referenceReplay,r.equalReplay],[1149,1149,1149]);
  assert.ok(r.wrongParent.end<1e-8 && r.wrongParent.deep>1e-8);
  assert.ok(r.frozenRadial.end<1e-8 && r.frozenRadial.deep>1e-8 && r.frozenRadial.rotation<1e-8);
  assert.ok(r.staleHoldRejected && r.sideSwapRejected && r.roleRejected &&
    r.reflectionRejected && r.indexRejected);
});

test('no target read without a genuine new profile',async t=>{
  let reads=0;
  const read=()=>{reads++;throw Error('early');};
  const p=await openDemo();
  t.after(()=>p.dispose());
  for (const fake of [null,p.drive,{...p.drive,kind:'seek2',sha:profileSha}]) {
    await assert.rejects(openRecording(fake,read),/verified-profile-required/);
  }
  assert.equal(reads,0);
  await assert.rejects(projectProfile(new Uint8Array(proof.previousSize)),/profile-size/);
  await assert.rejects(projectProfile(new Uint8Array(size)),/profile-identity/);
});

function prepare(t) {
  const root=mkdtempSync(join(tmpdir(),'profile-24-'));
  t.after(()=>rmSync(root,{recursive:true,force:true}));
  const file=join(root,'new.profile');
  execFileSync(process.execPath,['prepare.mjs','--previous',NINE_PROFILE,'--lower',LOWER,'--out',file],
    {cwd:import.meta.dirname});
  return {file,root,bytes:readFileSync(file)};
}

test('source bytes, 23-track compatibility, control seals and target ordering',source,async t=>{
  const {file,root,bytes}=prepare(t);
  const d=await projectProfile(bytes);
  checkProfile(d);
  assert.equal(d.source,proof.sourceSeal);
  assert.ok(bytes.subarray(header.length,offset).equals(readFileSync(NINE_PROFILE)));
  for (const k of ['previousKeys','previousSamples','patellaKeys','patellaSamples'])
    assert.equal(d[k],proof[k]);
  for (const i of [0,header.length,offset-1,offset,bytes.length-1]) {
    const change=Buffer.from(bytes);
    change[i]^=1;
    await assert.rejects(projectProfile(change),/profile-identity/);
  }
  assert.throws(()=>{d.frames[285].matrices[23][0]=0;},TypeError);
  let reads=0;
  const target=()=>{reads++;return new Uint8Array(56131164);};
  const previous=await prior.projectProfile(readFileSync(NINE_PROFILE));
  for (const invalid of [previous,{...d}])
    await assert.rejects(openRecording(invalid,target),/verified-profile-required/);
  assert.equal(reads,0);
  await assert.rejects(openRecording(d,target),/archive-identity/);
  assert.equal(reads,1);

  const cli=(...args)=>spawnSync(process.execPath,['check.mjs','--drive',file,...args],
    {cwd:import.meta.dirname,encoding:'utf8'});
  const missing=join(root,'missing'), bad=join(root,'wrong-lower');
  writeFileSync(bad,Buffer.alloc(2943105));
  for (const [args,reason] of [[[],'arguments'],[['--lower',bad,'--seek2',missing],'lower-identity'],
    [['--lower',LOWER,'--seek2',file],'file-alias']]) {
    const result=cli(...args);
    assert.equal(result.status,1);
    assert.equal(result.stdout,'');
    assert.deepEqual(JSON.parse(result.stderr),{blocked:true,verdict:null,reason});
  }
  const run=cli('--lower',LOWER);
  assert.equal(run.status,0);
  const seal=JSON.parse(run.stdout);
  assert.deepEqual([seal.commands,seal.calculatedKeys,seal.worldSamples,seal.seek2BKeys],[571,13704,13872,0]);
  assert.deepEqual([seal.keys,seal.samples],[d.keys,d.samples]);
  const reject=cli('--lower',LOWER,'--seek2',missing);
  assert.equal(reject.status,1);
  assert.equal(reject.stdout,'');
  const log=reject.stderr.trim().split('\n').map(v=>JSON.parse(v));
  assert.equal(log.length,2);
  assert.deepEqual(log[0],seal);
  assert.equal(log[1].reason,'file-or-size');
});

test('real drive on the c05 mesh identities only, same old 23 and 136 untouched consumers',
  {skip:source.skip || (CHECK_C05==='1'?false:'set CHECK_C05=1 with the c05 object')},async t=>{
    const {bytes}=prepare(t);
    const drive=await projectProfile(bytes);
    const previous=await prior.projectProfile(readFileSync(NINE_PROFILE));
    checkProfile(drive);
    const blob='bdb796e4981658004197f34541ecdd5084b69aea';
    const raw=execFileSync('git',['--no-lazy-fetch','--no-replace-objects','cat-file','blob',blob],
      {cwd:import.meta.dirname,maxBuffer:50581611});
    const input=await openArchive(raw,'c05',inflateRawSync);
    const data=await importReplay(T,input);
    t.after(()=>data.dispose());
    const binding=await realBindings(input,data);
    const witness=await checkGeometry(input,data);
    assert.equal(witness.uniqueBuffers,4);
    assert.ok(witness.mirrorAndWinding);
    function stage() {
      const scene=new T.Scene();
      t.after(()=>scene.clear());
      // Empty poses. No donor replay rows are copied.
      const view=data.objects.map(o=>{
        const obj=new T.Mesh(o.geometry,o.material);
        obj.name=o.name;
        obj.matrixAutoUpdate=false;
        scene.add(obj);
        return obj;
      });
      binding(view,scene);
      return {scene,view};
    }
    const {scene,view}=stage(), old=stage();
    assert.equal((await snapshotScene(scene)).sha256,data.initial.sha256);
    const wrong=view.slice();
    [wrong[21],wrong[40]]=[wrong[40],wrong[21]];
    assert.throws(()=>motion(drive,wrong),/femur-role/);
    const a=motion(drive,view), b=prior.motion(previous,old.view);
    const times=queries(drive.frames), order=times.map((_,i)=>i).sort((i,j)=>times[i]-times[j]);
    const identity=new T.Matrix4();
    for (const sequence of [order,order.slice().reverse(),order.map((_,i)=>(173*i+31)%1149)]) {
      const rows=Array(times.length);
      for (const q of sequence) {
        const hit=a.seek(times[q]), priorHit=b.seek(times[q]);
        scene.updateMatrixWorld(true);
        old.scene.updateMatrixWorld(true);
        binding(view,scene);
        a.verify(hit);
        b.verify(priorHit);
        assert.deepEqual(hit,priorHit);
        assert.ok(prior.slots.every(i=>same(view[i].matrixWorld,old.view[i].matrixWorld)));
        assert.ok(context.every(i=>same(view[i].matrixWorld,identity)));
        rows[q]=slots.map(i=>view[i].matrixWorld.toArray());
      }
      const actual=await hashes(rows);
      assert.ok(Object.entries(actual).every(([k,v])=>drive[k]===v));
    }
    for (const time of [0,1.787301,2,2.25,2.5,2.500001,4.5]) {
      for (const i of [40,41]) {
        const hit=a.seek(time), m=view[i].matrix;
        m.copy(m.clone());
        assert.throws(()=>a.verify(hit),new RegExp('late-write-'+i));
      }
    }
    assert.equal((await data.capture()).sha256,data.initial.sha256);
    assert.equal((await snapshotScene(scene)).sha256,data.initial.sha256);
  });
