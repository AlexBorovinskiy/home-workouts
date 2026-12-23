// No B argument. Synthetic scenes, pinned lower, optional public c05 meshes.
import {test} from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,readFileSync,writeFileSync,rmSync} from 'node:fs';
import {execFileSync,spawnSync} from 'node:child_process';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {inflateRawSync} from 'node:zlib';
import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import {openArchive} from '../engine-01-a-offline-player/archive.mjs';
import {snapshotScene,importReplay} from '../engine-01-a-offline-player/importer.mjs';
import {queries} from '../engine-01-a-left-preview/chain-view.mjs';
import {realBindings} from '../engine-01-a-23-preview/scenes.mjs';
import {openDemo as oldDemo,rightGeometry} from '../engine-01-a-26-preview/assembly.mjs';
import * as prior from '../engine-01-a-26-preview/proximal.mjs';
import {proof,header,offset,start,profileSha,size} from './legs-format.mjs';
import {added,channels,checkRoles,routes,rightBindings,rightDistal} from './leg-roles.mjs';
import {slots,hashes,projectProfile,checkProfile,motion} from './legs.mjs';
import {openDemo,openRecording,context,faultDemo} from './leg-view.mjs';
import {controls} from './leg-controls.mjs';
import {audit,orders,observers} from './leg-audit.mjs';

const {PREV,ATLAS,LOWER,CHECK_C05}=process.env;
const source={skip:!PREV||!ATLAS||!LOWER?'set PREV, ATLAS, LOWER':false};
const same=(a,b)=>a.elements.every((v,k)=>Object.is(v,b.elements[k]));
const swap=(a,b,key)=>{[a[key],b[key]]=[b[key],a[key]];};
const meshDigest='551460469aca1265cd43e685ffcbd38c97522ae00744d65bd4ff5b318ac75542';

test('right producer routes, unreflected separate instances, no guessed bank entries',async()=>{
  assert.equal(await checkRoles(),proof.table);
  assert.deepEqual(added.map(r=>r.parent),[0,0,2,3,...Array(14).fill(4),19]);
  assert.deepEqual(slots,[...prior.slots,...added.map(r=>r.slot)]);
  assert.equal(context.length,115);
  assert.deepEqual([...slots,...context].sort((a,b)=>a-b),Array.from({length:160},(_,i)=>i));
  const bank=Object.fromEntries(channels.map(k=>[k,true]));
  routes(bank);
  for (const key of channels) {
    const test={...bank};
    delete test[key];
    assert.throws(()=>routes(test),/right-channels/);
  }
  for (const r of added) {
    assert.ok(r.side==='R' && !r.mirrorZ && r.id===r.geometry+'-r');
    if (r.channel==='forefoot') assert.throws(()=>routes({...bank,[r.geometry]:true}),/right-channels/);
  }
});

