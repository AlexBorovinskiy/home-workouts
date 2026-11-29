// Pelvis marker frame columns follow the anatomical right, anterior and
// superior directions used by the measured marker comparison.
function markerBasis(THREE, points) {
  if (points.some(point => !point)) return null;
  const [left, right, posteriorLeft, posteriorRight] = points.map(point =>
    new THREE.Vector3().fromArray(point));
  const lateral = right.clone().sub(left);
  const front = left.clone().add(right).sub(posteriorLeft).sub(posteriorRight);
  if (lateral.lengthSq() === 0 || front.lengthSq() === 0) return null;
  lateral.normalize();
  const up = lateral.clone().cross(front.normalize());
  if (up.lengthSq() < 1e-12) return null;
  up.normalize();
  return new THREE.Matrix4().makeBasis(lateral, up.clone().cross(lateral), up);
}

export function pelvisRotationTargets(THREE, frames, markerOrder, standingRigPoints) {
  const sourceBasis = frame => markerBasis(THREE, markerOrder.map(name => frame.markers[name]?.position));
  const sourceStanding = sourceBasis(frames[0]);
  const rigStanding = markerBasis(THREE, standingRigPoints);
  if (!sourceStanding || !rigStanding) throw new Error('Cannot construct both standing pelvis marker frames');

  const sourceInverse = sourceStanding.clone().transpose();
  const rigInverse = rigStanding.clone().transpose();
  return frames.map(frame => {
    const basis = sourceBasis(frame);
    // Express the source change in standing marker coordinates, then apply
    // it along the homologous standing axes of the CT pelvis.
    return basis && rigStanding.clone().multiply(sourceInverse).multiply(basis).multiply(rigInverse);
  });
}

function aroundPoint(rotation, pivot) {
  const offset = pivot.clone().sub(pivot.clone().applyMatrix4(rotation));
  return rotation.clone().setPosition(offset);
}

export function applySquatRoot(THREE, rig, joints, translation, pelvisPivot, leanRad,
  pelvisRotation, spinePivot = pelvisPivot) {
  const pelvis = new THREE.Matrix4().makeTranslation(...translation);
  if (pelvisRotation) pelvis.multiply(aroundPoint(pelvisRotation, pelvisPivot));

  const trunk = pelvis.clone().multiply(aroundPoint(new THREE.Matrix4().makeRotationZ(-leanRad), spinePivot));
  const bodyTransform = body =>
    /^(femur|tibia|patella|talus|calcn|toes)_[rl]$/.test(body) || body === 'pelvis' || body === 'sacrum' ?
      pelvis : trunk;
  for (const [body, matrix] of rig.moves) matrix.premultiply(bodyTransform(body));
  for (const {child, joint} of joints) rig.joints.get(joint)?.applyMatrix4(bodyTransform(child));
  rig.upper.premultiply(trunk);
  return rig;
}

export function hipMotion(THREE, pelvis, center, localRotation) {
  const local = new THREE.Matrix4().makeRotationFromQuaternion(localRotation);
  return pelvis.clone().multiply(aroundPoint(local, center));
}
