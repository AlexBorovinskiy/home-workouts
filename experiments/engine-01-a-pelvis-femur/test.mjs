// Run with node --test test.mjs. Synthetic controls need no private files.
import assert from 'node:assert/strict';
import {test} from 'node:test';
import {execFileSync, spawnSync} from 'node:child_process';
import {mkdtempSync, readFileSync, readdirSync, writeFileSync, rmSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {Matrix4, Vector3} from '../../opensim-lab/vendor/three-anatomy.mjs';
import {donorLink} from './body.mjs';
import {createHipSource} from './source.mjs';

function scratch(t) {
  const dir = mkdtempSync(join(tmpdir(),'engine-01-hip-'));
  t.after(()=>rmSync(dir,{recursive:true,force:true}));
  return dir;
}

function cli(args, reason, env={}) {
  const r = spawnSync(process.execPath,['check.mjs',...args],{cwd:import.meta.dirname,
    encoding:'utf8', env:{...process.env,...env}, timeout:60000});
  assert.equal(r.status, reason ? 1 : 0);
  assert.equal(reason ? r.stdout : r.stderr,'');
  const out = JSON.parse(reason ? r.stderr : r.stdout);
  assert.equal(out.status,'unregistered');
  assert.equal(out.reason,reason);
  assert.equal(out.root,'UNKNOWN');
  assert.equal(out.N128,'UNKNOWN');
  assert.equal(out.parent19,'UNKNOWN');
  for (const key of ['registeredFK','intermediateFK','renderedMeshes','seek2Archives']) assert.equal(out[key],0);
  assert.equal(out.verdict,null);
  return out;
}

test('entry point runs 571 native key solves and rejects the stance-matched bridge',t=>{
  const folder = scratch(t);
  const r = cli(['--synthetic'],undefined,{NODE_V8_COVERAGE:folder});
  assert.equal(r.scope,'synthetic');
  assert.equal(r.computedKeys,571);
  assert.equal(r.heldKeys,1);
  assert.equal(r.rejectedMidpoints,570);
  assert.equal(r.rejectedAdditionalTimes,8);
  for (const field of ['relativeMaxAbs','bakedMaxAbs','bodyMaxAbs','localBasisMaxAbs']) {
    assert.ok(r.synthetic[field] < 1e-12);
  }
  assert.ok(r.pivotMaxMm < 1e-9);
  const c = r.synthetic.wrongParent;
  assert.ok(c.matchesStanceAndReturn && c.differentKeys === 569 && c.maxOriginMm > 0 && c.pivotMaxMm < 1e-9);
  const counts = new Map();
  for (const file of readdirSync(folder)) {
    for (const {url,functions} of JSON.parse(readFileSync(join(folder,file))).result) {
      for (const f of functions) counts.set(url+'#'+f.functionName,f.ranges[0].count);
    }
  }
  const calls = (path,fn)=>counts.get(new URL(path,import.meta.url).href+'#'+fn);
  for (const fn of ['composeMatrixPose','forwardKinematics']) {
    assert.equal(calls('../../motion-core/kinematics.mjs',fn),571);
  }
  for (const [file,fn] of [['sacrum','profileSource'],['weld','prepareWeld'],['archive','openArchive']]) {
    assert.equal(calls('../engine-01-a-offline-player/'+file+'.mjs',fn),0);
  }
});

test('only issued keys and original solved objects survive, including a palindromic return',async()=>{
  const source = await createHipSource({mode:'synthetic'});
  const first = source.sample(0), last = source.sample(4.5);
  const a = source.solve(first,0), b = source.solve(last,4.5);
  assert.ok(a.bakedWorld.equals(b.bakedWorld) && a.bakedWorld !== b.bakedWorld);
  assert.ok(a.bodyWorld !== a.bakedWorld && !a.bodyWorld.equals(a.bakedWorld));
  assert.throws(()=>source.solve({...first},0),/unissued-source/);
  assert.throws(()=>source.solve(first,4.5),/time-desync/);
  assert.throws(()=>source.solve(first,0,b.bakedWorld),/unissued-source/);
  assert.throws(()=>source.sample(0,a.bodyWorld),/competing-source/);
  assert.throws(()=>source.verify(b,first,0),/pose-substitution/);
  for (const replacement of [a.bakedWorld, a.bakedWorld.clone(), b.bakedWorld]) {
    assert.throws(()=>source.verify({...a,bakedWorld:replacement},first,0),/pose-substitution/);
  }
  assert.throws(()=>{a.bakedWorld.elements[0]=0;},TypeError);
  assert.ok(source.sample(2).held && !source.sample(source.times[286]).held);
  for (const t of [2.25,2.5,2.500001]) assert.throws(()=>source.sample(t),/not-exact-key/);
  for (const t of [-1,4.51,NaN,Infinity]) assert.throws(()=>source.sample(t),/time-range/);
  const t = source.times[285];
  const key = source.sample(t);
  const pose = source.solve(key,t);
  assert.equal(source.verify(pose,key,t),pose);
  assert.throws(()=>source.verify(pose,source.sample(t),t),/pose-substitution/);
});

function fixture() {
  const c = new Vector3(.07,.09,.11);
  const P0 = new Matrix4().makeRotationX(.26).setPosition(.02,.07,.11);
  const F0 = new Matrix4().makeRotationY(-.31).setPosition(-.03,.02,.12);
  const local = m => c.clone().applyMatrix4(m.clone().invert()).toArray();
  const ref = {parent:'pelvis',child:'femur_r',side:'r',units:'m',layout:'column-major',
    axes:'+X forward,+Y up,+Z right',p:local(P0), f:local(F0), c:c.toArray(),
    pelvisRest:P0.toArray(),femurRest:F0.toArray()};
  const P = new Matrix4().makeRotationZ(.51).multiply(new Matrix4().makeRotationX(-.09))
    .setPosition(.02,.04,.08);
  // A rounded basis exercises solve(), as opposed to a transpose pretending to invert it.
  P.elements[0] += 2e-8;
  const F = new Matrix4().makeRotationX(.27).multiply(new Matrix4().makeRotationY(.14));
  const shift = new Vector3(0,0,.003);
  const at = new Vector3().fromArray(ref.p).applyMatrix4(P).add(shift);
  const row = {pelvisWorld:P,rotation:[0,1,2,4,5,6,8,9,10].map(k=>F.elements[k]),
    sideChange:shift.toArray(),center:at.toArray()};
  F.setPosition(at.clone().sub(c.clone().applyMatrix4(F)));
  return {ref,row,F,F0,P};
}

test('CT in both bodies, inverse basis, world offset and single baked transform',()=>{
  const {ref,row,F,F0,P} = fixture();
  const compose = donorLink(ref);
  const x = compose(row);
  function close(m,n) {
    assert.ok(m.elements.every((v,i)=>Math.abs(v-n.elements[i]) < 1e-12));
  }
  close(x.bakedWorld,F);
  close(x.bodyWorld,F.clone().multiply(F0));
  close(P.clone().multiply(x.localBody),x.bodyWorld);
  close(P.clone().multiply(x.delta).multiply(new Matrix4().fromArray(ref.pelvisRest).invert())
    .multiply(F0),x.bodyWorld);
  // A different lower witness must appear in the residual, never adjust the parent.
  const center = row.center.slice();
  center[0] += .01;
  const changed = compose({...row,center});
  assert.ok(Math.abs(changed.sourceCenterGapMm - 10) < 1e-9);
  assert.ok(changed.bakedWorld.equals(x.bakedWorld));
});

test('side, frame, point, homogeneous matrix and competing source guards',async()=>{
  const {ref,row,F} = fixture();
  for (const patch of [{side:'l'}, {child:'femur_l'}, {parent:128}, {parent:'sacrum'}, {parent:'pelvis-r'}]) {
    assert.throws(()=>donorLink({...ref,...patch}),/body-side/);
  }
  for (const patch of [{layout:'row-major'}, {units:'mm'}, {axes:'+Z left'}]) {
    assert.throws(()=>donorLink({...ref,...patch}),/link-frame/);
  }
  for (const patch of [{f:ref.c}, {p:ref.f}, {c:ref.f}]) {
    assert.throws(()=>donorLink({...ref,...patch}),/ct-local-points/);
  }
  const compose = donorLink(ref);
  assert.throws(()=>compose({...row,pelvisWorld:row.pelvisWorld.clone().transpose()}),/pelvis-columns/);
  assert.throws(()=>compose({...row,rotation:[-1,0,0,0,1,0,0,0,1]}),/producer-rotation/);
  assert.throws(()=>compose({...row,sideChange:[.1,0,0]}),/bilateral-axis/);
  assert.throws(()=>compose({...row,replay:F}),/pose-sources/);
  for (const alt of [{pelvisWorld:F},{rotation:row.rotation},{replay:F},{slot:128},{factors:'x'}]) {
    await assert.rejects(createHipSource({mode:'synthetic',...alt}),/competing-source/);
  }
});

test('no implicit real mode, target argument, default profile or synthetic fallback',t=>{
  const dir = scratch(t), file = join(dir,'invalid.profile');
  writeFileSync(file,Buffer.alloc(95275));
  cli([], 'select-one-mode');
  cli(['--producer'],'missing-profile');
  cli(['--producer','--profile',file],'missing-factors');
  cli(['--producer','--profile',file,'--factors',file,'--source-dir',dir],'profile-identity');
  cli(['--producer','--seek2',file],'arguments');
  cli(['--producer','--profile',file,'--profile',file],'arguments');
  cli(['--synthetic','--producer'],'arguments');
  cli(['--synthetic','--profile',file],'arguments');
  cli(['--synthetic','--adapter-dir',dir],'adapter-file');
});

test('adapter code works without Git and rejects a modified copy',t=>{
  const dir = scratch(t);
  for (const name of ['synthetic_hip.py','hip_factors.py','hip_source.py']) {
    const sha = '377c70cc30674462ba9a07e7dde789a199118b0d';
    const bytes = execFileSync('git',['--no-lazy-fetch','--no-replace-objects','cat-file','blob',
      sha+':experiments/engine-01-a-c05-witness/'+name],{cwd:import.meta.dirname});
    writeFileSync(join(dir,name),bytes);
  }
  const env = {GIT_DIR:join(dir,'absent.git')}, args = ['--synthetic','--adapter-dir',dir];
  assert.equal(cli(args,undefined,env).computedKeys,571);
  writeFileSync(join(dir,'hip_source.py'),'# changed\n');
  cli(args,'adapter-identity',env);
  cli(['--synthetic'],'adapter-unavailable',env);
});