test('live scenes, prior by ID, world sampling, replay guards and isolated highlights',async t=>{
  const p=await openDemo(), old=await oldDemo();
  t.after(()=>{p.dispose();old.dispose();});
  let reads=0;
  for (const fake of [null,p.drive,old.drive,{...p.drive,kind:'seek2',sha:profileSha}])
    await assert.rejects(openRecording(fake,()=>{reads++;}),/verified-profile-required/);
  assert.equal(reads,0);
  const map=new Map(old.left.map((o,i)=>[o.name,i]));
  const unchanged=[...context,...prior.slots];
  for (const i of unchanged) {
    const j=map.get(p.left[i].name);
    assert.ok(j!==undefined && p.data.initial.records[i].positionHash===old.data.initial.records[j].positionHash);
  }
  for (const time of queries(p.drive.frames)) {
    const a=p.seek(time),b=old.seek(time);
    assert.deepEqual(a,b);
    for (const i of unchanged) {
      const j=map.get(p.left[i].name);
      assert.ok(same(p.left[i].matrixWorld,old.left[j].matrixWorld) &&
        same(p.right[i].matrixWorld,old.right[j].matrixWorld),'previous-'+i);
    }
  }
  p.seek(2.25);
  const r=await audit(p);
  assert.equal(p.pose.time,2.25);
  assert.deepEqual([r.orders,r.seeks,r.heldCount,r.floorSamples,r.seek2BKeys,r.intermediateFK],
    [3,3447,6,1149,0,0]);
  assert.deepEqual(r.groups.map(g=>[g.times,g.left,g.right,g.previous,g.added,g.recorded]),
    [[571,91360,91360,14846,10849,65665],[570,91200,91200,14820,10830,65550],[8,1280,1280,208,152,920]]);
  for (const side of ['L','R'])
    assert.deepEqual(Object.keys(r.maxMinYDeltaMm[side]),['heel','representative','distal']);
  const before=p.right.map(o=>o.matrixWorld.clone()), original=p.left.map(o=>o.material);
  for (const slot of [...p.selectable,null]) for (const on of [false,true]) {
    p.inspect(slot);
    p.highlight(on);
    p.verify(p.pose);
    assert.ok(p.left.every((o,i)=>o.material===original[i] && same(p.right[i].matrixWorld,before[i]) &&
      (o.material!==p.right[i].material)===(on && slots.includes(i))));
    assert.deepEqual(p.selectable.filter(i=>p.right[i].material.isMeshBasicMaterial),on && slot!==null?[slot]:[]);
  }
  assert.throws(()=>p.inspect(3),/inspection-slot/);
  p.scene.position.x=.01;
  p.scene.updateMatrixWorld(true);
  assert.throws(()=>p.verify(p.pose),/canonical-world/);
  p.scene.position.x=0;
  p.scene.updateMatrixWorld(true);
  p.verify(p.pose);
  // Replacing each new pose with matching playback must still fail.
  for (const {slot} of added) {
    const hit=p.seek(2.25);
    p.right[slot].matrix.copy(p.left[slot].matrix);
    p.scene.updateMatrixWorld(true);
    assert.throws(()=>p.verify(hit),new RegExp('late-write-'+slot+'$'));
  }
  for (const [i,j] of [[1,0],[2,3],[4,5],[9,10],[14,15],[20,41]]) {
    const hit=p.seek(2.25),a=p.right[i],b=p.right[j];
    for (const key of ['geometry','name','matrix']) {
      swap(a,b,key);
      assert.throws(()=>p.verify(hit),/scene-binding|view-/);
      swap(a,b,key);
      p.verify(hit);
    }
  }
});

test('isolated parent transfers, four floor witnesses and conflicting writers',async()=>{
  const r=await controls();
  assert.deepEqual([r.equal,r.shifts.checks,r.floor,r.faults.length],[147,571*5*19,12,3]);
  assert.ok(r.faults.every(f=>f.end<1e-8 && f.inside>1e-8));
});

test('same endpoints cannot mask a sign, a frozen translation or lost radial motion',async()=>{
  for (const v of ['wrong-side','fixed-transfer','fixed-radius']) {
    const p=await faultDemo(v);
    try {await assert.rejects(audit(p),/comparison/);}
    finally {p.dispose();}
  }
});

function prepare(t) {
  const root=mkdtempSync(join(tmpdir(),'bilateral-'));
  t.after(()=>rmSync(root,{recursive:true,force:true}));
  const file=join(root,'new.profile');
  const args=['prepare.mjs','--previous',PREV,'--atlas',ATLAS,'--lower',LOWER,'--out',file];
  const result=JSON.parse(execFileSync(process.execPath,args,{cwd:import.meta.dirname}));
  assert.deepEqual([result.size,result.sha,result.seek2BKeys],[size,profileSha,0]);
  assert.deepEqual(result.variation.map(k=>[k.rotation,k.translation]),[[286,272],[286,286],[286,286],[286,286]]);
  return {root,file,args,bytes:readFileSync(file)};
}
const run=(...args)=>spawnSync(process.execPath,args,{cwd:import.meta.dirname,encoding:'utf8'});

