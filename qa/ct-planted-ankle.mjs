import {
  ctAnkleProfile, ctCalibratedSubtalarMotion, ctSubtalarProfile, ctTalocruralMotion,
} from './ct-ankle-motion.mjs';

const rad = Math.PI / 180;
const degrees = radians => radians / rad;
const angleStepDeg = .25;

// With one joint fixed, the quaternion dot product for the remaining hinge is
// a sinusoid in half the hinge angle. Compare both bounds and its exact peak.
function closestHingeAngle(rotation, axis, [min, max]) {
  const projection = rotation.x * axis.x + rotation.y * axis.y + rotation.z * axis.z;
  const halfAngle = Math.atan2(projection, rotation.w);
  let best = {angle: min, dot: 0};
  for (const angle of [min, max, degrees(2 * halfAngle), degrees(2 * (halfAngle - Math.PI)),
    degrees(2 * (halfAngle + Math.PI))]) {
    if (angle < min || angle > max) continue;
    const dot = Math.abs(rotation.w * Math.cos(angle * rad / 2) + projection * Math.sin(angle * rad / 2));
    if (dot > best.dot) best = {angle, dot};
  }
  return best;
}

export function fitPlantedCtAnkle(THREE, {side, tibia, calcaneus, subtalarRange, subtalarAt}) {
  const ankleRange = ctAnkleProfile(side).range;
  const subtalar = ctSubtalarProfile(side);
  const range = subtalarRange ?? subtalar.range;
  const moveSubtalar = subtalarAt ?? (angle => ctCalibratedSubtalarMotion(THREE, side, angle));
  const axis = new THREE.Vector3().fromArray(subtalar.axis).normalize();
  const relative = tibia.clone().invert().multiply(calcaneus);
  const target = new THREE.Quaternion().setFromRotationMatrix(relative).normalize();
  let best = {dot: -1};
  for (let ankleDeg = ankleRange[0]; ankleDeg <= ankleRange[1]; ankleDeg += angleStepDeg) {
    const ankle = ctTalocruralMotion(THREE, side, ankleDeg).delta;
    const afterAnkle = new THREE.Quaternion().setFromRotationMatrix(ankle).invert().multiply(target);
    const {angle: subtalarDeg, dot} = closestHingeAngle(afterAnkle, axis, range);
    if (dot > best.dot) best = {dot, ankleDeg, subtalarDeg, ankle};
  }
  const hindfoot = moveSubtalar(best.subtalarDeg);
  const fittedTalus = calcaneus.clone().multiply(hindfoot.clone().invert());
  const fittedTibia = fittedTalus.clone().multiply(best.ankle.clone().invert());
  const fit = new THREE.Quaternion().setFromRotationMatrix(best.ankle.clone().multiply(hindfoot)).normalize();
  const rotationErrorDeg = degrees(target.angleTo(fit));
  // Moving the sampled ankle angle by half a step can change orientation by
  // at most that amount. The other angle was optimized continuously.
  return {ankleDeg: best.ankleDeg, subtalarDeg: best.subtalarDeg,
    rotationErrorDeg, rotationLowerBoundDeg: Math.max(0, rotationErrorDeg - angleStepDeg / 2),
    tibia: fittedTibia, talus: fittedTalus};
}
