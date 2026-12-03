import assert from 'node:assert/strict';
import {readFileSync,writeFileSync} from 'node:fs';
import {join} from 'node:path';
import {Matrix4,Vector3} from '../opensim-lab/vendor/three-anatomy.mjs';

const [folder] = process.argv.slice(2);
if(!folder)throw Error('Pass the isolated-knee capture directory');

const report=JSON.parse(readFileSync(join(folder,'ct-knee.json'),'utf8'));
assert.equal(report.schema,'ct-isolated-knee-v1');
assert.deepEqual(report.profileRangeDeg,[0,130]);
assert.equal(report.sampleStepDeg,1);
const epsilon=1e-8;
const summary={referenceSequence:report.referenceSequence,profileRangeDeg:report.profileRangeDeg,sides:{}};
for(const side of ['r','l']){
  const study=report.sides[side];
  const {samples,centerM,axis,meshes,returnError,donorZeroError}=study;
  assert.equal(samples.length,131);
  const inverse=Object.fromEntries(Object.entries(meshes).map(([kind,mesh])=>{
    assert.match(mesh.positionsSha256,/^[a-f0-9]{64}$/);
    return [kind,new Matrix4().fromArray(mesh.restToWorld).invert()];
  }));
  const anchor=(matrix,point)=>new Vector3(...point).applyMatrix4(matrix);
  const rest=samples[0];
  const tendonLength=anchor(new Matrix4(),rest.tendonAnchorsM.tibia)
    .distanceTo(anchor(new Matrix4(),rest.tendonAnchorsM.patella));
  const hinge=new Vector3(...centerM);
  const direction=new Vector3(...axis);
  assert(Math.abs(direction.length()-1)<epsilon);
  const transverse=direction.clone().cross(
    Math.abs(direction.x)<.8?new Vector3(1,0,0):new Vector3(0,1,0)
  ).normalize();
  let largestTendonErrorMm=0,largestHingeErrorMm=0;
  for(let i=0;i<samples.length;i++){
    const row=samples[i];
    assert.equal(row.angleDeg,i);
    assert.deepEqual(row.world.femur,rest.world.femur,'Femur moved during isolated knee rotation');
    const tibia=new Matrix4().fromArray(row.world.tibia).multiply(inverse.tibia);
    const fibula=new Matrix4().fromArray(row.world.fibula).multiply(inverse.fibula);
    const patella=new Matrix4().fromArray(row.world.patella).multiply(inverse.patella);
    assert(tibia.elements.every((n,j)=>Math.abs(n-fibula.elements[j])<epsilon));
    const rotated=anchor(tibia,centerM);
    const hingeError=rotated.distanceTo(hinge);
    const atAxis=hinge.clone().addScaledVector(direction,.035);
    assert(atAxis.clone().applyMatrix4(tibia).distanceTo(atAxis)<epsilon);
    const bent=transverse.clone().transformDirection(tibia);
    const angle=Math.atan2(direction.dot(transverse.clone().cross(bent)),transverse.dot(bent));
    assert(Math.abs(angle-i*Math.PI/180)<epsilon,`Incorrect CT hinge angle at sample ${i} on ${side}`);
    const tibialAnchor=anchor(tibia,rest.tendonAnchorsM.tibia);
    const patellarAnchor=anchor(patella,rest.tendonAnchorsM.patella);
    assert(tibialAnchor.distanceTo(new Vector3(...row.tendonAnchorsM.tibia))<epsilon);
    assert(patellarAnchor.distanceTo(new Vector3(...row.tendonAnchorsM.patella))<epsilon);
    const tendonError=Math.abs(tibialAnchor.distanceTo(patellarAnchor)-tendonLength);
    assert(hingeError<epsilon&&tendonError<epsilon);
    largestTendonErrorMm=Math.max(largestTendonErrorMm,tendonError*1000);
    largestHingeErrorMm=Math.max(largestHingeErrorMm,hingeError*1000);
  }
  const first=samples.find(row=>row.hits.length)??null;
  assert.deepEqual(study.firstFailure,first&&{angleDeg:first.angleDeg,hits:first.hits});
  assert(returnError<=epsilon&&donorZeroError<=epsilon);
  summary.sides[side]={samples:samples.length,clearSamplesDeg:study.clearSamplesDeg,firstFailure:study.firstFailure,
    largestHingeErrorMm,largestTendonErrorMm,returnError,donorZeroError,capturedAnglesDeg:study.capturedAnglesDeg};
}
writeFileSync(join(folder,'summary.json'),JSON.stringify(summary,null,2)+'\n');
console.log(JSON.stringify(summary));
