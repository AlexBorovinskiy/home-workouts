// Real lower only. Set LOWER to the already pinned file for a checkout without Git objects.
import assert from 'node:assert/strict';
import {execFileSync,spawnSync} from 'node:child_process';
import {readFileSync,mkdtempSync,rmSync,writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join,resolve} from 'node:path';
import {test} from 'node:test';
import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import {readProducer} from '../engine-01-a-offline-player/knee.mjs';
import {worldPlayback} from '../engine-01-a-offline-player/importer.mjs';
import {LOWER,sourceForecast,compareTrack,solveKey,residual,sha} from './left.mjs';
import {checkSlots,checkWinding} from './geometry.mjs';

const cwd = import.meta.dirname;
const raw = process.env.LOWER ? readFileSync(resolve(process.env.LOWER)) :
  execFileSync('git',['--no-lazy-fetch','--no-replace-objects','cat-file','blob',LOWER],
    {cwd,maxBuffer:3000000,stdio:['ignore','pipe','ignore']});
const {report,forecast,reportSha256} = await sourceForecast(raw);
const clock = await readProducer(raw);
const frames = JSON.parse(raw).frames;
const parents = frames.map(f=>f.bones_left.femur);
const children = frames.map(f=>f.bones_left.tibia);
const matrix = a => new T.Matrix4().fromArray(a);
const equal = (a,b) => a.every((x,i)=>x===b[i]);
// Independent component signs for H M H, H = diag(1,1,-1,1).
const flipped = m => m.map((x,i)=>(i%4===2)!==(Math.floor(i/4)===2) ? -x : x);
const qa = 1e-8; // existing coefficient diagnostic #7898570620, no anatomical threshold

test('571 real lower keys, mirrored local pose through the pinned core, immutable prediction',()=>{
  assert.equal(report.engineKeys,571);
  assert.equal(reportSha256,sha(JSON.stringify(report)));
  assert.ok(Object.isFrozen(report) && Object.isFrozen(report.hashes) && Object.isFrozen(forecast));
  for (const [i,k] of forecast.keys.entries()) {
    assert.ok(Object.isFrozen(k) && Object.isFrozen(k.child) && Object.isFrozen(k.local) &&
      Object.isFrozen(k.anchor) && equal(parents[i],k.anchor));
    assert.ok(equal(flipped(frames[i].bones_right.tibia),children[i]));
    assert.ok(Math.abs(matrix(k.local).determinant()-1)<qa);
    assert.ok(k.child.every((x,j)=>Math.abs(x-children[i][j])<qa));
  }
  assert.throws(()=>{forecast.children[20][0]=0;},TypeError);
  assert.ok(equal(forecast.children[0],forecast.children.at(-1)));
  assert.ok(report.lowerCheck.keys.maxAbs<qa);
});

test('copying the right increment preserves both ends but fails inside the cycle',t=>{
  const right = frames.map(f=>matrix(f.bones_right.femur).invert().multiply(matrix(f.bones_right.tibia)));
  // Algebraic reference for this negative control only. It is not a neutral or an input to solveKey.
  const inv0 = right[0].clone().invert(), left0 = matrix(flipped(right[0].elements));
  const good = [], bad = [];
  for (const [i,d] of right.entries()) {
    const delta = d.clone().multiply(inv0);
    good.push(matrix(parents[i]).multiply(matrix(flipped(delta.elements))).multiply(left0).toArray());
    bad.push(matrix(parents[i]).multiply(delta).multiply(left0).toArray());
  }
  const ends = rows=>[rows[0],rows.at(-1)];
  const endpoints = residual(ends(bad),ends(children));
  const atBottom = residual([bad[285]],[children[285]]);
  const wrong = residual(bad,children);
  assert.ok(residual(good,children).maxAbs<qa && endpoints.maxAbs<qa);
  assert.ok(atBottom.maxAbs>qa && atBottom.maxOriginMm===wrong.maxOriginMm);
  const detected = bad.filter((v,n)=>v.some((x,i)=>Math.abs(x-children[n][i])>qa)).length;
  assert.equal(detected,clock.length-2);
  t.diagnostic(JSON.stringify({badIncrement:true,detected,endpoints,atBottom}));
});