test('real projection, provenance, missing inputs, seals before comparisons',source,async t=>{
  const {root,file,args,bytes}=prepare(t);
  const d=await projectProfile(bytes);
  checkProfile(d);
  assert.ok(bytes.subarray(header.length,offset).equals(readFileSync(PREV)));
  assert.deepEqual([d.oldKeys,d.oldSamples,d.clock],[proof.oldKeys,proof.oldSamples,proof.clock]);
  for (const n of slots) assert.throws(()=>{d.frames[285].matrices[slots.indexOf(n)][12]=0;},TypeError);
  await assert.rejects(projectProfile(readFileSync(PREV)),/profile-size/);
  for (const i of [0,header.length,offset-1,offset,start-1,start,start+128,start+256,start+384,size-1]) {
    const bad=Buffer.from(bytes);
    bad[i]^=1;
    await assert.rejects(projectProfile(bad),/profile-identity/);
  }
  for (const j of [0,1,2,3]) {
    const frozen=Buffer.from(bytes), from=start+128*j+12*8;
    for (let i=1;i<571;i++) bytes.copy(frozen,from+i*512,from,from+24);
    assert.ok(!frozen.equals(bytes) && frozen.subarray(-512).equals(bytes.subarray(-512)));
    await assert.rejects(projectProfile(frozen),/profile-identity/);
  }
  const missing=join(root,'no-target'), fake=join(root,'wrong');
  const reject=(res,code)=>{
    assert.equal(res.status,1);
    assert.equal(res.stdout,'');
    assert.equal(JSON.parse(res.stderr).reason,code);
  };
  const original=readFileSync(ATLAS);
  original[original.length-1]^=1;
  writeFileSync(fake,original);
  const wrong=args.slice();
  wrong[4]=fake;
  wrong[8]=join(root,'other');
  reject(run(...wrong),'atlas-identity');
  assert.equal(run(...args).status,1); // wx, never replace a private projection.
  assert.ok(readFileSync(file).equals(bytes));
  const cli=(...tail)=>run('check.mjs','--drive',file,...tail);
  reject(cli('--lower',missing,'--seek2',missing+'2'),'file-or-size');
  const lower=readFileSync(LOWER);
  lower[lower.length-1]^=1;
  writeFileSync(fake,lower);
  reject(cli('--lower',fake,'--seek2',missing),'lower-identity');
  const good=cli('--lower',LOWER);
  assert.equal(good.status,0);
  const seal=JSON.parse(good.stdout);
  assert.deepEqual([seal.keys,seal.samples,seal.calculatedKeys,seal.worldSamples,seal.seek2BKeys],
    [d.keys,d.samples,25695,26010,0]);
  const compare=cli('--lower',LOWER,'--compare-lower');
  assert.equal(compare.status,0);
  assert.equal(compare.stderr,good.stdout);
  const out=JSON.parse(compare.stdout);
  assert.ok(out.conditioned && !out.independent && out.groups.every(g=>g.maxAbs<1e-8));
  const denied=cli('--lower',LOWER,'--seek2',missing);
  assert.equal(denied.status,1);
  assert.equal(denied.stdout,'');
  const lines=denied.stderr.trim().split('\n').map(s=>JSON.parse(s));
  assert.equal(lines.length,2);
  assert.deepEqual(lines[0],seal);
  assert.equal(lines[1].reason,'file-or-size');
});

