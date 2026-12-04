import assert from 'node:assert/strict';
import test from 'node:test';
import {Matrix4,Vector3} from '../opensim-lab/vendor/three-anatomy.mjs';
import {fitFixedFootHipAnchors} from './ct-bilateral-hip-anchor.mjs';

function example(spreadM,maxAddedKneeDeg) {
  const sign={r:1,l:-1};
  const hipsM=Object.fromEntries(['r','l'].map(side=>[side,[0,.5,sign[side]*.1]]));
  const legs=Object.fromEntries(['r','l'].map(side=>[side,{
    femurMatrix:new Matrix4().makeTranslation(0,0,sign[side]*spreadM).toArray(),
    kneeAxis:{centerM:[0,0,sign[side]*.1],direction:[sign[side]*.5,0,-Math.sqrt(.75)]},
  }]));
  return {hipsM,legs,maxAddedKneeDeg};
}

test('the common pelvis closes both hip points and keeps the original knee pivots fixed',()=>{
  const input=example(.005,6);
  const fitted=fitFixedFootHipAnchors(input);
  assert(fitted.closed);
  assert(fitted.addedKneeDeg>1&&fitted.addedKneeDeg<1.5);
  assert(Math.abs(fitted.startingHipSpanErrorMm-10)<1e-9);
  const pelvis=new Matrix4().fromArray(fitted.pelvisMatrix);
  for(const side of ['r','l']){
    const leg=input.legs[side];
    const hip=new Vector3(...input.hipsM[side]);
    const currentFemur=new Matrix4().fromArray(fitted.femurMatrices[side]);
    assert(hip.clone().applyMatrix4(pelvis).distanceTo(hip.applyMatrix4(currentFemur))<1e-10);
    const pivot=new Vector3(...leg.kneeAxis.centerM);
    const reference=pivot.clone().applyMatrix4(new Matrix4().fromArray(leg.femurMatrix).invert());
    assert(reference.applyMatrix4(currentFemur).distanceTo(pivot)<1e-12);
  }
});

test('the supplied motion budget is preserved when a shared pelvis cannot close',()=>{
  const result=fitFixedFootHipAnchors(example(.005,.25));
  assert.equal(result.closed,false);
  assert.equal(result.maxAddedKneeDeg,.25);
  assert.equal(result.pelvisMatrix,undefined);
});

test('a neutral pair retains both unchanged placements and common pelvis',()=>{
  const result=fitFixedFootHipAnchors(example(0,0));
  assert(result.closed);
  assert.equal(result.addedKneeDeg,0);
  assert.deepEqual(result.pelvisMatrix,new Matrix4().toArray());
});

test('invalid posed axes and projective matrices cannot report closure',()=>{
  const axis=example(0,0);
  axis.legs.r.kneeAxis.direction[1]=Infinity;
  assert.throws(()=>fitFixedFootHipAnchors(axis),/Invalid posed knee axis/);
  const perspective=example(0,0);
  perspective.legs.r.femurMatrix[15]=0;
  assert.throws(()=>fitFixedFootHipAnchors(perspective),/Invalid femur matrix/);
});