test('world playback only: hold includes 2.5 s, release starts from there, no premature interpolation',()=>{
  const {midpoints,probes,children:keys} = forecast;
  assert.equal(midpoints.length,570);
  assert.equal(probes.length,8);
  assert.ok(report.lowerCheck.midpoints.maxAbs<qa && report.lowerCheck.probes.maxAbs<qa);
  assert.ok(clock[285].t===2 && clock[285].holdUntil===2.5 && clock[286].t>2.5);
  assert.ok(equal(midpoints[285],keys[285]));
  assert.ok(probes.every((v,i)=>equal(v,keys[285])===(i>=1 && i<=4)));
  const mesh = {matrix:new T.Matrix4()};
  const noHold = worldPlayback(T,[mesh],clock.map((c,i)=>({...c,holdUntil:undefined,matrices:[keys[i]]})));
  noHold.seek(2.25);
  assert.ok(!equal(mesh.matrix.elements,probes[2]));
});

test('reject changed key time, lost hold, right anchor, swapped slot and side, and wrong winding',async()=>{
  for (const [i,patch] of [[23,{t:clock[23].t+.0001}],[285,{holdUntil:undefined}],
    [286,{phase:'descent'}],[100,{pelvisDropMm:0}]]) {
    const shifted = clock.slice();
    shifted[i] = {...clock[i],...patch};
    await assert.rejects(compareTrack(forecast,shifted,parents,children),/comparison-clock/);
  }
  const f = frames[285].bones_right;
  assert.throws(()=>solveKey({rightFemur:f.femur,rightTibia:f.tibia,external:f.femur}),/external-left/);
  await assert.rejects(compareTrack(forecast,clock,children,parents),/comparison-anchor/);
  // Metadata-only faults, with no substitute B archive or playback reference.
  const table = Array(160);
  for (const [slot,id,group,geometry,mirrorZ] of [
    [0,'tibia-r','lower','tibia',false],[19,'femur-r','femur','femur',false],
    [21,'tibia-l','lower','tibia',true],[40,'femur-l','femur','femur',true]]) {
    table[slot] = {id,group,geometry,mirrorZ};
  }
  checkSlots(table);
  const swapped = table.slice();
  [swapped[21],swapped[40]] = [swapped[40],swapped[21]];
  assert.throws(()=>checkSlots(swapped),/slot-side/);
  for (const patch of [{id:'femur-r'},{geometry:'tibia'},{group:'lower'},{mirrorZ:false}]) {
    const wrong = table.slice();
    wrong[40] = {...wrong[40],...patch};
    assert.throws(()=>checkSlots(wrong),/slot-side/);
  }
  const r = [1,2,3,4,5,6,7,8,9], l = [1,2,-3,7,8,-9,4,5,-6];
  checkWinding(r,l);
  assert.throws(()=>checkWinding(r,r.map((x,i)=>i%3===2?-x:x)),/mirror-winding/);
  assert.throws(()=>checkWinding(r,l.map(Math.abs)),/mirror-winding/);
});

test('CLI rejects altered lower before target access, seals the report before a missing ZIP',async()=>{
  const dir = mkdtempSync(join(tmpdir(),'left-'));
  try {
    const source = join(dir,'lower'), missing = join(dir,'absent');
    const run = args=>spawnSync(process.execPath,['check.mjs',...args],{cwd,encoding:'utf8'});
    writeFileSync(source,raw);
    const input = ['--lower',source];
    const first = run(['--source-only',...input]);
    assert.equal(first.status,0);
    assert.equal(JSON.parse(first.stdout).reportSha256,reportSha256);
    const wrongMode = run(['--source-only',...input,'--right-check',missing,missing]);
    assert.equal(wrongMode.status,1);
    assert.equal(JSON.parse(wrongMode.stderr).reason,'arguments');
    const args = ['--seek2',missing,...input];
    const second = run(args);
    assert.equal(second.status,1);
    const [receipt,error] = second.stderr.trim().split('\n').map(s=>JSON.parse(s));
    assert.equal(receipt.stage,'forecast-frozen');
    assert.equal(receipt.reportSha256,reportSha256);
    assert.equal(error.reason,'seek2-file');
    const bad = Buffer.from(raw);
    bad[bad.length-1]^=1;
    writeFileSync(source,bad);
    const denied = run(args);
    assert.equal(denied.status,1);
    assert.equal(denied.stdout,'');
    assert.equal(JSON.parse(denied.stderr).reason,'lower-blob');
    await assert.rejects(sourceForecast(bad),/lower-blob/);
  } finally {
    rmSync(dir,{recursive:true,force:true});
  }
});
