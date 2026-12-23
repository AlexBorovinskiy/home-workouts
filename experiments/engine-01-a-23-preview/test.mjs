import {test} from 'node:test';
import assert from 'node:assert/strict';
import {inflateRawSync} from 'node:zlib';
import {readFileSync,writeFileSync,mkdtempSync,rmSync} from 'node:fs';
import {join,resolve} from 'node:path';
import {tmpdir} from 'node:os';
import {spawnSync} from 'node:child_process';
import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import {openArchive} from '../engine-01-a-offline-player/archive.mjs';
import {importReplay} from '../engine-01-a-offline-player/importer.mjs';
import {queries} from '../engine-01-a-left-preview/chain-view.mjs';
import {git} from '../engine-01-a-left-hip/input.mjs';
import {robot} from '../engine-01-a-left-preview/robot.mjs';
import {demoDrive as six} from '../engine-01-a-six-preview/six.mjs';
import * as nine from '../engine-01-a-nine-preview/nine.mjs';
import {openDemo as previous} from '../engine-01-a-nine-preview/comparison.mjs';
import {observe} from '../engine-01-a-nine-preview/floor.mjs';
import {roles,followers,checkBuffers,checkRayOrder,tableHash} from './roles.mjs';
import {slots,motion,projectProfile,checkProfile,demoDrive,hashes} from './distal.mjs';
import {openDemo,openRecording,indices,context,realBindings} from './scenes.mjs';
import {audit} from './audit.mjs';
import {controls} from './controls.mjs';

const same=(a,b)=>a.elements.every((x,j)=>Object.is(x,b.elements[j]));
const {NINE_PROFILE,LOWER,CHECK_C05}=process.env;
const real={skip:NINE_PROFILE && LOWER?false:'set NINE_PROFILE and LOWER'};

test('full sweep and a different material for one ID, without moving or tinting the recording',async t=>{
  const p=await openDemo();
  t.after(()=>p.dispose());
  assert.deepEqual(slots,[...nine.slots,...Array.from({length:14},(_,j)=>26+j)]);
  assert.equal(context.length,137);
  assert.equal(p.entries.length,15);
  assert.equal(p.supports.filter(i=>context.includes(i)).length,17);
  p.seek(2.500001);
  const a=await audit(p);
  assert.equal(p.pose.time,2.500001);
  assert.deepEqual([a.seek2BKeys,a.intermediateFK,a.registeredFK,a.contactPhysics],[0,0,0,false]);
  assert.deepEqual([a.orders,a.seeks,a.heldCount,a.floorSamples],[3,3447,6,1149]);
  assert.deepEqual(a.groups.map(g=>[g.times,g.left,g.right,g.calculated,g.recorded,g.previous,g.added]),[
    [571,91360,91360,13133,78227,5139,7994],
    [570,91200,91200,13110,78090,5130,7980],
    [8,1280,1280,184,1096,72,112]]);
  const poses=p.right.map(m=>m.matrix.clone()), materials=p.left.map(o=>o.material);
  for (const r of p.entries) {
    p.inspect(r.slot);
    assert.equal(r.id,p.right[r.slot].name);
    assert.equal(r.ray,r.slot<30?null:1+(r.slot-30)%5);
    for (const on of [false,true]) {
      p.highlight(on);
      p.verify(p.pose);
      assert.ok(indices.every(i=>same(poses[i],p.right[i].matrix) && p.left[i].material===materials[i] &&
        (p.right[i].material!==materials[i])===(on&&slots.includes(i))));
      assert.deepEqual(indices.filter(i=>p.right[i].material.isMeshBasicMaterial),on?[r.slot]:[]);
    }
  }
  p.inspect(null);
  assert.throws(()=>p.inspect(24),/inspection-slot/);
  assert.throws(()=>p.inspect(40),/inspection-slot/);
});

