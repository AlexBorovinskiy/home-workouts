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

// Rebuild the thigh from each planted shin and the original knee hinge. A
// shared rigid pelvis can meet the resulting hips exactly once their span
// matches the registered span. Prefer the smallest nearby knee changes.
export function closePlantedKnees(THREE, {previousHips, legs}) {
  const originalVector = previousHips[1].clone().sub(previousHips[0]);
  const span = originalVector.length();
  const originalMiddle = previousHips[0].clone().lerp(previousHips[1], .5);
  let angles = legs.map(leg => leg.kneeDeg);
  const femurAt = (leg, angle) => leg.tibia.clone().multiply(leg.kneeAt(angle).invert());
  const evaluate = values => {
    const femurs = legs.map((leg, i) => femurAt(leg, values[i]));
    const hips = legs.map((leg, i) => leg.hip.clone().applyMatrix4(femurs[i]));
    return {femurs, hips, error: hips[0].distanceTo(hips[1]) - span};
  };
  const clip = (value, [min, max]) => Math.max(min, Math.min(max, value));
  let fit = evaluate(angles);
  for (let i = 0; i < 18 && Math.abs(fit.error) > 1e-12; i++) {
    const gradient = legs.map(({limits}, j) => {
      const shift = direction => angles.map((value, k) => k === j ? clip(value + direction * .002, limits) : value);
      const before = shift(-1), after = shift(1), delta = after[j] - before[j];
      if (delta === 0) return 0;
      const g = (evaluate(after).error - evaluate(before).error) / delta;
      if ((angles[j] <= limits[0] && fit.error * g > 0) || (angles[j] >= limits[1] && fit.error * g < 0)) return 0;
      return g;
    });
    const norm = gradient.reduce((sum, g) => sum + g*g, 0);
    if (norm < 1e-15) break;
    const next = angles.map((angle, j) => clip(angle - fit.error * gradient[j] / norm, legs[j].limits));
    const candidate = evaluate(next);
    if (Math.abs(candidate.error) >= Math.abs(fit.error)) break;
    angles = next;
    fit = candidate;
  }
  if (Math.abs(fit.error) > 1e-10) return null;
  const fittedVector = fit.hips[1].clone().sub(fit.hips[0]);
  const rotation = new THREE.Quaternion().setFromUnitVectors(originalVector.normalize(), fittedVector.normalize());
  const middle = fit.hips[0].clone().lerp(fit.hips[1], .5);
  const move = new THREE.Matrix4().makeRotationFromQuaternion(rotation)
    .setPosition(middle.clone().sub(originalMiddle.clone().applyQuaternion(rotation)));
  return {angles, hips: fit.hips, femurs: fit.femurs, pelvis: move,
    midpointDelta: middle.sub(originalMiddle), pelvisTurnDeg: degrees(rotation.angleTo(new THREE.Quaternion())),
    maxHipAnchorErrorM: Math.max(...previousHips.map((point, i) =>
      point.clone().applyMatrix4(move).distanceTo(fit.hips[i])))};
}
