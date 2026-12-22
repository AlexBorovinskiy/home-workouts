import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync,writeFileSync,mkdtempSync,truncateSync,rmSync} from 'node:fs';
import {resolve,join} from 'node:path';
import {tmpdir} from 'node:os';
import {spawnSync} from 'node:child_process';
import {inflateRawSync} from 'node:zlib';
import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import {openArchive} from '../engine-01-a-offline-player/archive.mjs';
import {importReplay} from '../engine-01-a-offline-player/importer.mjs';
import {git} from '../engine-01-a-left-hip/input.mjs';
import {openDemo as oldDemo} from '../engine-01-a-six-preview/comparison.mjs';
import {target} from '../engine-01-a-six-preview/six.mjs';
import {queries} from '../engine-01-a-left-preview/chain-view.mjs';
import {profileSha,header,offset,proof,nineKeys,nineSamples} from './nine-format.mjs';
import {checkProfile,projectProfile,motion,slots,foot,hashes} from './nine.mjs';
import {openDemo,openRecording,context,indices,checkFootBuffers} from './comparison.mjs';
import {audit} from './audit.mjs';
import {observe} from './floor.mjs';
import {controls} from './controls.mjs';

const equal=(a,b)=>a.elements.every((x,j)=>Object.is(x,b.elements[j]));
const prior=[107,127,128,40,21,22];
const opts={skip:process.env.NINE_PROFILE?false:'set NINE_PROFILE for verified source tests'};

test('two live scenes, three orders, 151 recorded, 9 driven, separate floor observations',async t=>{
  const p=await openDemo();
  t.after(()=>p.dispose());
  assert.deepEqual(slots,[...prior,23,24,25]);
  assert.equal(context.length,151);
  assert.equal(p.distal.filter(i=>context.includes(i)).length,14);
  p.seek(2.500001);
  const a=await audit(p);
  assert.equal(p.pose.time,2.500001);
  assert.equal(a.seek2BKeys,0);
  assert.deepEqual([a.orders,a.seeks,a.heldCount,a.floorSamples],[3,3447,6,1149]);
  assert.deepEqual(a.groups.map(g=>[g.times,g.left,g.right,g.calculated,g.recorded,g.distalReplay]),[
    [571,91360,91360,5139,86221,7994],[570,91200,91200,5130,86070,7980],[8,1280,1280,72,1208,112]]);
  assert.ok(a.groups.every(g=>g.maxAbs<1e-8 && g.feet===34*g.times && g.previous===6*g.times));
  assert.equal(a.intermediateFK,0);
  const priorColors=p.left.map(o=>o.material);
  const pose=p.right.map(o=>o.matrix.clone());
  for (const on of [false,true,false,true]) {
    p.highlight(on);
    assert.ok(p.verify(p.pose));
    assert.ok(indices.every(i=>equal(pose[i],p.right[i].matrix) && p.left[i].material===priorColors[i] &&
      p.left[i].geometry===p.right[i].geometry && (p.right[i].material!==priorColors[i])===(on&&slots.includes(i))));
  }
  assert.equal(new Set(foot.map(i=>p.right[i].material.color.getHex())).size,3);
});

test('six-track regression and identical 14 distal views at all 1149 times',async t=>{
  const current=await openDemo(), old=await oldDemo();
  t.after(()=>{current.dispose();old.dispose();});
  const rest=current.distal.filter(i=>i!==25);
  assert.equal(rest.length,14);
  assert.equal(current.drive.sixKeys,old.drive.keys);
  assert.equal(current.drive.sixSamples,old.drive.samples);
  for (const i of [...prior,...rest]) {
    assert.deepEqual(current.data.initial.records[i],old.data.initial.records[i]);
    assert.equal(current.left[i].name,old.left[i].name);
  }
  for (const time of queries(current.drive.frames)) {
    assert.deepEqual(current.seek(time),old.seek(time));
    for (const i of [...prior,...rest]) {
      assert.ok(equal(current.right[i].matrixWorld,old.right[i].matrixWorld));
      assert.ok(equal(current.left[i].matrixWorld,old.left[i].matrixWorld));
    }
  }
});

