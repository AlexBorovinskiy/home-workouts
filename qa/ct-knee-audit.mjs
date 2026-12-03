import {ctKneePatellaSource, ctKneePose, ctKneeProfileRangeDeg} from './ct-knee-motion.mjs';

const sampleStepDeg = 1;
const radians = Math.PI / 180;
const matrixError = (a,b) => Math.max(...a.map((value,i) => Math.abs(value-b[i])));

function sampledClearIntervals(samples) {
  const regions = [];
  let open = null;
  for (const sample of samples) {
    if (sample.hits.length) {
      open = null;
    } else if (open) {
      open[1] = sample.angleDeg;
    } else {
      open = [sample.angleDeg,sample.angleDeg];
      regions.push(open);
    }
  }
  return regions;
}

export async function auditCtKnee(THREE, {referenceSequence, makeSide, measure, capture}) {
  const sides = {}, pictures = [];
  for (const side of ['r','l']) {
    const geometry = await makeSide(side);
    const {pivot,axis,femur,meshes,axisDifferenceDeg,sourceMaxFlexDeg} = geometry;
    function evaluate(angleDeg) {
      const pose = ctKneePose(THREE,{side,angleRad:angleDeg*radians,femur,pivot,axis});
      const {world,hits} = measure(geometry,pose);
      const axisAttachmentErrorMm = [-.025,.025].reduce((worst,length) => {
        const point = pivot.clone().addScaledVector(axis,length);
        return Math.max(worst,1000*point.clone().applyMatrix4(femur).distanceTo(point.applyMatrix4(pose.tibia)));
      },0);
      return {angleDeg,hits,world,axisAttachmentErrorMm,
        hingeCenterErrorMm:1000*pose.centerErrorM,
        tendonErrorMm:1000*pose.tendonLengthErrorM,
        tendonAnchorsM:{tibia:pose.tibialAnchor.toArray(),patella:pose.patellarAnchor.toArray()}};
    }
    const [start,end] = ctKneeProfileRangeDeg;
    const samples = [];
    for (let angle = start; angle <= end; angle += sampleStepDeg) {
      samples.push(evaluate(angle));
      if (angle % 10 === 0) await new Promise(resolve => setTimeout(resolve,0));
    }
    const first = samples[0], returned = evaluate(start);
    const worldError = (a,b) => Math.max(...Object.keys(meshes).map(kind => matrixError(a.world[kind],b.world[kind])));
    const fixedFemurError = Math.max(...samples.map(row => matrixError(row.world.femur,first.world.femur)));
    const returnError = worldError(first,returned);
    const donorZeroError = Math.max(...Object.keys(meshes).map(kind => matrixError(first.world[kind],meshes[kind].restToWorld)));
    if (Math.max(fixedFemurError,returnError,donorZeroError) > 1e-8 ||
        samples.some(row => Math.max(row.axisAttachmentErrorMm,row.hingeCenterErrorMm,row.tendonErrorMm) > 1e-6)) {
      throw Error('КТ-колено '+side+': нарушено замыкание или прикрепление');
    }
    const clearSamplesDeg = sampledClearIntervals(samples);
    const firstFailure = samples.find(sample => sample.hits.length) ?? null;
    const clearFromZeroDeg = clearSamplesDeg[0]?.[0] === 0 ? clearSamplesDeg[0][1] : null;
    const captureAngles = [...new Set([0,clearFromZeroDeg,firstFailure?.angleDeg,45,90,130]
      .filter(angle => Number.isInteger(angle)))].sort((a,b) => a-b);
    for (const angle of captureAngles) {
      const row = samples[angle];
      for (const view of ['front','side','oblique']) {
        pictures.push(await capture(geometry,row,view));
      }
    }
    sides[side] = {
      centerM:pivot.clone().applyMatrix4(femur).toArray(),
      axis:axis.clone().transformDirection(femur).toArray(),
      axisDifferenceDeg,sourceMaxFlexDeg,meshes,samples,clearSamplesDeg,clearFromZeroDeg,
      firstFailure:firstFailure ? {angleDeg:firstFailure.angleDeg,hits:firstFailure.hits} : null,
      capturedAnglesDeg:captureAngles,fixedFemurError,returnError,donorZeroError,
    };
  }
  return {pictures,ctKnee:{
    schema:'ct-isolated-knee-v1',
    referenceSequence,
    frame:'donor registered model, +X anterior, +Y superior, +Z right, metres; Three.js column-major matrices',
    profileRangeDeg:ctKneeProfileRangeDeg, sampleStepDeg, patellaSource:ctKneePatellaSource,
    scope:'Open chain, fixed femur. Intersections are BVH surface tests at integer degrees, not continuous or clinical clearance.',
    sides,
  }};
}
