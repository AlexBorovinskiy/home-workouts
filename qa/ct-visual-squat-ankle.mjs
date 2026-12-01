// Visual diagnostics use the CT hinge axis in the reference bone coordinates.
// Angles relative to that axis are model angles, with no clinical ROM mapping.
function rotationOf(THREE, matrix) {
  return new THREE.Quaternion().setFromRotationMatrix(
    new THREE.Matrix4().extractRotation(matrix)).normalize();
}

function relativeRotation(THREE, tibia, talus) {
  return rotationOf(THREE, tibia).invert().multiply(rotationOf(THREE, talus));
}

function unitAxis(axis) {
  if (!Number.isFinite(axis.lengthSq()) || axis.lengthSq() < 1e-12) {
    throw new Error('Invalid visual ankle axis');
  }
  return axis.clone().normalize();
}

function describe(THREE, rotation, axis) {
  const shiftedAxis = axis.clone().applyQuaternion(rotation);
  const axial = new THREE.Vector3(rotation.x, rotation.y, rotation.z).dot(axis);
  const raw = 2 * Math.atan2(axial, rotation.w);
  const toDeg = 180 / Math.PI;
  return {
    twistDeg: Math.atan2(Math.sin(raw), Math.cos(raw)) * toDeg,
    swingDeg: Math.atan2(shiftedAxis.clone().cross(axis).length(), shiftedAxis.dot(axis)) * toDeg,
  };
}

export function visualAnkleOrientation(THREE, tibia, talus, axis, standingRelative) {
  const unit = unitAxis(axis);
  const relative = relativeRotation(THREE, tibia, talus);
  const orientation = {ct: describe(THREE, relative, unit)};
  if (standingRelative) {
    const standing = rotationOf(THREE, standingRelative);
    orientation.standing = describe(THREE, standing, unit);
    orientation.travel = describe(THREE, relative.multiply(standing.invert()), unit);
  }
  return orientation;
}

// The same correction premultiplies femur, patella and tibia after knee flexion.
// A rotation about their hip–ankle chord retains the two end anchors and the
// configured knee hinge. The caller still checks contacts, knee direction and
// any new collisions across the complete motion.
export function visualAnkleRoll(THREE, {
  hip, ankle, knee, tibia, talus, axis, maxKneeShiftM, maxRollRad,
}) {
  if (![maxKneeShiftM, maxRollRad].every(limit => Number.isFinite(limit) && limit >= 0) ||
      maxRollRad > Math.PI) {
    throw new Error('Invalid visual ankle roll limits');
  }

  const chord = unitAxis(hip.clone().sub(ankle));
  const unit = unitAxis(axis);
  const tibialAxis = unit.clone().applyQuaternion(rotationOf(THREE, tibia));
  const talarAxis = unit.clone().applyQuaternion(rotationOf(THREE, talus));
  const tangent = chord.clone().cross(tibialAxis);
  const perpendicular = tibialAxis.clone().addScaledVector(chord, -tibialAxis.dot(chord));

  // Maximise the world-axis dot product. This is the minimum possible swing
  // for the given hip–ankle chord and knee displacement budget.
  const optimum = Math.atan2(tangent.dot(talarAxis), perpendicular.dot(talarAxis));
  const reach = knee.clone().sub(ankle).cross(chord).length();
  const displacementLimit = reach > 1e-9 ? 2 * Math.asin(Math.min(1, maxKneeShiftM / (2 * reach))) : Math.PI;
  const limit = Math.min(maxRollRad, displacementLimit);
  const rollRad = THREE.MathUtils.clamp(optimum, -limit, limit);
  const rotation = new THREE.Matrix4().makeRotationAxis(chord, rollRad);
  rotation.setPosition(ankle.clone().sub(ankle.clone().applyMatrix4(rotation)));

  return {
    rotation,
    rollRad,
    kneeShift: knee.clone().applyMatrix4(rotation).sub(knee),
    before: describe(THREE, relativeRotation(THREE, tibia, talus), unit),
    after: describe(THREE, relativeRotation(THREE, tibia.clone().premultiply(rotation), talus), unit),
  };
}
