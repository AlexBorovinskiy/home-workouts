// Frozen calculation profile from accepted CT QA run 45898035697.
// The sampled input interval describes the profile, not a physiological ROM.
export const ctKneeProfileRangeDeg = Object.freeze([0, 130]);
export const ctKneePatellaSource = 'qa-run-45898035697';

const tetherProfile = {
  r: {
    tub: [0.05314154910338986, -0.5128970040593189, 0.15078469777354686],
    inf: [0.07170525653769776, -0.4503999594196363, 0.13974557289405493],
    beta: [0, 4, 10, 14, 18, 22, 26, 30, 36, 42, 46, 50, 54, 58, 62, 66, 70, 74, 78, 82, 86, 90, 94, 100, 106, 112, 116],
    phi: [0, 4, 6, 10, 14, 18, 22, 24, 26, 28, 30, 32, 36, 40, 44, 48, 52, 56, 58, 62, 66, 70, 74, 76, 78, 80, 82]
  },
  l: {
    tub: [0.04564809120806807, -0.5071383750064776, -0.14321629615920115],
    inf: [0.06438352269374002, -0.44565026753929204, -0.13756893394629724],
    beta: [0, 4, 10, 16, 20, 24, 28, 32, 36, 40, 44, 48, 52, 56, 58, 62, 66, 70, 74, 78, 82, 86, 90, 96, 100, 106, 112],
    phi: [0, 4, 6, 6, 8, 12, 16, 20, 24, 28, 32, 36, 38, 42, 48, 52, 56, 58, 62, 64, 68, 72, 74, 76, 78, 80, 82]
  }
};

function about(THREE, center, axis, theta) {
  return new THREE.Matrix4().makeTranslation(...center.toArray())
    .multiply(new THREE.Matrix4().makeRotationAxis(axis, theta))
    .multiply(new THREE.Matrix4().makeTranslation(...center.clone().negate().toArray()));
}

function tetherAngles(angleRad, profile) {
  const deg = angleRad * 180 / Math.PI;
  const [min, max] = ctKneeProfileRangeDeg;
  if (!Number.isFinite(deg) || deg < min - 1e-6 || deg > max + 1e-6)
    throw Error('Колено вне диапазона профиля 0–130°: ' + deg.toFixed(2));
  const k = Math.max(0, Math.min(26, deg / 5));
  const i = Math.min(25, Math.floor(k)), w = k - i;
  const at = values => (values[i] * (1 - w) + values[i + 1] * w) * Math.PI / 180;
  return {beta: at(profile.beta), phi: at(profile.phi)};
}

/**
 * Place the patella using the calibrated tendon and an already placed tibia.
 * Inputs and outputs are transforms acting on donor reference coordinates in
 * metres (+X anterior, +Y superior, +Z right), with Three.js column-major matrices.
 */
export function ctPatellarTether(THREE, {side, angleRad, femur, tibia, axis}) {
  const profile = tetherProfile[side];
  if (!profile) throw Error('Неизвестная сторона колена: ' + side);
  const {beta, phi} = tetherAngles(angleRad, profile);
  const tubercle = new THREE.Vector3(...profile.tub);
  const inferiorPatella = new THREE.Vector3(...profile.inf);
  const tendon = inferiorPatella.clone().sub(tubercle);
  const tibialAnchor = tubercle.clone().applyMatrix4(tibia);
  const restTendonLengthM = tendon.length();
  const target = tibialAnchor.clone().add(
    tendon.clone().applyAxisAngle(axis, beta).transformDirection(femur).multiplyScalar(restTendonLengthM)
  );
  const patella = femur.clone().multiply(about(THREE, inferiorPatella, axis, phi));
  patella.premultiply(new THREE.Matrix4().makeTranslation(
    ...target.sub(inferiorPatella.clone().applyMatrix4(patella)).toArray()
  ));
  const patellarAnchor = inferiorPatella.clone().applyMatrix4(patella);
  return {patella, tibialAnchor, patellarAnchor, restTendonLengthM,
    tendonLengthErrorM: Math.abs(patellarAnchor.distanceTo(tibialAnchor) - restTendonLengthM)};
}

/** Independent condylar-axis flexion with coupled patella, relative to a given femur. */
export function ctKneeTibia(THREE, {angleRad, femur, pivot, axis}) {
  return femur.clone().multiply(about(THREE, pivot, axis, angleRad));
}

export function ctKneePose(THREE, {side, angleRad, femur, pivot, axis}) {
  const tibia = ctKneeTibia(THREE, {angleRad, femur, pivot, axis});
  const tether = ctPatellarTether(THREE, {side, angleRad, femur, tibia, axis});
  const center = pivot.clone().applyMatrix4(femur);
  const direction = axis.clone().transformDirection(femur);
  const tibialCenter = pivot.clone().applyMatrix4(tibia);
  return {tibia, ...tether, center, direction, centerErrorM: center.distanceTo(tibialCenter)};
}