test('heel and distal minima respond separately on isolated robot consumers',async t=>{
  const p=await openDemo();
  t.after(()=>p.dispose());
  const right=p.left.map(o=>({geometry:o.geometry,matrixWorld:o.matrixWorld.clone()}));
  const measure=observe({...p,right});
  const initial=measure();
  assert.deepEqual(initial,{heel:0,representative:0,distal:0});
  right[24].matrixWorld.elements[13]+=.01;
  const heel=measure();
  assert.ok(heel.heel>0 && heel.distal===0 && heel.representative===0);
  right[24].matrixWorld.copy(p.left[24].matrixWorld);
  right[25].matrixWorld.elements[13]-=.08;
  const toe=measure();
  assert.ok(toe.heel===0 && toe.representative>0 && toe.distal>0);
  assert.ok(p.verify(p.pose));
});

test('same-value writes at each link, shifted 21, omitted reflection and bypassed parent',async()=>{
  const a=await controls();
  assert.equal(a.equalWriteChecks,12);
  assert.equal(a.count,1149);
  assert.ok(a.maxShiftErrorMm<1e-9 && a.minStaleMm>9.999999);
  for (const i of foot) assert.ok(a.equalReplay[i]===a.staleReplay[i] && a.equalReplay[i]==='foot-write-'+i);
  assert.equal(a.late21,'parent-write');
  assert.deepEqual(a.rejected,{'no-mirror':'comparison','wrong-parent':'comparison'});
});

test('only context copies the recording, including after seek backwards',async t=>{
  const p=await openDemo();
  t.after(()=>p.dispose());
  const copies=new Set();
  p.right.forEach((m,i)=>{
    const copy=m.matrix.copy;
    m.matrix.copy=function(other) {
      if (other===p.left[i].matrix) copies.add(i);
      return copy.call(this,other);
    };
  });
  const old=p.seek(2.25);
  p.seek(1.13);
  assert.throws(()=>p.verify(old),/stale-time/);
  assert.deepEqual([...copies],context);
  const original=p.data.playback.seek;
  p.data.playback.seek=t=>{
    const hit=original(t);
    for (const obj of p.left) obj.matrix.elements[12]+=.01;
    return hit;
  };
  for (const time of [2.25,1.1,4.5,2.500001,0]) {
    p.seek(time);
    assert.ok(slots.every(i=>!equal(p.left[i].matrix,p.right[i].matrix)));
    assert.ok(context.every(i=>equal(p.left[i].matrix,p.right[i].matrix)));
  }
  p.data.playback.seek=original;
  const hit=p.seek(0);
  [p.right[24].geometry,p.right[25].geometry]=[p.right[25].geometry,p.right[24].geometry];
  assert.throws(()=>p.verify(hit),/scene-binding/);
});

test('original c05 as a real geometry witness only, role and mirror controls',
  {skip:process.env.CHECK_C05==='1'?false:'set CHECK_C05=1 for local c05'},async t=>{
    const input=await openArchive(git('bdb796e4981658004197f34541ecdd5084b69aea',50581610),'c05',inflateRawSync);
    const data=await importReplay(T,input);
    t.after(()=>data.dispose());
    await checkFootBuffers(input,data);
    for (const i of [2,3,4,23,24,25]) {
      const meshes=input.meshes.slice();
      meshes[i]={...meshes[i],mirrorZ:!meshes[i].mirrorZ};
      await assert.rejects(checkFootBuffers({...input,meshes},data),/foot-buffer/);
    }
    const objects=data.objects.slice();
    [objects[23],objects[24]]=[objects[24],objects[23]];
    await assert.rejects(checkFootBuffers(input,{...data,objects}),/foot-buffer/);
  });

