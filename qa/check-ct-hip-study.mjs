import assert from 'node:assert/strict';
import {readFileSync,writeFileSync} from 'node:fs';
import {join} from 'node:path';
import {Matrix4,Vector3} from '../opensim-lab/vendor/three-anatomy.mjs';

const [folder]=process.argv.slice(2);
if(!folder)throw Error('Pass the isolated-hip capture directory');
const report=JSON.parse(readFileSync(join(folder,'ct-hip.json'),'utf8'));
assert.equal(report.schema,'ct-isolated-hip-v1');
assert.deepEqual(report.sampledDegrees,[-25,100]);
assert.equal(report.sampleStepDeg,1);
const epsilon=1e-8;
const summary={referenceSequence:report.referenceSequence,sampledDegrees:report.sampledDegrees,sides:{}};
for(const side of ['r','l']){
  const study=report.sides[side];
  const {samples,centerM,axis,meshes,returnError,seatingThresholdMm}=study;
  assert.equal(samples.length,126);
  assert(seatingThresholdMm>0);
  for(const entry of Object.values(meshes))assert.match(entry.positionsSha256,/^[a-f0-9]{64}$/);
  const inverse=new Matrix4().fromArray(meshes.femur.restToWorld).invert();
  const pivot=new Vector3(...centerM),direction=new Vector3(...axis);
  const transverse=direction.clone().cross(new Vector3(1,0,0)).normalize();
  const rest=samples.find(row=>row.angleDeg===0);
  assert(Math.abs(direction.length()-1)<epsilon);
  let largestAnchorErrorMm=0;
  for(let i=0;i<samples.length;i++){
    const row=samples[i],expected=i-25;
    assert.equal(row.angleDeg,expected);
    assert.deepEqual(row.world.pelvis,rest.world.pelvis);
    assert.deepEqual(row.world.opposite,rest.world.opposite);
    const femur=new Matrix4().fromArray(row.world.femur).multiply(inverse);
    const fixed=pivot.clone().applyMatrix4(femur).distanceTo(pivot);
    const bent=transverse.clone().transformDirection(femur);
    const angle=Math.atan2(direction.dot(transverse.clone().cross(bent)),transverse.dot(bent));
    assert(Math.abs(angle-expected*Math.PI/180)<epsilon,`Incorrect sampled hip angle on ${side} at ${expected}`);
    assert(fixed<epsilon,`Femoral head moved from the fixed pelvic pivot on ${side}`);
    const reason=row.unresolved?'unresolved-intersection':row.opposite?'opposite-pelvis':
      row.maxRadiusMm!==null&&row.maxRadiusMm>seatingThresholdMm?'outside-head-radius':null;
    assert.equal(row.reason,reason);
    assert.equal(row.allowed,reason===null);
    largestAnchorErrorMm=Math.max(largestAnchorErrorMm,fixed*1000);
  }
  for(const [name,rows] of [['extension',samples.filter(row=>row.angleDeg<=0).reverse()],
    ['flexion',samples.filter(row=>row.angleDeg>=0)]]){
    const first=rows.find(row=>!row.allowed);
    assert.equal(study.firstFailure[name]?.angleDeg,first?.angleDeg);
    assert.equal(study.firstFailure[name]?.reason,first?.reason);
  }
  assert(returnError<=epsilon);
  summary.sides[side]={samples:samples.length,neutralConnectedDeg:study.neutralConnectedDeg,
    firstFailure:study.firstFailure,largestAnchorErrorMm,returnError,seatingThresholdMm,capturedAnglesDeg:study.capturedAnglesDeg};
}
writeFileSync(join(folder,'summary.json'),JSON.stringify(summary,null,2)+'\n');
console.log(JSON.stringify(summary));
