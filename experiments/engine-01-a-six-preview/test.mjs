import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {spawnSync} from 'node:child_process';
import {resolve} from 'node:path';
import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import {queries} from '../engine-01-a-left-preview/chain-view.mjs';
import {profileSha,header,end} from './format.mjs';
import {checkProfile,projectProfile,motion,slots,target,hashes} from './six.mjs';
import {openDemo,openRecording,context,indices} from './comparison.mjs';
import {audit} from './audit.mjs';
import {controls} from './controls.mjs';

const before=Object.freeze([107,127,128,40,21]);
const times=drive=>queries(drive.frames);
const equal=(a,b)=>a.elements.every((x,j)=>Object.is(x,b.elements[j]));
const opts={skip:process.env.SIX_PROFILE?false:'set SIX_PROFILE for private source projection'};

test('two actual Three scenes, every time, retained five and all context',async t=>{
  const p=await openDemo();
  t.after(()=>p.dispose());
  assert.deepEqual(slots,[...before,22]);
  assert.equal(context.length,154);
  assert.ok(p.supports.length===34 && p.supports.every(i=>context.includes(i)));
  assert.ok(p.left[21].geometry!==p.left[22].geometry && p.right[22].name==='shank-l');
  const mid=(p.drive.frames[182].t+p.drive.frames[183].t)/2;
  p.seek(mid);
  const result=await audit(p);
  assert.equal(p.pose.time,mid);
  assert.equal(result.seek2BKeys,0);
  assert.deepEqual(result.groups.map(g=>[g.times,g.left,g.right,g.calculated,g.recorded,g.feet]),[
    [571,91360,91360,3426,87934,19414],[570,91200,91200,3420,87780,19380],
    [8,1280,1280,48,1232,272]]);
  assert.equal(result.priorKeys,p.drive.priorKeys);
  assert.equal(result.priorSamples,p.drive.priorSamples);
  assert.ok(result.groups.every(g=>g.maxAbs<1e-8));
  const left=p.left.map(m=>m.material), initial=p.right.map(m=>m.matrixWorld.clone());
  for (const value of [true,false,true]) {
    p.highlight(value);
    assert.ok(p.verify(p.pose));
    assert.ok(indices.every(i=>left[i]===p.left[i].material && p.left[i].geometry===p.right[i].geometry &&
      (p.right[i].material!==left[i])===(value&&slots.includes(i)) && equal(initial[i],p.right[i].matrixWorld)));
  }
  assert.notEqual(p.right[21].material.color.getHex(),p.right[22].material.color.getHex());
  const hit=p.seek(2);
  for (const s of [4.5,2.5,2.25,0,mid,2.499999,2.500001,1.999999,mid,2]) {
    const pose=p.seek(s);
    assert.equal(pose.time,s);
    assert.equal(pose.held,s>=2 && s<=2.5);
    if (pose.held) assert.ok(pose.index===285 && pose.u===0);
    if (s===2.500001) assert.ok(pose.index===285 && pose.u>0);
  }
  assert.throws(()=>p.verify(hit),/stale-time/);
  for (const bad of [-1,4.51,NaN]) assert.throws(()=>p.seek(bad),/time-range/);
});

test('only computed 21 moves 22, even when the recording stays unchanged',async t=>{
  const out=await controls();
  assert.equal(out.count,1149);
  assert.ok(out.maxShiftErrorMm<1e-9 && out.minStaleMm>9.999999);
  assert.ok(out.equalReplay==='child-write' && out.staleReplay==='child-write' &&
    out.late21==='parent-write' && out.mismatch==='comparison');
  assert.equal(out.seek2BKeys,0);
  t.diagnostic(JSON.stringify(out));
});