test('no recording reader for unissued profile, demo or missing source',async t=>{
  const p=await openDemo();
  t.after(()=>p.dispose());
  let count=0;
  for (const drive of [undefined,p.drive,{...p.drive,kind:'seek2',sha:profileSha}]) {
    await assert.rejects(openRecording(drive,()=>{count++;}),/nine-profile-required/);
  }
  assert.equal(count,0);
  assert.throws(()=>motion({...p.drive},p.right),/view-source/);
  await assert.rejects(projectProfile(new Uint8Array(213463)),/profile-size/);
});

test('exact projection drives nine fresh consumers without a reference scene',opts,async()=>{
  const bytes=readFileSync(process.env.NINE_PROFILE);
  const d=await projectProfile(bytes);
  checkProfile(d);
  assert.equal(d.keys,nineKeys);
  assert.equal(d.samples,nineSamples);
  assert.equal(d.sixKeys,target.keys);
  assert.equal(d.sixSamples,target.samples);
  assert.equal(d.footKeys,proof.footKeys);
  assert.equal(d.footSamples,proof.footSamples);
  assert.throws(()=>{d.frames[285].matrices[8][12]=0;},TypeError);
  assert.throws(()=>checkProfile({...d}),/nine-profile-required/);
  const views=indices.map(i=>({name:({21:'tibia-l',22:'fibula-l',23:'talus-l',
    24:'calcaneus-l',25:'navicular-l'})[i],matrix:new T.Matrix4()}));
  [views[23],views[24]]=[views[24],views[23]];
  assert.throws(()=>motion(d,views),/foot-roles/);
  [views[23],views[24]]=[views[24],views[23]];
  const driver=motion(d,views);
  const rows=queries(d.frames).map(t=>{
    const hit=driver.seek(t);
    driver.verify(hit);
    return slots.map(n=>new T.Matrix4().multiply(views[n].matrix).toArray());
  });
  for (const [k,v] of Object.entries(await hashes(rows))) assert.equal(d[k],v);
  for (const i of [0,header.length,offset-1,offset,offset+127,bytes.length-1]) {
    const bad=Buffer.from(bytes);
    bad[i]^=1;
    await assert.rejects(projectProfile(bad),/profile-identity/);
  }
});

test('QA file receipt, rejection before optional target, no B fallback',
  {skip:process.env.NINE_PROFILE && process.env.LOWER ? false : 'set NINE_PROFILE and LOWER'},()=>{
    const root=mkdtempSync(join(tmpdir(),'nine-cli-'));
    try {
      const head=['check.mjs','--drive',resolve(process.env.NINE_PROFILE)];
      const lower=resolve(process.env.LOWER), bad=join(root,'lower.json');
      writeFileSync(bad,'');
      truncateSync(bad,2943105);
      const target=['--seek2',join(root,'absent.zip')];
      const run=(...args)=>spawnSync(process.execPath,[...head,...args],{cwd:import.meta.dirname,encoding:'utf8'});
      const ok=run('--lower',lower), sealed=JSON.parse(ok.stdout);
      assert.equal(ok.status,0);
      assert.equal(sealed.receipt.blob,proof.lowerBlob);
      assert.equal(sealed.receipt.sha256,proof.lowerSha256);
      assert.equal(sealed.receipt.localCommands,1713);
      assert.equal(sealed.seek2BKeys,0);
      const refusal=(p,code)=>{
        assert.equal(p.status,1);
        assert.equal(p.stdout,'');
        const stages=p.stderr.trim().split('\n').map(x=>JSON.parse(x));
        assert.deepEqual(stages.pop(),{blocked:true,verdict:null,reason:code});
        return stages;
      };
      assert.deepEqual(refusal(run(...target),'arguments'),[]);
      assert.deepEqual(refusal(run('--lower',bad,...target),'lower-identity'),[]);
      assert.deepEqual(refusal(run('--lower',lower,...target),'file-or-size'),[sealed]);
    } finally {
      rmSync(root,{recursive:true,force:true});
    }
  });
