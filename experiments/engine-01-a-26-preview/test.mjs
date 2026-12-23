// All recording-side tests here use the robot. Optional pinned c05 is
// solely a real mesh fixture. No test accepts a B archive argument.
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
import {observe} from '../engine-01-a-nine-preview/floor.mjs';
import {realBindings} from '../engine-01-a-23-preview/scenes.mjs';
import {openDemo as openPrevious} from '../engine-01-a-24-preview/assembly.mjs';
import * as prior from '../engine-01-a-24-preview/patella.mjs';
import {profileSha,proof,size,header,offset,start} from './chain-format.mjs';
import {openRecording,openDemo,context,indices,rightGeometry} from './assembly.mjs';
import {slots,projectProfile,motion,hashes,checkProfile} from './proximal.mjs';
import {audit} from './audit.mjs';
import {controls} from './controls.mjs';
import {connect} from './joints.mjs';
import {robotSource} from './right-robot.mjs';

const {PREV,PROFILE,LOWER,CHECK_C05}=process.env;
const source={skip:!PREV || !PROFILE || !LOWER?'set PREV, PROFILE and LOWER':false};
const same=(a,b)=>a.elements.every((v,k)=>Object.is(v,b.elements[k]));

test('26 calculated poses, unmodified context, highlight, separate floor witnesses',async t=>{
  const p=await openDemo();
  t.after(()=>p.dispose());
  assert.deepEqual(slots,[...prior.slots,19,0]);
  assert.ok(context.includes(20) && context.includes(1) && context.length===134);
  for (const i of [19,0]) {
    assert.equal(p.left[i].geometry,p.right[i].geometry);
    assert.notEqual(p.left[i].material,p.right[i].material);
  }
  for (const i of [1,20]) assert.equal(p.left[i].material,p.right[i].material);
  p.seek(2.25);
  const r=await audit(p);
  assert.equal(p.pose.time,2.25);
  assert.deepEqual([r.orders,r.seeks,r.heldCount,r.floorSamples,r.seek2BKeys,r.intermediateFK],
    [3,3447,6,1149,0,0]);
  assert.deepEqual(r.groups.map(g=>[g.times,g.left,g.right,g.previous,g.added,g.recorded,g.control20]),
    [[571,91360,91360,13704,1142,76514,571],[570,91200,91200,13680,1140,76380,570],
      [8,1280,1280,192,16,1072,8]]);
  assert.ok(Object.values(r.deepMax).every(x=>x<1e-8) &&
    r.groups.every(g=>g.maxAbs19<1e-8 && g.maxAbs0<1e-8 && g.control1===g.times && g.rightFoot===17*g.times));
  p.scene.position.x=.01;
  p.scene.updateMatrixWorld(true);
  assert.throws(()=>p.verify(p.pose),/canonical-world/);
  p.scene.position.x=0;
  p.scene.updateMatrixWorld(true);
  p.verify(p.pose);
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
  const other=p.right.map(o=>({geometry:o.geometry,matrixWorld:o.matrixWorld.clone()}));
  const measure=observe({...p,left:p.right,right:other});
  assert.deepEqual(measure(),{heel:0,representative:0,distal:0});
  other[26].matrixWorld.elements[13]-=.01;
  const delta=measure();
  assert.ok(delta.heel===0 && delta.representative===0 && delta.distal>0);
});