test('all prior nine and 137 unaffected robot objects by identity at all 1149 times',async t=>{
  const p=await openDemo(), old=await previous();
  t.after(()=>{p.dispose();old.dispose();});
  const index=new Map(old.left.map((o,i)=>[o.name,i]));
  const stable=[...nine.slots,...context].map(i=>[i,index.get(p.left[i].name)]);
  assert.equal(new Set(stable.map(s=>s[1])).size,146);
  for (const [i,j] of stable) {
    const {slot,...fresh}=p.data.initial.records[i], {slot:prior,...before}=old.data.initial.records[j];
    assert.deepEqual(fresh,before);
    if (nine.slots.includes(i)) assert.equal(slot,prior);
  }
  assert.equal(p.drive.nineKeys,old.drive.keys);
  assert.equal(p.drive.nineSamples,old.drive.samples);
  for (const time of queries(p.drive.frames)) {
    assert.deepEqual(p.seek(time),old.seek(time));
    for (const [i,j] of stable) {
      assert.ok(same(p.right[i].matrixWorld,old.right[j].matrixWorld));
      assert.ok(same(p.left[i].matrixWorld,old.left[j].matrixWorld));
    }
  }
});

test('all left ray swaps preserve aggregate floor, fixed heel cannot certify the block',async()=>{
  const a=await controls();
  assert.equal(a.sameFloorSwaps,20);
  assert.equal(a.equalWrites,70);
  assert.equal(a.fixedHeelMm.heel,0);
  assert.ok(a.fixedHeelMm.distal>0 && a.fixedHeelMm.representative>0);
  assert.equal(a.comparisons,16086);
  assert.ok(a.maxShiftErrorMm<1e-9 && a.late25Rejected && a.staleEventRejected);
});

test('right 26–39 consume only live computed 25, even if all 160 left poses are perturbed',async t=>{
  const p=await openDemo();
  t.after(()=>p.dispose());
  const calls=new Set();
  for (const [i,o] of p.right.entries()) {
    const copy=o.matrix.copy;
    o.matrix.copy=function(src){
      if (src===p.left[i].matrix) calls.add(i);
      if (i>=26 && i<=39) assert.equal(src,p.right[25].matrix);
      return copy.call(this,src);
    };
  }
  const prior=p.data.playback.seek;
  p.data.playback.seek=t=>{
    const hit=prior(t);
    for (const mesh of p.left) mesh.matrix.elements[12]+=.01;
    return hit;
  };
  for (const time of [2.25,1.1,4.5,2.500001,0]) {
    p.seek(time);
    assert.ok(slots.every(i=>!same(p.left[i].matrix,p.right[i].matrix)));
    assert.ok(context.every(i=>same(p.left[i].matrix,p.right[i].matrix)));
    assert.ok(followers.every(r=>same(p.right[r.slot].matrix,p.right[25].matrix)));
  }
  assert.deepEqual([...calls],context);
});

const views=(names={})=>indices.map(i=>({name:names[i],matrix:new T.Matrix4()}));

test('variable source-only perturbation of 25 with the prior eight inputs fixed, including nonmonotone seeks',async()=>{
  // Synthetic local commands only. All rotations and offsets in this test are
  // arbitrary. No target, frame zero estimate or change to the real path.
  const upstream=await six((await robot()).drive);
  const create=async shifted=>{
    const rows=Object.freeze(upstream.frames.map(f=>{
      const u=f.pelvisDropMm/422;
      const A=new T.Matrix4().makeRotationX(.3*u);
      const B=new T.Matrix4().makeRotationZ(-.23*u);
      const C=new T.Matrix4().makeRotationY(.51*u).setPosition(.02,shifted ? .01*u : 0,.01);
      return Object.freeze([A,B,C].map(m=>Object.freeze(m.toArray())));
    }));
    const d=await demoDrive(await nine.demoDrive(upstream,rows));
    const out=views({21:'shin-l',22:'shank-l',23:'boot-l',24:'heel-l',25:'toe-l'});
    return {out,driver:motion(d,out)};
  };
  const a=await create(false), b=await create(true), times=queries(upstream.frames);
  let changed=0;
  for (let j=0;j<times.length;j++) {
    const t=times[(173*j+31)%1149], A=a.driver.seek(t), B=b.driver.seek(t);
    assert.deepEqual(A,B);
    for (const i of nine.slots.slice(0,8)) assert.ok(same(a.out[i].matrix,b.out[i].matrix));
    if (!same(a.out[25].matrix,b.out[25].matrix)) changed++;
    for (const {slot:i} of followers) {
      assert.ok(same(b.out[i].matrix,b.out[25].matrix));
      assert.ok(same(a.out[i].matrix,a.out[25].matrix));
    }
  }
  assert.equal(changed,1147);
  const held=b.driver.seek(2.25);
  b.driver.seek(2.5);
  assert.throws(()=>b.driver.verify(held),/distal-event/);
});

