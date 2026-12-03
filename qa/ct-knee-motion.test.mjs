import assert from 'node:assert/strict';
import {test} from 'node:test';
import * as THREE from '../opensim-lab/vendor/three-anatomy.mjs';
import {ctKneePose,ctPatellarTether} from './ct-knee-motion.mjs';

const error = (a,b) => Math.max(...a.elements.map((n,i)=>Math.abs(n-b.elements[i])));
const axis = new THREE.Vector3(.05,-.10,.99).normalize();
const pivot = new THREE.Vector3(.06,-.44,.14);

test('the isolated tibia turns around the fixed condylar line and preserves the patellar tendon', () => {
  const femur=new THREE.Matrix4().makeRotationY(.2).setPosition(.01,.02,-.04);
  const original=femur.clone();
  for(const side of ['r','l']){
    const pose=angle=>ctKneePose(THREE,{side,angleRad:angle*Math.PI/180,femur,pivot,axis});
    for(const angle of [0,2.5,35,90,130,0]){
      const knee=pose(angle);
      for(const length of [-.03,0,.03]){
        const reference=pivot.clone().addScaledVector(axis,length);
        assert(reference.clone().applyMatrix4(femur).distanceTo(reference.applyMatrix4(knee.tibia))<1e-12);
      }
      assert(knee.tendonLengthErrorM<1e-12);
      if(angle===0){
        assert(error(knee.tibia,femur)<1e-12);
        assert(error(knee.patella,femur)<1e-12);
      }else{
        assert(error(knee.tibia,femur)>.01);
        assert(error(knee.patella,femur)>.01);
      }
    }
  }
  assert.equal(error(femur,original),0);
});

test('the patellar tether can follow an existing tibia independently of the isolated hinge', () => {
  const femur = new THREE.Matrix4();
  const tibia = new THREE.Matrix4().makeTranslation(.012,-.005,.003);
  const pose = ctPatellarTether(THREE,{side:'l',angleRad:.85,femur,tibia,axis});
  assert(pose.tendonLengthErrorM < 1e-12);
  for(const angleRad of [-.01,Infinity,131*Math.PI/180])
    assert.throws(()=>ctKneePose(THREE,{side:'l',angleRad,femur,pivot,axis}),/диапазона профиля/);
});
