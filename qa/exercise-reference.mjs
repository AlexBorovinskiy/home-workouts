// exercise-reference-v1 draft 0.1. Map declared homologous markers before IK.
const finiteVector = (values, size) =>
  Array.isArray(values) && values.length === size && values.every(Number.isFinite);
const dot = (a, b) => a.reduce((sum, x, i) => sum + x * b[i], 0);
const sub = (a, b) => a.map((x, i) => x - b[i]);

export function readReference(document, channelMap, {metric = true} = {}) {
  const {coordinates, frames, schemaVersion} = document;
  const {rotationRowMajor: rotation, translationM: translation} = coordinates?.sourceToCanonical ?? {};
  if (schemaVersion !== '0.1' || coordinates?.units !== 'm' || coordinates.timeUnits !== 's' ||
      coordinates.handedness !== 'right' || !coordinates.axes ||
      ['x', 'y', 'z'].some(axis => typeof coordinates.axes[axis] !== 'string' || !coordinates.axes[axis]) ||
      !finiteVector(rotation, 9) || !finiteVector(translation, 3)) {
    throw new Error('Expected documented metric axes and a source-to-canonical transform');
  }
  if (metric && coordinates.calibration?.scaleKnown !== true) {
    throw new Error('Unknown scale prevents a metric rig comparison');
  }
  const rows = Array.from({length: 3}, (_, i) => rotation.slice(i * 3, i * 3 + 3));
  const [a, b, c] = rows;
  const det = dot(a, [b[1]*c[2]-b[2]*c[1], b[2]*c[0]-b[0]*c[2], b[0]*c[1]-b[1]*c[0]]);
  if (Math.abs(det - 1) > 1e-5 ||
      rows.some((row, i) => rows.some((other, j) => Math.abs(dot(row, other) - Number(i === j)) > 1e-5))) {
    throw new Error('Canonical rotation must be proper and orthonormal');
  }
  if (!Array.isArray(frames) || !frames.length) throw new Error('Reference contains no frames');
  let previous = -Infinity;
  return frames.map(({t, phase, markers, contacts}) => {
    if (!Number.isFinite(t) || t <= previous) throw new Error('Timestamps must strictly increase');
    previous = t;
    const mapped = Object.fromEntries(Object.entries(channelMap).map(([role, id]) => {
      const marker = markers?.[id];
      const position = marker?.position ?? null;
      const confidence = marker?.confidence ?? null;
      const occluded = marker?.occluded ?? null;
      if (position !== null && !finiteVector(position, 3)) throw new Error('Invalid marker ' + id);
      if (confidence !== null && (!Number.isFinite(confidence) || confidence < 0 || confidence > 1)) {
        throw new Error('Invalid confidence for ' + id);
      }
      if (occluded !== null && typeof occluded !== 'boolean') throw new Error('Invalid occlusion for ' + id);
      return [role, {
        position: position && occluded !== true ? rows.map((row, i) => dot(row, position) + translation[i]) : null,
        confidence, occluded
      }];
    }));
    return {t, phase, markers: mapped, contacts};
  });
}

// Forward is fixed from the standing foot in each aligned stream.
// All four channel roles must refer to explicitly homologous landmarks.
export function shankInclinationChanges(frames) {
  const point = (frame, role) => frame?.markers?.[role]?.position;
  const standing = frames.find(frame => frame.phase === 'standing');
  const heel = point(standing, 'heel'), toe = point(standing, 'toe');
  const forward = heel && toe ? sub(toe, heel) : null;
  const length = forward ? Math.hypot(forward[0], forward[2]) : 0;
  const incline = frame => {
    const knee = point(frame, 'knee'), ankle = point(frame, 'ankle');
    if (!knee || !ankle || !length) return null;
    const [x, y, z] = sub(knee, ankle);
    const sagittal = (x * forward[0] + z * forward[2]) / length;
    return Math.hypot(sagittal, y) ? Math.atan2(sagittal, y) * 180 / Math.PI : null;
  };
  const baseline = incline(standing);
  return frames.map(frame => {
    const angle = incline(frame);
    return {t: frame.t, changeDeg: angle === null || baseline === null ? null : angle - baseline};
  });
}