test('the recording reader is unreachable without a real sealed 23-object driver',async t=>{
  const p=await openDemo();
  t.after(()=>p.dispose());
  let reads=0;
  for (const d of [undefined,p.drive,{...p.drive,kind:'seek2',binding:tableHash}])
    await assert.rejects(openRecording(d,()=>{reads++;}),/distal-profile-required/);
  assert.equal(reads,0);
  assert.throws(()=>motion({...p.drive},p.right),/distal-view-source/);
  assert.throws(()=>motion(p.drive,p.right,{}),/one-time|distal-view-source/);
  await assert.rejects(projectProfile(new Uint8Array(213463)),/profile-size/);
});

test('real c05 geometry, real lower profile and 20 ray permutations with identical placements',
  {skip:CHECK_C05==='1'&&NINE_PROFILE?false:'set CHECK_C05=1 and NINE_PROFILE for the local objects'},async t=>{
    const bytes=readFileSync(NINE_PROFILE);
    const d=await projectProfile(bytes);
    checkProfile(d);
    const old=await nine.projectProfile(bytes);
    assert.throws(()=>checkProfile(old),/distal-profile-required/);
    assert.throws(()=>checkProfile({...d}),/distal-profile-required/);
    assert.ok(d.binding===tableHash && d.nineKeys===old.keys && d.nineSamples===old.samples);
    assert.throws(()=>{d.frames[285].matrices[22][13]=0;},TypeError);

    // Only the c05 shell supplies geometry and names. The importer validates the archive.
    // No c05 clock or pose enters the forecast or the comparison here.
    const input=await openArchive(git('bdb796e4981658004197f34541ecdd5084b69aea',50581610),
      'c05',inflateRawSync);
    const data=await importReplay(T,input);
    const scene=new T.Scene(), objects=data.objects.map(m=>{
      const copy=new T.Mesh(m.geometry,m.material);
      copy.name=m.name;
      copy.matrixAutoUpdate=false;
      scene.add(copy);
      return copy;
    });
    t.after(()=>{scene.clear();data.dispose();});
    const check=await realBindings(input,data);
    const ready=views=>check(views,scene);
    ready(objects);
    assert.equal(roles.reduce((sum,r)=>sum+r.vertices,0),372156);
    assert.equal(new Set(roles.map(r=>r.hash)).size,15);
    for (const r of roles) {
      assert.equal(objects[r.slot].name,r.id);
      for (const mismatch of [{mirrorZ:false},{id:r.geometry+'-r'},{geometry:'forefoot'},{group:'lower'}]) {
        const meshes=input.meshes.slice();
        meshes[r.slot]={...meshes[r.slot],...mismatch};
        await assert.rejects(checkBuffers({...input,meshes},data),new RegExp('distal-buffer-'+r.slot+'$'));
      }
    }
    const wrong=objects.slice();
    [wrong[30],wrong[31]]=[wrong[31],wrong[30]];
    assert.throws(()=>motion(d,wrong),/distal-id/);
    const alias=objects.slice();
    alias[26]={name:objects[26].name,matrix:objects[25].matrix};
    assert.throws(()=>motion(d,alias),/distal-view-source/);
    const driver=motion(d,objects);
    const former=views(data.objects.map(m=>m.name)), prior=nine.motion(old,former);
    const measured=queries(d.frames).map(t=>{
      const hit=driver.seek(t), oldHit=prior.seek(t);
      driver.verify(hit);
      assert.deepEqual(hit,oldHit);
      scene.updateMatrixWorld(true);
      ready(objects);
      for (const i of nine.slots) assert.ok(same(objects[i].matrix,former[i].matrix));
      for (const r of followers) assert.ok(same(objects[r.slot].matrixWorld,objects[25].matrixWorld));
      return slots.map(n=>objects[n].matrixWorld.toArray());
    });
    for (const [k,v] of Object.entries(await hashes(measured))) assert.equal(d[k],v);

    // Give each pair the identical computed 25 at the same held time. Swap
    // geometry alone on detached working views. Check IDs and ray order
    // independently from the unchanged aggregate. Never touch source meshes.
    driver.seek(2.25);
    scene.updateMatrixWorld(true);
    const fixed=objects.map(o=>({geometry:o.geometry,matrixWorld:o.matrixWorld.clone()}));
    const floor=()=>observe({left:fixed,right:objects,distal:roles.map(r=>r.slot),data})();
    const zeros={heel:0,representative:0,distal:0};
    const consumer={kind:data.kind,scene,objects};
    const checked=await checkBuffers(input,consumer);
    let swaps=0;
    for (const start of [30,35]) for (let i=start;i<start+5;i++) for (let j=i+1;j<start+5;j++) {
      const swap=()=>{[objects[i].geometry,objects[j].geometry]=[objects[j].geometry,objects[i].geometry];};
      assert.ok(same(objects[i].matrixWorld,objects[j].matrixWorld));
      swap();
      try {
        assert.deepEqual(floor(),zeros);
        assert.throws(()=>ready(objects),/distal-binding/);
        await assert.rejects(checkBuffers(input,consumer),/distal-buffer/);
        assert.throws(()=>checkRayOrder(objects),/distal-order/);
        swaps++;
      } finally {swap();}
      checked(objects);
    }
    assert.equal(swaps,20);
    // Same name, vertex count, reflection and bounding box; a changed
    // Float32 slice must fail even if no arrays have been interchanged.
    const mesh=objects[32], original=mesh.geometry, clone=original.clone();
    mesh.geometry=clone;
    try {
      const p=clone.getAttribute('position');
      const raw=new Uint8Array(p.array.buffer,p.array.byteOffset,p.array.byteLength);
      raw[0]^=1;
      await assert.rejects(checkBuffers(input,consumer),/distal-buffer-32/);
    } finally {mesh.geometry=original;clone.dispose();}
    assert.deepEqual(floor(),zeros);
    // Counterfactual, detached consumers only. Shift the visual block in
    // isolation at a held time and check the heel did not move.
    const moving=fixed.map(o=>({...o,matrixWorld:o.matrixWorld.clone()}));
    for (const r of roles) moving[r.slot].matrixWorld.elements[13]+=.01;
    const delta=observe({left:fixed,right:moving,distal:roles.map(r=>r.slot),data})();
    assert.ok(delta.heel===0 && delta.distal>0 && delta.representative>0);
    ready(objects);
    assert.equal((await data.capture()).sha256,data.initial.sha256);
  });

