import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {slots} from './chain-view.mjs';
import {projectProfile,checkProfile,pins,size} from './profile.mjs';
import {openDemo,openRecording,context} from './comparison.mjs';
import {audit} from './audit.mjs';

test('missing, forged and damaged profiles never reach the archive callback',async()=>{
  let calls=0;
  const read=()=>{calls++;};
  for (const bad of [null,{...pins},Object.freeze({kind:'seek2',sha:pins.drive})]) {
    await assert.rejects(openRecording(bad,read),/profile-required/);
  }
  await assert.rejects(projectProfile(new Uint8Array(16)),/profile-size/);
  await assert.rejects(projectProfile(new Uint8Array(size)),/profile-identity/);
  await assert.rejects(openDemo({}),/demo-only/);
  assert.equal(calls,0);
});

test('two complete live synthetic scenes and a single time',async t=>{
  const p=await openDemo();
  t.after(()=>p.dispose());
  assert.equal(p.left.length,160);
  assert.equal(p.right.length,160);
  assert.equal(context.length,155);
  assert.equal(p.supports.length,34);
  assert.throws(()=>checkProfile(p.drive),/profile-required/);
  const frames=p.data.frames;
  const middle=(frames[233].t+frames[234].t)/2;
  p.seek(middle);
  const result=await audit(p);
  assert.equal(p.pose.time,middle);
  assert.deepEqual(result.groups.map(g=>[g.times,g.left,g.right,g.calculated,g.recorded,g.feet]),[
    [571,91360,91360,2855,88505,19414],[570,91200,91200,2850,88350,19380],
    [8,1280,1280,40,1240,272]]);
  assert.equal(result.seek2BKeys,0);
  assert.ok(result.groups.every(g=>g.maxAbs<1e-8));
  for (const k of [0,1,107,571,1148]) {
    const n=(k*173+31)%571;
    p.seek(frames[n].t);
    assert.ok(p.left.every((m,i)=>m.matrix.equals(m.matrixWorld) &&
      m.matrix.elements.every((v,j)=>v===frames[n].matrices[i][j])));
  }
  for (const time of [4.5,middle,2.5,2.499999,0,2,2.137,2.500001,1.999999,middle]) {
    const hit=p.seek(time);
    assert.equal(hit.held,time>=2 && time<=2.5);
    assert.equal(hit.time,time);
    if (hit.held) assert.ok(hit.index===285 && hit.u===0);
    if (time===2.500001) assert.ok(hit.u===(time-2.5)/(frames[286].t-2.5));
    if (time===middle) assert.ok(hit.u>0 && hit.u<1);
    assert.ok(p.verify(hit));
  }
  assert.ok(Object.isFrozen(frames[20].matrices[40]) && Object.isFrozen(p.drive.frames[20].matrices[40]));
  for (const bad of [-1,NaN,4.50001]) assert.throws(()=>p.seek(bad),/time-range/);
  const old=p.seek(1);
  p.seek(1);
  assert.throws(()=>p.verify(old),/stale-time/);
});

test('highlight has no motion edge, even when 127/128 coincide',async t=>{
  const p=await openDemo();
  t.after(()=>p.dispose());
  const hit=p.seek(2.25);
  const original=p.left.map(o=>o.material), values=p.right.map(o=>o.matrixWorld.clone());
  for (const on of [true,false,true]) {
    p.highlight(on);
    assert.ok(p.verify(hit));
    assert.ok(p.left.every((o,i)=>o.material===original[i] && p.right[i].geometry===o.geometry &&
      p.right[i].matrixWorld.equals(values[i]) && (o.material!==p.right[i].material)===(on && slots.includes(i))));
  }
  assert.ok(p.right[127].matrix.equals(p.right[128].matrix));
  const c=p.scene.children;
  [c[127],c[128]]=[c[128],c[127]];
  assert.throws(()=>p.verify(hit),/scene-binding/);
});

test('no copy from recording for calculated meshes, unchanged foot context, no stale result',async t=>{
  const p=await openDemo();
  t.after(()=>p.dispose());
  // Count accidental direct replay copies even if their coefficients would be equal.
  const copies=new Set();
  p.right.forEach((o,i)=>{
    const original=o.matrix.copy;
    o.matrix.copy=function(m){if (m===p.left[i].matrix) copies.add(i); return original.call(this,m);};
  });
  p.seek(1.023);
  assert.deepEqual([...copies],context);
  // Perturb only the demo recording consumer after sampling. The five right
  // poses remain independent, while the context must follow this exact seek.
  const sample=p.data.playback.seek;
  const baseline=p.right.map(o=>o.matrix.clone());
  p.data.playback.seek=t=>{
    const hit=sample(t);
    for (const o of p.left) o.matrix.elements[12]+=.01;
    return hit;
  };
  p.seek(1.023);
  assert.ok(slots.every(i=>p.right[i].matrix.equals(baseline[i]) &&
    !p.right[i].matrix.equals(p.left[i].matrix)));
  assert.ok(context.every(i=>p.right[i].matrix.equals(p.left[i].matrix) &&
    !p.right[i].matrix.equals(baseline[i])));
  p.data.playback.seek=sample;
  for (const i of slots) {
    const hit=p.seek(2.07);
    p.right[i].matrix.elements[12]+=.01;
    p.scene.updateMatrixWorld(true);
    assert.throws(()=>p.verify(hit),/drive-change/);
  }
  const hit=p.seek(2.25);
  p.right[p.supports.at(-1)].matrix.elements[13]+=.01;
  p.scene.updateMatrixWorld(true);
  assert.throws(()=>p.verify(hit),/context-change/);
  p.seek(4.5);
  assert.ok(p.verify(p.pose));
});

test('private projection, exact preflight and independent byte mutations',
  {skip:process.env.LEFT_PROFILE?false:'set LEFT_PROFILE to the prepared projection'},async()=>{
    const b=readFileSync(process.env.LEFT_PROFILE);
    const p=await projectProfile(b);
    checkProfile(p);
    assert.equal(p.keys,pins.keys);
    assert.equal(p.samples,pins.samples);
    assert.ok(p.frames.every(k=>Object.isFrozen(k) && k.matrices.every(Object.isFrozen)));
    assert.throws(()=>checkProfile({...p}),/profile-required/);
    for (const offset of [0,180,44000,80000,b.length-1]) {
      const bad=b.slice().map((v,i)=>i===offset?v^1:v);
      await assert.rejects(projectProfile(bad),/profile-identity/);
    }
    let read=0;
    await assert.rejects(openRecording(p,()=>{read++;return new Uint8Array(10);}),/archive-size/);
    assert.equal(read,1);
  });
