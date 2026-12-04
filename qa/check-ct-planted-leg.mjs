import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import path from 'node:path';
import {chromium} from 'playwright';
import * as THREE from '../opensim-lab/vendor/three-anatomy.mjs';
import {ctAnkleProfile,ctCalibratedSubtalarMotion,ctSubtalarProfile,ctTalocruralMotion} from './ct-ankle-motion.mjs';

const directory=path.resolve(process.argv[2]??'qa-results/planted-leg');
const read=async file=>JSON.parse(await fs.readFile(file,'utf8'));
const report=await read(path.join(directory,'planted-leg.json'));
const seed=await read('.qa-cache/planted-leg-stance.json');
const archived=new Map(seed.fit.comparison.meshKeys.map((key,i)=>[key,seed.fit.comparison.matrices[i]]));
const mat=elements=>new THREE.Matrix4().fromArray(elements);
const rel=(parent,child)=>mat(parent).invert().multiply(mat(child));
function same(actual,expected,label){
  assert.equal(actual.length,16,label);
  assert(actual.every((value,i)=>Number.isFinite(value)&&Math.abs(value-expected[i])<1e-10),label);
}
assert.equal(report.schema,'ct-planted-leg-v1');
assert.equal(report.planeYM,seed.fit.comparison.floorY);
const summary={source:report.source,sides:{}};
const review={source:report.source,rigReference:report.rigReference,floorYM:report.planeYM,sides:{}};
for(const side of ['r','l']){
  const row=report.sides[side];
  const standing=row.samples.find(sample=>sample.angleDeg===row.standingAnkleDeg);
  const angleRange=ctAnkleProfile(side).range, subtalarRange=ctSubtalarProfile(side).range;
  assert.deepEqual(row.ankleRangeDeg,angleRange);
  assert.deepEqual(row.subtalarRangeDeg,subtalarRange);
  assert.equal(row.standingAnkleDeg,seed.fit.comparison.diagnostics.parameters[side][4]);
  assert.equal(row.standingSubtalarDeg,seed.fit.comparison.diagnostics.parameters[side][5]);
  assert.equal(row.heldKneeDeg,seed.fit.comparison.diagnostics.knees[side]);
  assert(standing.accepted);
  assert(row.footMeshKeys.length>10&&row.footMeshKeys.length<row.meshKeys.length);
  assert(row.support.rigidBoneGapMm>0&&!row.support.rigidBoneContact&&row.support.fixedSoftSupport);
  assert(Math.abs(row.support.rigidBoneGapMm-seed.fit.comparison.diagnostics.fullBoneFloor[side].minGapMm)<1e-8);
  assert.deepEqual(row.support.activePatchIds,seed.fit.comparison.diagnostics.active.registeredPatchIds.filter(id=>id.startsWith(side+'-')));
  row.meshKeys.forEach((key,i)=>same(standing.matrices[i],archived.get(key),'Pinned standing '+key));
  const indices=row.footMeshKeys.map(key=>row.meshKeys.indexOf(key));
  const get=(sample,name)=>sample.jointMatrices[name+'_'+side];
  const knee=rel(get(standing,'femur'),get(standing,'tibia'));
  const subtalar=ctCalibratedSubtalarMotion(THREE,side,row.standingSubtalarDeg);
  const accepted=row.samples.filter(sample=>sample.accepted);
  for(const sample of row.samples){
    const ankle=ctTalocruralMotion(THREE,side,sample.angleDeg);
    if(!ankle){
      assert(!sample.accepted&&sample.firstFailure==='outside original joint range');
      continue;
    }
    const failure=Object.keys(sample.gates).find(gate=>!sample.gates[gate])??null;
    assert.equal(sample.accepted,failure===null);
    assert.equal(sample.firstFailure,failure);
    same(rel(get(sample,'tibia'),get(sample,'talus')).elements,ankle.delta.elements,'Talocrural link');
    same(rel(get(sample,'talus'),get(sample,'calcn')).elements,subtalar.elements,'Subtalar link');
    same(rel(get(sample,'femur'),get(sample,'tibia')).elements,knee.elements,'Held knee link');
    if(!sample.accepted)continue;
    assert.equal(sample.intersectionPairs.length,0);
    indices.forEach(i=>assert.deepEqual(sample.matrices[i],standing.matrices[i],'Exactly fixed foot'));
    assert.equal(sample.ankleReserveDeg,angleRange[1]-sample.angleDeg);
  }
  assert.deepEqual(row.acceptedRangeDeg,[accepted[0].angleDeg,accepted.at(-1).angleDeg]);
  for(let i=1;i<accepted.length;i++)assert.equal(accepted[i].angleDeg-accepted[i-1].angleDeg,row.stepDeg);
  if(row.firstBlocked.plantar)assert.equal(row.firstBlocked.plantar.angleDeg,accepted[0].angleDeg-row.stepDeg);
  if(row.firstBlocked.dorsal)assert.equal(row.firstBlocked.dorsal.angleDeg,accepted.at(-1).angleDeg+row.stepDeg);
  if(row.track){
    assert.deepEqual(row.track.meshKeys,row.meshKeys);
    assert.deepEqual(row.track.frames[0].matrices,row.track.frames.at(-1).matrices,'Exact single-leg replay closure');
    indices.forEach(i=>assert(row.track.frames.every(frame=>
      JSON.stringify(frame.matrices[i])===JSON.stringify(standing.matrices[i]))));
  }
  for(const {file} of row.views){
    const image=await fs.readFile(path.join(directory,file));
    assert(image[0]===0xff&&image[1]===0xd8&&image.at(-2)===0xff&&image.at(-1)===0xd9);
  }
  const snapshots=[];
  for(const [pose,offset] of [['standing',0],['forward-half',.5],['forward-one',1],['return',0]]){
    const snapshot=accepted.find(sample=>sample.angleDeg===row.standingAnkleDeg+offset);
    if(!snapshot||(pose==='return'&&!row.track))continue;
    const views=row.views.filter(view=>view.pose===pose);
    assert.deepEqual(views.map(view=>view.view),['front','side','oblique','plantar']);
    assert(views.every(view=>view.angleDeg===snapshot.angleDeg&&view.offsetFromStandingDeg===offset));
    const matrices=pose==='return'?row.track.frames.at(-1).matrices:snapshot.matrices;
    assert.deepEqual(matrices,snapshot.matrices);
    snapshots.push({pose,offsetFromStandingDeg:offset,angleDeg:snapshot.angleDeg,kneeCenterM:snapshot.kneeCenterM,
      kneeForwardMm:snapshot.kneeForwardMm,ankleReserveDeg:snapshot.ankleReserveDeg,intersectionPairs:snapshot.intersectionPairs,
      matrices,views});
  }
  review.sides[side]={meshKeys:row.meshKeys,footMeshKeys:row.footMeshKeys,support:row.support,snapshots};
  summary.sides[side]={standingAnkleDeg:row.standingAnkleDeg,standingSubtalarDeg:row.standingSubtalarDeg,
    acceptedRangeDeg:row.acceptedRangeDeg,acceptedSamples:accepted.length,
    plantarKneeForwardMm:accepted[0].kneeForwardMm,dorsalKneeForwardMm:accepted.at(-1).kneeForwardMm,
    rigidBoneGapMm:row.support.rigidBoneGapMm,activePatchIds:row.support.activePatchIds,
    firstBlocked:Object.fromEntries(Object.entries(row.firstBlocked).map(([direction,frame])=>
      [direction,frame&&{angleDeg:frame.angleDeg,reason:frame.firstFailure,pairs:frame.intersectionPairs??[]}]))};
}
const browser=await chromium.launch();
try{
  const page=await browser.newPage({viewport:{width:1030,height:840}});
  const url='http://127.0.0.1/__ct_planted_leg/';
  await page.route(url+'*',route=>{
    const file=new URL(route.request().url()).pathname.split('/').at(-1)||'planted-leg.html';
    return /^[a-z0-9-]+\.(?:html|jpg)$/.test(file)?route.fulfill({path:path.join(directory,file)}):route.abort();
  });
  await page.goto(url);
  const loaded=()=>page.waitForFunction(()=>document.querySelector('#image')?.naturalWidth>0);
  await loaded();
  await page.locator('#side').selectOption('l');
  await page.locator('#view').selectOption('oblique');
  await loaded();
  assert.match(await page.locator('#image').getAttribute('src'),/^planted-l-standing-oblique/);
  const options=await page.locator('#pose option').evaluateAll(nodes=>nodes.map(node=>node.value));
  if(options.includes('forward-half')){
    await page.locator('#pose').selectOption('forward-half');
    await loaded();
    assert.match(await page.locator('#image').getAttribute('src'),/^planted-l-forward-half-oblique/);
  }
  if(options.includes('dorsal')){
    await page.locator('#pose').selectOption('dorsal');
    await loaded();
    assert.match(await page.locator('#image').getAttribute('src'),/^planted-l-dorsal-oblique/);
  }
  await page.screenshot({path:path.join(directory,'browser-preview.jpg')});
  await page.setViewportSize({width:390,height:790});
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
  summary.browser=['side selection','oblique view','matched capture','mobile viewport'];
}finally{await browser.close();}
await fs.writeFile(path.join(directory,'summary.json'),JSON.stringify(summary,null,2)+'\n');
await fs.writeFile(path.join(directory,'planted-leg-review.json'),JSON.stringify(review,null,2)+'\n');
console.log(JSON.stringify(summary,null,2));
