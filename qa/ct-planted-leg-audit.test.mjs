import assert from 'node:assert/strict';
import test from 'node:test';
import * as THREE from '../opensim-lab/vendor/three-anatomy.mjs';
import {ctCalibratedSubtalarMotion,ctTalocruralMotion} from './ct-ankle-motion.mjs';
import {solveFixedFootCtLeg} from './ct-planted-ankle.mjs';
import {buildPlantedCtLegTrack,scanPlantedCtLeg} from './ct-planted-leg-audit.mjs';

const difference=(a,b)=>Math.max(...a.elements.map((value,i)=>Math.abs(value-b.elements[i])));

test('holding the calcaneus places both ankle links and the held knee exactly',()=>{
  const foot=new THREE.Matrix4().makeRotationY(.27).setPosition(.08,-.03,.22);
  const kneeDelta=new THREE.Matrix4().makeRotationX(.08);
  const pristine=foot.toArray();
  for(const [side,ankleDeg,subtalarDeg] of [['r',21,-14.13],['l',19,-15]]){
    const pose=solveFixedFootCtLeg(THREE,{side,plantedCalcaneus:foot,ankleDeg,subtalarDeg,kneeDelta});
    assert.deepEqual(pose.calcaneus.toArray(),pristine);
    assert(difference(pose.tibia.clone().multiply(ctTalocruralMotion(THREE,side,ankleDeg).delta),pose.talus)<1e-12);
    assert(difference(pose.talus.clone().multiply(ctCalibratedSubtalarMotion(THREE,side,subtalarDeg)),foot)<1e-12);
    assert(difference(pose.femur.clone().multiply(kneeDelta),pose.tibia)<1e-12);
  }
  assert.deepEqual(foot.toArray(),pristine);
  assert.equal(solveFixedFootCtLeg(THREE,{side:'l',plantedCalcaneus:foot,ankleDeg:21.25,subtalarDeg:-15,kneeDelta}),null);
  assert.equal(solveFixedFootCtLeg(THREE,{side:'l',plantedCalcaneus:foot,ankleDeg:21,subtalarDeg:-15.25,kneeDelta}),null);
});

test('the sampling stops at a failed pair and a calibrated range ceiling',()=>{
  const footprint=new THREE.Matrix4();
  const report=scanPlantedCtLeg(THREE,{side:'r',plantedCalcaneus:footprint,ankleDeg:21,subtalarDeg:-14,kneeDelta:footprint,
   inspect:(pose,angle)=>({gates:{linkedAttachment:true,meshIntersections:angle>=20},matrices:[pose.calcaneus.toArray()]})});
  assert.deepEqual(report.acceptedRangeDeg,[20,23]);
  assert.equal(report.firstBlocked.plantar.angleDeg,19.75);
  assert.equal(report.firstBlocked.plantar.firstFailure,'meshIntersections');
  assert.equal(report.firstBlocked.dorsal.angleDeg,23.25);
  assert.equal(report.firstBlocked.dorsal.firstFailure,'outside original joint range');
  const track=buildPlantedCtLegTrack('registered-reference',['calcaneus'],report.samples,21);
  assert.equal(track.frames[0].angleDeg,21);
  assert.equal(track.frames.at(-1).angleDeg,21);
  assert(track.frames.every(row=>row.angleDeg>=20&&row.angleDeg<=23));
  assert.deepEqual(track.frames[0].matrices,track.frames.at(-1).matrices);
});
