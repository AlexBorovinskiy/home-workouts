import {Matrix4, Vector3} from 'three';

const toDegrees = 180 / Math.PI;
const up = new Vector3(0, 1, 0);
const place = (p, elements) => new Vector3(...p).applyMatrix4(new Matrix4().fromArray(elements));

/** Identical geometry and angle definitions for all mechanism poses. */
export function measurePose(anatomy, matrices) {
  const ankle = place(anatomy.tibiaLandmarks.distal, matrices.tibia);
  const knee = place(anatomy.tibiaLandmarks.proximal, matrices.tibia);
  const pads = Object.fromEntries(Object.entries(anatomy.landmarks).map(([id, landmark]) =>
    [id, place(landmark.local, matrices[landmark.bone])]));
  const forward = pads.mt1.clone().add(pads.mt5).multiplyScalar(.5).sub(pads.heel);
  const anterior = forward.clone().projectOnPlane(up);
  if (anterior.lengthSq() < 1e-12 || knee.distanceToSquared(ankle) < 1e-12) {
    throw Error('Degenerate registered tibia or plantar line');
  }
  anterior.normalize();
  const lateral = anterior.clone().cross(up);
  const shank = knee.clone().sub(ankle);
  const shankInclinationDeg = Math.atan2(shank.dot(anterior), shank.dot(up)) * toDegrees;
  const plantarPitchDeg = Math.atan2(forward.dot(up), forward.dot(anterior)) * toDegrees;
  return {
    clinicalTibiaPlantarDeg: shankInclinationDeg + plantarPitchDeg,
    shankInclinationDeg,
    shankLateralDeg: Math.atan2(shank.dot(lateral), shank.dot(up)) * toDegrees,
    plantarPitchDeg,
    kneeLateralDeviationMm: 1000 * knee.clone().sub(pads.heel).dot(lateral),
    heelHeightMm: 1000 * (pads.heel.y - anatomy.floorY),
    plantarWorldM: Object.fromEntries(Object.entries(pads).map(([id, p]) => [id, p.toArray()])),
    kneeWorldM: knee.toArray(),
    ankleWorldM: ankle.toArray(),
  };
}
