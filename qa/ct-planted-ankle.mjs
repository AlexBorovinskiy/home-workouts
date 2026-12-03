import {
  ctAnkleProfile, ctCalibratedSubtalarMotion, ctSubtalarProfile, ctTalocruralMotion,
} from './ct-ankle-motion.mjs';

const rad = Math.PI / 180;
const degrees = radians => radians / rad;
const angleStepDeg = .25;

// All matrices move the same registered reference geometry. Hold the
// calcaneus in world space and solve the adjacent rigid segments upstream.
export function solveFixedFootCtLeg(THREE, {side, plantedCalcaneus, ankleDeg, subtalarDeg, kneeDelta}) {
  const ankle = ctTalocruralMotion(THREE, side, ankleDeg);
  const subtalar = ctCalibratedSubtalarMotion(THREE, side, subtalarDeg);
  if (!ankle || !subtalar) return null;
  const talus = plantedCalcaneus.clone().multiply(subtalar.clone().invert());
  const tibia = talus.clone().multiply(ankle.delta.clone().invert());
  const femur = tibia.clone().multiply(kneeDelta.clone().invert());
  return {calcaneus: plantedCalcaneus.clone(), talus, tibia, femur, ankle, subtalar};
}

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
  const originalAxis = originalVector.normalize();
  const originalMiddle = previousHips[0].clone().lerp(previousHips[1], .5);
  const initialAngles = legs.map(leg => leg.kneeDeg);
  const femurAt = (leg, angle) => leg.tibia.clone().multiply(leg.kneeAt(angle).invert());
  const evaluate = values => {
    const femurs = legs.map((leg, i) => femurAt(leg, values[i]));
    const hips = legs.map((leg, i) => leg.hip.clone().applyMatrix4(femurs[i]));
    return {angles: values, femurs, hips, error: hips[0].distanceTo(hips[1]) - span};
  };
  const clip = (value, [min, max]) => Math.max(min, Math.min(max, value));
  const derivative = angles => legs.map(({limits}, j) => {
      const shift = direction => angles.map((value, k) => k === j ? clip(value + direction * .002, limits) : value);
      const before = shift(-1), after = shift(1), delta = after[j] - before[j];
      return delta === 0 ? 0 : (evaluate(after).error - evaluate(before).error) / delta;
  });
  function project(seed) {
    let fit = evaluate(seed);
    for (let i = 0; i < 18 && Math.abs(fit.error) > 1e-12; i++) {
      const {angles,error} = fit;
      const gradient = derivative(angles).map((g,j) => {
        const [min,max] = legs[j].limits;
        return (angles[j] <= min && error*g > 0) || (angles[j] >= max && error*g < 0) ? 0 : g;
      });
      const norm = gradient.reduce((sum, g) => sum + g*g, 0);
      if (norm < 1e-15) break;
      const next = angles.map((angle, j) => clip(angle - error*gradient[j]/norm, legs[j].limits));
      const candidate = evaluate(next);
      if (Math.abs(candidate.error) >= Math.abs(error)) break;
      fit = candidate;
    }
    return Math.abs(fit.error) <= 1e-10 ? fit : null;
  }
  const pelvisPose = fit => {
    const axis = fit.hips[1].clone().sub(fit.hips[0]).normalize();
    const turnDeg = degrees(Math.atan2(axis.clone().cross(originalAxis).length(), axis.dot(originalAxis)));
    const middle = fit.hips[0].clone().lerp(fit.hips[1], .5);
    const shiftMm = middle.distanceTo(originalMiddle)*1000;
    const score = fit.angles.reduce((sum,angle,i) => sum + (angle-initialAngles[i])**2, turnDeg**2 + (shiftMm*.1)**2);
    return {axis, turnDeg, middle, score};
  };
  let fit = project(initialAngles);
  if (!fit) return null;
  let pose = pelvisPose(fit);
  let step = Math.max(...fit.angles.map((angle,i) => Math.abs(angle-initialAngles[i])));
  // Search along the one free combination of knee angles while preserving
  // the exact hip span. The score discourages unnecessary pelvis rotation.
  for (let i = 0; i < 18 && step > 1e-6; i++) {
    const [a,b] = derivative(fit.angles), norm = Math.hypot(a,b);
    if (norm < 1e-8) break;
    const tangent = [b/norm,-a/norm];
    const trials = [-1,1].map(sign => project(fit.angles.map((angle,j) => clip(angle+sign*step*tangent[j],legs[j].limits))))
      .filter(Boolean).map(candidate => ({candidate, pose: pelvisPose(candidate)})).sort((x,y) => x.pose.score-y.pose.score);
    if (trials[0]?.pose.score < pose.score - 1e-12) {
      fit = trials[0].candidate;
      pose = trials[0].pose;
    } else step /= 2;
  }
  const rotation = new THREE.Quaternion().setFromUnitVectors(originalAxis, pose.axis);
  const {middle} = pose;
  const move = new THREE.Matrix4().makeRotationFromQuaternion(rotation)
    .setPosition(middle.clone().sub(originalMiddle.clone().applyQuaternion(rotation)));
  return {angles: fit.angles, hips: fit.hips, femurs: fit.femurs, pelvis: move,
    midpointDelta: middle.sub(originalMiddle), pelvisTurnDeg: pose.turnDeg,
    maxHipAnchorErrorM: Math.max(...previousHips.map((point, i) =>
      point.clone().applyMatrix4(move).distanceTo(fit.hips[i])))};
}