test('public c05 geometry with sealed source, 26 unchanged, 115 untouched, both sets of rays',
  {skip:source.skip || (CHECK_C05==='1'?false:'set CHECK_C05=1 with c05 locally')},async t=>{
    const {bytes}=prepare(t);
    const drive=await projectProfile(bytes);
    const previous=await prior.projectProfile(readFileSync(PREV));
    checkProfile(drive);
    // Only after the forecast. Do not feed c05 playback into either view.
    const blob='bdb796e4981658004197f34541ecdd5084b69aea';
    const raw=execFileSync('git',['--no-lazy-fetch','--no-replace-objects','cat-file','blob',blob],
      {cwd:import.meta.dirname,maxBuffer:50581611});
    const input=await openArchive(raw,'c05',inflateRawSync);
    const data=await importReplay(T,input);
    t.after(()=>data.dispose());
    const binding=await realBindings(input,data), extra=await rightBindings(input,data);
    await rightGeometry(input,data);
    assert.equal(data.initial.sha256,meshDigest);
    assert.equal(new Set(slots.map(i=>data.objects[i].geometry)).size,45);
    for (const {slot} of added) {
      const meshes=input.meshes.slice();
      meshes[slot]={...meshes[slot],mirrorZ:true};
      await assert.rejects(rightBindings({...input,meshes},data),new RegExp('right-buffer-'+slot+'$'));
    }
    function stage() {
      const scene=new T.Scene();
      t.after(()=>scene.clear());
      const view=data.objects.map(o=>{
        const obj=new T.Mesh(o.geometry,o.material);
        obj.name=o.name;
        obj.matrixAutoUpdate=false;
        scene.add(obj);
        return obj;
      });
      binding(view,scene);
      extra(view);
      return {scene,view};
    }
    const {scene,view}=stage(), old=stage();
    const live=motion(drive,view), base=prior.motion(previous,old.view);
    const times=queries(drive.frames), identity=new T.Matrix4();
    for (const sequence of orders(times)) {
      const rows=Array(1149);
      for (const q of sequence) {
        const hit=live.seek(times[q]), prevHit=base.seek(times[q]);
        scene.updateMatrixWorld(true);
        old.scene.updateMatrixWorld(true);
        binding(view,scene);
        extra(view);
        live.verify(hit);
        base.verify(prevHit);
        assert.deepEqual(hit,prevHit);
        assert.ok(prior.slots.every(i=>same(view[i].matrixWorld,old.view[i].matrixWorld)));
        assert.ok(context.every(i=>same(view[i].matrixWorld,identity)));
        rows[q]=slots.map(i=>view[i].matrixWorld.toArray());
      }
      const actual=await hashes(rows);
      assert.ok(Object.entries(actual).every(([k,v])=>drive[k]===v));
    }
    const hit=live.seek(2.25);
    scene.updateMatrixWorld(true);
    const pair={left:view.map(o=>({geometry:o.geometry,matrixWorld:o.matrixWorld.clone()})),
      right:view,data,distal:rightDistal.map(i=>i+21),rightDistal};
    const zero={heel:0,representative:0,distal:0};
    let swaps=0;
    for (const first of [9,14,30,35]) for (let i=first;i<first+4;i++) for (let j=i+1;j<first+5;j++) {
      // Swap actual separately hashed buffers, holding full IDs and equal
      // matrices fixed. Rebuild observers to avoid reuse of cached buffers.
      assert.ok(same(view[i].matrixWorld,view[j].matrixWorld));
      assert.notEqual(data.initial.records[i].positionHash,data.initial.records[j].positionHash);
      swap(view[i],view[j],'geometry');
      const floor=observers(pair);
      assert.deepEqual(floor.L(),zero);
      assert.deepEqual(floor.R(),zero);
      assert.throws(()=>binding(view,scene),/distal-binding/);
      if (first<21) assert.throws(()=>extra(view),/right-role/);
      swap(view[i],view[j],'geometry');
      binding(view,scene);
      extra(view);
      swaps++;
    }
    assert.equal(swaps,40);
    live.verify(hit);
    // Verify the floor split on the actual, unchanged mesh buffers too.
    for (const side of ['L','R']) for (const heel of [true,false]) {
      const group=side==='R'?rightDistal:pair.distal;
      const chosen=heel?[group[0]-1]:group;
      for (const n of chosen) view[n].matrixWorld.elements[13]+=.01;
      const floor=observers(pair), read=floor[side]();
      assert.deepEqual(floor[side==='L'?'R':'L'](),zero);
      for (const [key,mm] of Object.entries(read))
        assert.ok(Math.abs(mm-((key==='heel')===heel?10:0))<1e-8);
      scene.updateMatrixWorld(true);
    }
    for (const t of [0,1.787301,2,2.25,2.5,2.500001,4.5]) for (const {slot} of added) {
      const k=live.seek(t), m=view[slot].matrix;
      m.copy(m.clone());
      assert.throws(()=>live.verify(k),new RegExp('late-write-'+slot+'$'));
    }
    assert.equal((await data.capture()).sha256,meshDigest);
    assert.equal((await snapshotScene(scene)).sha256,meshDigest);
  });
