import {hipMotion} from './ct-pelvis-motion.mjs';

const degrees = [-25,100];
const radians = Math.PI / 180;
const flexionAxis = [0,0,1];

function firstFailure(rows) {
  const failed=rows.find(row=>!row.allowed);
  return failed?{angleDeg:failed.angleDeg,reason:failed.reason,maxRadiusMm:failed.maxRadiusMm,
    triangleHits:failed.triangleHits}:null;
}

export async function auditCtHip(THREE,{referenceSequence,makeSide,capture}) {
  const pictures=[],sides={};
  for(const side of ['r','l']){
    const geometry=await makeSide(side);
    const {pelvis,center,seatingThresholdMm,meshBase,meshes,query}=geometry;
    const axisVec=new THREE.Vector3(...flexionAxis);
    const pelvisCenter=center.clone().applyMatrix4(pelvis);
    const evaluate=angleDeg=>{
      const q=new THREE.Quaternion().setFromAxisAngle(axisVec,angleDeg*radians);
      const femur=hipMotion(THREE,pelvis,center,q);
      const decision=query.classify(q);
      return {angleDeg,...decision,anchorErrorMm:1000*pelvisCenter.distanceTo(center.clone().applyMatrix4(femur)),
        world:{pelvis:pelvis.clone().multiply(meshBase.pelvis).toArray(),
          opposite:pelvis.clone().multiply(meshBase.opposite).toArray(),femur:femur.multiply(meshBase.femur).toArray()}};
    };
    const samples=[];
    for(let angle=degrees[0];angle<=degrees[1];angle++){
      samples.push(evaluate(angle));
      if(angle%10===0)await new Promise(resolve=>setTimeout(resolve,0));
    }
    const zero=samples.find(row=>row.angleDeg===0),returned=evaluate(0);
    const returnError=Math.max(...Object.keys(zero.world).flatMap(kind=>zero.world[kind]
      .map((value,index)=>Math.abs(value-returned.world[kind][index]))));
    if(returnError>1e-8||samples.some(row=>row.anchorErrorMm>1e-6))
      throw Error('КТ-бедро '+side+': нарушено замыкание или прикрепление');
    const extension=firstFailure(samples.filter(row=>row.angleDeg<=0).reverse());
    const flexion=firstFailure(samples.filter(row=>row.angleDeg>=0));
    const neutralConnected=zero.allowed?[extension?extension.angleDeg+1:degrees[0],flexion?flexion.angleDeg-1:degrees[1]]:null;
    const angles=[...new Set([0,45,extension?.angleDeg,flexion?.angleDeg,...(neutralConnected??[])]
      .filter(angle=>Number.isInteger(angle)))].sort((a,b)=>a-b);
    for(const angle of angles){
      const row=samples[angle-degrees[0]];
      for(const view of ['front','side','oblique'])pictures.push(await capture(geometry,row,view));
    }
    sides[side]={
      centerM:pelvisCenter.toArray(),axis:axisVec.transformDirection(pelvis).toArray(),
      referenceCenterM:center.toArray(),seatingThresholdMm,meshes,samples,returnError,
      neutralConnectedDeg:neutralConnected,firstFailure:{extension,flexion},capturedAnglesDeg:angles
    };
  }
  return {pictures,ctHip:{schema:'ct-isolated-hip-v1',referenceSequence,sampledDegrees:degrees,sampleStepDeg:1,
    frame:'donor registered model, +X anterior, +Y superior, +Z right; metres, column-major matrices',
    scope:'Fixed pelvis, isolated sagittal hip flexion. Ranges refer to the current engineering femoral-head seating checks at the sampled angles.',
    sides}};
}