test('unchanged raw lower, 15 explicit routes checked before B, target inaccessible on failure',real,()=>{
  const tmp=mkdtempSync(join(tmpdir(),'source-'));
  try {
    const file=resolve(NINE_PROFILE), lower=resolve(LOWER), missing=join(tmp,'missing.zip');
    const run=(...args)=>spawnSync(process.execPath,['check.mjs',...args],{
      cwd:import.meta.dirname,encoding:'utf8'});
    const drive=['--drive',file], source=['--lower',lower], archive=['--seek2',missing];
    const ok=run(...drive,...source);
    assert.equal(ok.status,0);
    const seal=JSON.parse(ok.stdout);
    assert.deepEqual([seal.stage,seal.binding,seal.seek2BKeys,seal.sharedViews,seal.representative,
      seal.receipt.localCommands,seal.receipt.sourceSlots,seal.receipt.checkedPlacements],
      ['forecast-frozen',tableHash,0,14,25,1713,15,8565]);
    assert.ok(seal.receipt.maxAbs<1e-8);
    const reject=(p,code)=>{
      assert.equal(p.status,1);
      assert.equal(p.stdout,'');
      const lines=p.stderr.trim().split('\n').map(r=>JSON.parse(r));
      assert.deepEqual(lines.pop(),{blocked:true,reason:code,verdict:null});
      return lines;
    };
    const altered=path=>{
      const bytes=readFileSync(path);
      bytes[bytes.length-1]^=1;
      const result=join(tmp,path===file?'drive':'lower');
      writeFileSync(result,bytes,{flag:'wx',mode:0o600});
      return result;
    };
    assert.deepEqual(reject(run(...drive,...archive),'arguments'),[]);
    assert.deepEqual(reject(run(...drive,'--lower',altered(lower),...archive),'lower-identity'),[]);
    assert.deepEqual(reject(run('--drive',altered(file),...source,...archive),'profile-identity'),[]);
    assert.deepEqual(reject(run(...drive,...source,...archive),'file-or-size'),[seal]);
  } finally {rmSync(tmp,{recursive:true,force:true});}
});
