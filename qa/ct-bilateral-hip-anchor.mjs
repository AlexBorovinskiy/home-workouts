import {Matrix4,Quaternion,Vector3} from '../opensim-lab/vendor/three-anatomy.mjs';

const toleranceM=1e-10;
const bracketStepDeg=.25;

function rotationAt(center,direction,angleRad) {
  return new Matrix4().makeTranslation(center.x,center.y,center.z)
    .multiply(new Matrix4().makeRotationAxis(direction,angleRad))
    .multiply(new Matrix4().makeTranslation(-center.x,-center.y,-center.z));
}

/**
 * Close the two hip anchors of an already placed pair of tibiae.
 * Femur matrices act on donor-space points, ankle and foot inputs stay fixed.
 * The available symmetric knee adjustment is an explicit input to the search.
 * This only solves the shared rigid pelvis attachment.
 */
export function fitFixedFootHipAnchors({hipsM, legs, maxAddedKneeDeg}) {
  if(!Number.isFinite(maxAddedKneeDeg)||maxAddedKneeDeg<0)throw Error('Invalid knee adjustment bound');
  const sides=['r','l'];
  const anchors=sides.map(side=>new Vector3(...hipsM[side]));
  const origin=anchors[0].clone().add(anchors[1]).multiplyScalar(.5);
  const hipAxis=anchors[0].clone().sub(anchors[1]);
  const span=hipAxis.length();
  if(!Number.isFinite(span)||span<toleranceM)throw Error('Invalid donor hip span');
  const placements=sides.map(side=>{
    const {femurMatrix,kneeAxis}=legs[side];
    if(femurMatrix.length!==16||!femurMatrix.every(Number.isFinite)||
      [3,7,11].some(index=>Math.abs(femurMatrix[index])>1e-8)||Math.abs(femurMatrix[15]-1)>1e-8)
      throw Error('Invalid femur matrix');
    const center=new Vector3(...kneeAxis.centerM),direction=new Vector3(...kneeAxis.direction);
    const axisLength=direction.length();
    if(!center.toArray().every(Number.isFinite)||!Number.isFinite(axisLength)||Math.abs(axisLength-1)>1e-8)
      throw Error('Invalid posed knee axis');
    return {femur:new Matrix4().fromArray(femurMatrix),center,direction};
  });
  const measure=kneeDeg=>{
    // With the tibia fixed, positive knee flexion counter-rotates the femur.
    const radians=-kneeDeg*Math.PI/180;
    const femurs=placements.map(({femur,center,direction})=>rotationAt(center,direction,radians).multiply(femur.clone()));
    const observed=anchors.map((anchor,i)=>anchor.clone().applyMatrix4(femurs[i]));
    return {kneeDeg,femurs,observed,residualM:observed[0].distanceTo(observed[1])-span};
  };
  const initial=measure(0);
  let candidate=initial;
  let lower=initial;
  const probes=Math.ceil(maxAddedKneeDeg/bracketStepDeg);
  for(let i=1;Math.abs(candidate.residualM)>toleranceM&&i<=probes;i++){
    let upper=measure(Math.min(i*bracketStepDeg,maxAddedKneeDeg));
    if(Math.abs(upper.residualM)<=toleranceM){candidate=upper;break;}
    if(Math.sign(lower.residualM)===Math.sign(upper.residualM)){lower=upper;continue;}
    for(let k=0;k<48;k++){
      candidate=measure((lower.kneeDeg+upper.kneeDeg)/2);
      if(Math.abs(candidate.residualM)<=toleranceM)break;
      if(Math.sign(candidate.residualM)===Math.sign(lower.residualM))lower=candidate;
      else upper=candidate;
    }
    break;
  }
  if(Math.abs(candidate.residualM)>toleranceM)return {
    closed:false,startingHipSpanErrorMm:initial.residualM*1000,maxAddedKneeDeg,
  };

  const mid=candidate.observed[0].clone().add(candidate.observed[1]).multiplyScalar(.5);
  const targetAxis=candidate.observed[0].clone().sub(candidate.observed[1]);
  const quaternion=new Quaternion().setFromUnitVectors(hipAxis.normalize(),targetAxis.normalize());
  const pelvis=new Matrix4().makeRotationFromQuaternion(quaternion);
  pelvis.setPosition(mid.sub(origin.clone().applyMatrix4(pelvis)));
  const hipErrors=anchors.map((anchor,i)=>anchor.clone().applyMatrix4(pelvis).distanceTo(candidate.observed[i])*1000);
  return {
    closed:true,
    addedKneeDeg:candidate.kneeDeg,
    startingHipSpanErrorMm:initial.residualM*1000,
    finalHipSpanErrorMm:candidate.residualM*1000,
    hipAttachmentErrorsMm:Object.fromEntries(sides.map((side,i)=>[side,hipErrors[i]])),
    femurMatrices:Object.fromEntries(sides.map((side,i)=>[side,candidate.femurs[i].toArray()])),
    pelvisMatrix:pelvis.toArray(),
  };
}