test('all 160 left and prior 24 plus 134 right tracks preserved by ID',async t=>{
  const p=await openDemo(), q=await openPrevious();
  t.after(()=>{p.dispose();q.dispose();});
  const oldIndex=p.left.map(o=>q.left.findIndex(b=>b.name===o.name));
  assert.equal(new Set(oldIndex).size,160);
  assert.ok(oldIndex.every(j=>j>=0));
  assert.ok(prior.slots.every(i=>i===oldIndex[i]));
  assert.ok(indices.every(i=>{
    const a=p.data.initial.records[i],b=q.data.initial.records[oldIndex[i]];
    return a.nameHash===b.nameHash && a.positionHash===b.positionHash && a.indexHash===b.indexHash;
  }));
  let preserved=0,original=0;
  for (const time of queries(p.drive.frames)) {
    p.seek(time);
    q.seek(time);
    for (const i of indices) {
      const j=oldIndex[i];
      assert.ok(same(p.left[i].matrixWorld,q.left[j].matrixWorld));
      original++;
      if (i===19 || i===0) continue;
      assert.ok(same(p.right[i].matrixWorld,q.right[j].matrixWorld));
      preserved++;
    }
  }
  assert.equal(original,160*1149);
  assert.equal(preserved,158*1149);
  assert.equal(q.drive.keys,p.drive.keptKeys);
  assert.equal(q.drive.samples,p.drive.keptSamples);
});

test('equal replay, swapped roles and frozen knee translation fail inside two scenes',async()=>{
  const r=await controls();
  assert.deepEqual([r.shifted,r.wrongRole,r.copyRejected],[571,571,571]);
  for (const n of [0,19]) assert.deepEqual([r.equalWrites[n],r.replayWrites[n]],[1149,1149]);
  const f=r.frozenTranslation;
  assert.ok(f.end<1e-8 && f.deep>1e-8 && f.basis<1e-8 && f.reason==='comparison');
  assert.ok(r.staleRejected && r.geometrySwaps===3 && r.worldSwaps===3);
});

