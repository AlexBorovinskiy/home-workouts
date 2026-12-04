import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFile} from 'node:fs/promises';
import {fitFixedFootHipAnchors} from './ct-bilateral-hip-anchor.mjs';

const [plantedPath,hipPath,kneePath]=process.argv.slice(2);
assert(plantedPath&&hipPath&&kneePath,'Pass the verified planted-leg, hip and knee report JSON paths');
const files=await Promise.all([plantedPath,hipPath,kneePath].map(file=>readFile(file)));
const [planted,hip,knee]=files.map(file=>JSON.parse(file));
assert.equal(planted.rigReference,hip.referenceSequence);
assert.equal(planted.rigReference,knee.referenceSequence);
const ids=['r','l'];
const hipsM=Object.fromEntries(ids.map(side=>[side,hip.sides[side].referenceCenterM]));
const kneeCapDeg=Math.min(6,...ids.map(side=>knee.profileRangeDeg[1]-planted.sides[side].heldKneeDeg));
const samples=[0,.5,1,1.5,2].map(ankleAdvanceDeg=>{
  const legs=Object.fromEntries(ids.map(side=>{
    const row=planted.sides[side];
    const frame=row.samples.find(sample=>sample.accepted&&sample.angleDeg===row.standingAnkleDeg+ankleAdvanceDeg);
    assert(frame,'Missing verified fixed-foot pose '+side+' '+ankleAdvanceDeg);
    return [side,{femurMatrix:frame.jointMatrices['femur_'+side],kneeAxis:frame.kneeAxis}];
  }));
  return {ankleAdvanceDeg,...fitFixedFootHipAnchors({hipsM,legs,maxAddedKneeDeg:kneeCapDeg})};
});
const digests=Object.fromEntries(['planted','hip','knee'].map((key,i)=>[key,createHash('sha256').update(files[i]).digest('hex')]));
console.log(JSON.stringify({reference:planted.rigReference,inputsSha256:digests,kneeCapDeg,
  scope:'Shared pelvis-anchor closure with exact archived ankle/shank poses, sampled symmetric knee adjustment. CT surface clearance, patellar contact and whole-body support still require coupled replay.',
  samples},null,2));