test('refuse replay, same-value writes, late parent edits and swapped roles',async t=>{
  const p=await openDemo();
  t.after(()=>p.dispose());
  const copies=new Set();
  p.right.forEach((m,i)=>{
    const original=m.matrix.copy;
    m.matrix.copy=function(input) {
      if (input===p.left[i].matrix) copies.add(i);
      if (i===22) assert.ok(input!==p.right[21].matrix && input!==p.left[22].matrix);
      return original.call(this,input);
    };
  });
  p.seek(1.3);
  assert.deepEqual([...copies],context);
  const baseline=p.right.map(o=>o.matrix.clone()), advance=p.data.playback.seek;
  p.data.playback.seek=t=>{
    const hit=advance(t);
    for (const o of p.left) o.matrix.elements[12]+=.01;
    return hit;
  };
  p.seek(1.3);
  assert.ok(slots.every(i=>equal(baseline[i],p.right[i].matrix)));
  assert.ok(context.every(i=>!equal(baseline[i],p.right[i].matrix) && p.left[i].matrix.equals(p.right[i].matrix)));
  p.data.playback.seek=advance;
  for (const time of [0,2,2.25,2.5,3.123,4.5]) {
    const hit=p.seek(time);
    // Force bit identity in the working demo consumer. The input rows remain frozen.
    p.left[22].matrix.copy(p.right[22].matrix);
    p.data.scene.updateMatrixWorld(true);
    T.Matrix4.prototype.copy.call(p.right[22].matrix,p.left[22].matrix);
    p.scene.updateMatrixWorld(true);
    assert.ok(equal(p.left[22].matrix,p.right[22].matrix));
    assert.throws(()=>p.verify(hit),/child-write/);
    const hit2=p.seek(time);
    p.right[21].matrix.elements[12]+=.01;
    p.scene.updateMatrixWorld(true);
    assert.throws(()=>p.verify(hit2),/parent-write/);
  }
  const hit=p.seek(2.25);
  const c=p.scene.children;
  [c[21],c[22]]=[c[22],c[21]];
  assert.throws(()=>p.verify(hit),/scene-binding/);
});

test('no profile, foreign session, stale 5/160 file or extra pose input',async t=>{
  const demo=await openDemo();
  t.after(()=>demo.dispose());
  let reads=0;
  for (const bad of [null,demo.drive,{...target,kind:'seek2',sha:profileSha}]) {
    await assert.rejects(openRecording(bad,()=>{reads++;}),/six-profile-required/);
  }
  await assert.rejects(openDemo({}),/demo-only/);
  await assert.rejects(projectProfile(new Uint8Array(212667)),/profile-size/);
  assert.equal(reads,0);
});

test('private six.profile on the actual view writer before any B read',opts,async()=>{
  const raw=readFileSync(process.env.SIX_PROFILE);
  const drive=await projectProfile(raw);
  checkProfile(drive);
  assert.equal(drive.sha,profileSha);
  assert.throws(()=>checkProfile({...drive}),/six-profile-required/);
  assert.ok(drive.frames.every(k=>Object.isFrozen(k) && Object.isFrozen(k.matrices) &&
    k.matrices[4]!==k.matrices[5] && k.matrices.every(Object.isFrozen)));
  const views=indices.map(i=>{
    const m=new T.Object3D();
    m.name=i===21?'tibia-l':i===22?'fibula-l':'';
    m.matrixAutoUpdate=false;
    return m;
  });
  const bad=views.slice();
  [bad[21],bad[22]]=[bad[22],bad[21]];
  assert.throws(()=>motion(drive,bad),/view-roles/);
  const stream=motion(drive,views), schedule=times(drive), measured=Array(1149);
  for (let i=0;i<schedule.length;i++) {
    const q=(i*137+19)%1149, hit=stream.seek(schedule[q]);
    stream.verify(hit);
    measured[q]=slots.map(n=>views[n].matrix.toArray());
  }
  assert.deepEqual(await hashes(measured),target);
  let reads=0;
  for (const index of [0,header.length-1,header.length,80000,end-1,end,raw.length-1]) {
    const bad=Buffer.from(raw);
    bad[index]^=1;
    await assert.rejects(projectProfile(bad),/profile-identity/);
  }
  await assert.rejects(openRecording({...drive},()=>{reads++;}),/six-profile-required/);
  assert.equal(reads,0);
  await assert.rejects(openRecording(drive,()=>{reads++;return new Uint8Array(10);}),/archive-size/);
  assert.equal(reads,1);
});

test('Node CLI preflight and explicit refusal without a target',opts,()=>{
  const run=args=>spawnSync(process.execPath,['check.mjs',...args],{cwd:import.meta.dirname,encoding:'utf8'});
  const args=['--drive',resolve(process.env.SIX_PROFILE)];
  const first=run(args);
  assert.equal(first.status,0);
  const seal=JSON.parse(first.stdout);
  assert.ok(seal.stage==='forecast-frozen' && seal.seek2BKeys===0 && seal.keys===target.keys &&
    seal.calculatedKeys===3426 && seal.worldSamples===3468);
  const rejected=run([...args,'--seek2','no-such-target']);
  assert.equal(rejected.status,1);
  assert.equal(rejected.stdout,'');
  const [before,after]=rejected.stderr.trim().split('\n').map(s=>JSON.parse(s));
  assert.deepEqual(before,seal);
  assert.deepEqual(after,{blocked:true,verdict:null,reason:'file-or-size'});
});