test('keep world guards and event identity when the endpoints coincide',async t=>{
  const p=await openDemo();
  t.after(()=>p.dispose());
  const clock=p.drive.frames;
  const {reference,commands}=robotSource(clock,'normal');
  const left=p.right[127],right=p.right[128];
  const hit=p.seek(2);
  const source=connect(reference,commands,clock,left,right);
  assert.throws(()=>source.hip(hit,left),/current-128/);
  assert.throws(()=>source.hip({...hit,held:false},right),/current-key/);
  assert.throws(()=>source.hip({...hit,u:.5},right),/current-key/);
  const femur=source.hip(hit,right);
  assert.throws(()=>source.knee({...hit},femur),/current-event/);
  const another=connect(reference,commands,clock,left,right);
  source.hip(hit,right);
  assert.throws(()=>source.knee(hit,another.hip(hit,right)),/current-19/);
  const forged=commands.slice();
  forged[285]={...commands[285],sideChange:[.001,0,0]};
  assert.throws(()=>connect(reference,Object.freeze(forged),clock,left,right).hip(hit,right),/bilateral-axis/);
  assert.throws(()=>connect({...reference,side:'l'},commands,clock,left,right),/body-side/);
  assert.throws(()=>connect({...reference,units:'mm'},commands,clock,left,right),/link-frame/);
  // Simulate an equal second write during the consumer's own copy. Detect
  // it at placement, including on 19 before the one-shot knee handoff.
  for (const n of [19,0]) {
    const m=p.right[n].matrix, copy=m.copy;
    m.copy=function(value) {copy.call(this,value);return copy.call(this,value);};
    try {assert.throws(()=>p.seek(2.25),new RegExp('placement-'+n));}
    finally {delete m.copy;}
    p.seek(2.25);
  }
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
  const root=mkdtempSync(join(tmpdir(),'profile-26-'));
  t.after(()=>rmSync(root,{recursive:true,force:true}));
  const file=join(root,'new.profile');
  execFileSync(process.execPath,['prepare.mjs','--previous',PREV,'--profile',PROFILE,'--lower',LOWER,'--out',file],
    {cwd:import.meta.dirname});
  return {file,root,bytes:readFileSync(file)};
}

test('source bytes, 24-track compatibility, control seals and target ordering',source,async t=>{
  const {file,root,bytes}=prepare(t);
  const d=await projectProfile(bytes);
  checkProfile(d);
  assert.equal(d.source,proof.sourceSeal);
  assert.ok(bytes.subarray(header.length,offset).equals(readFileSync(PREV)));
  for (const k of ['rightKeys','rightSamples'])
    assert.equal(d[k],proof[k]);
  for (const i of [0,header.length,offset-1,offset,start,start+15*8,bytes.length-1]) {
    const change=Buffer.from(bytes);
    change[i]^=1;
    await assert.rejects(projectProfile(change),/profile-identity/);
  }
  // Authenticated projection: attempted freeze of only t(L) on a copy.
  const frozen=Buffer.from(bytes), first=start+(15+12)*8;
  for (let i=1;i<571;i++) bytes.copy(frozen,first+i*31*8,first,first+24);
  assert.ok(!frozen.equals(bytes) && frozen.subarray(-31*8).equals(bytes.subarray(-31*8)));
  await assert.rejects(projectProfile(frozen),/profile-identity/);
  assert.equal(d.keptKeys,proof.previousKeys);
  assert.equal(d.keptSamples,proof.previousSamples);
  for (const j of [1,2,23,24,25]) assert.throws(()=>{d.frames[285].matrices[j][0]=0;},TypeError);
  let reads=0;
  const target=()=>{reads++;return new Uint8Array(56131164);};
  const previous=await prior.projectProfile(readFileSync(PREV));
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
  assert.deepEqual([seal.commands,seal.calculatedKeys,seal.worldSamples,seal.seek2BKeys],[571,14846,15028,0]);
  assert.deepEqual([seal.keys,seal.samples],[d.keys,d.samples]);
  const reject=cli('--lower',LOWER,'--seek2',missing);
  assert.equal(reject.status,1);
  assert.equal(reject.stdout,'');
  const log=reject.stderr.trim().split('\n').map(v=>JSON.parse(v));
  assert.equal(log.length,2);
  assert.deepEqual(log[0],seal);
  assert.equal(log[1].reason,'file-or-size');
});

test('real drive on the c05 mesh identities only, same old 24 and 134 untouched consumers',
  {skip:source.skip || (CHECK_C05==='1'?false:'set CHECK_C05=1 with the c05 object')},async t=>{
    const {bytes}=prepare(t);
    const drive=await projectProfile(bytes);
    const previous=await prior.projectProfile(readFileSync(PREV));
    checkProfile(drive);
    const blob='bdb796e4981658004197f34541ecdd5084b69aea';
    const raw=execFileSync('git',['--no-lazy-fetch','--no-replace-objects','cat-file','blob',blob],
      {cwd:import.meta.dirname,maxBuffer:50581611});
    const input=await openArchive(raw,'c05',inflateRawSync);
    const data=await importReplay(T,input);
    t.after(()=>data.dispose());
    const binding=await realBindings(input,data);
    await rightGeometry(input,data);
    const swapped=input.meshes.slice();
    [swapped[127],swapped[128]]=[swapped[128],swapped[127]];
    await assert.rejects(rightGeometry({...input,meshes:swapped},data),/right-buffer-127/);
    for (const n of [0,19]) {
      const meshes=input.meshes.slice();
      meshes[n]={...meshes[n],mirrorZ:true};
      await assert.rejects(rightGeometry({...input,meshes},data),/buffer-0|geometry-19/);
    }
    assert.equal(input.meshes[1].id,'fibula-r');
    assert.equal(input.meshes[20].id,'patella-r');
    assert.ok(input.meshes.slice(2,19).every(m=>m.group==='foot' && !m.mirrorZ));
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
    for (const [i,j] of [[127,128],[19,40],[0,21]]) {
      const wrong=view.slice();
      [wrong[i],wrong[j]]=[wrong[j],wrong[i]];
      assert.throws(()=>motion(drive,wrong),/right-roles/);
    }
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
      for (const i of [127,128,19,0]) {
        const hit=a.seek(time), m=view[i].matrix;
        m.copy(m.clone());
        assert.throws(()=>a.verify(hit),new RegExp('late-write-'+i));
      }
    }
    assert.equal((await data.capture()).sha256,data.initial.sha256);
    assert.equal((await snapshotScene(scene)).sha256,data.initial.sha256);
  });
