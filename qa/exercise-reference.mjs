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

const direction = (a, b) => {
  if (!a || !b) return null;
  const delta = sub(b, a), length = Math.hypot(...delta);
  return length > 0 ? delta.map(value => value / length) : null;
};

// Scale root displacement once. Compare segment directions on the target
// lengths, so a different thigh-to-shank ratio cannot stretch the skeleton.
export function createMotionTargets(frames, setup) {
  const {root, segments, standingRigPoints, displacementScale} = setup;
  const standing = frames[0];
  if (standing?.phase !== 'standing' || !standing.markers[root]?.position ||
      !finiteVector(standingRigPoints[root], 3) ||
      !Number.isFinite(displacementScale) || displacementScale <= 0) {
    throw new Error('A standing root correspondence and explicit displacement scale are required');
  }
  const lengths = segments.map(([from, to]) => {
    if (!finiteVector(standingRigPoints[from], 3) || !finiteVector(standingRigPoints[to], 3)) {
      throw new Error('Missing rig segment endpoint: ' + from + '–' + to);
    }
    const length = Math.hypot(...sub(standingRigPoints[to], standingRigPoints[from]));
    if (length === 0) throw new Error('Degenerate rig segment: ' + from + '–' + to);
    return length;
  });
  const sourceRoot = standing.markers[root].position;
  return frames.map(frame => {
    const position = frame.markers[root]?.position;
    const rootTarget = position ? sub(position, sourceRoot).map((x, i) =>
      x * displacementScale + standingRigPoints[root][i]) : null;
    return {
      t: frame.t, phase: frame.phase, contacts: frame.contacts, root, rootTarget,
      segments: segments.map(([from, to], i) => ({
        from, to, length: lengths[i],
        unit: direction(frame.markers[from]?.position, frame.markers[to]?.position)
      }))
    };
  });
}

export function motionResidual(target, rigPoints) {
  const rootMm = target.rootTarget && rigPoints[target.root] ?
    sub(rigPoints[target.root], target.rootTarget).map(x => x * 1000) : null;
  const segments = target.segments.map(({from, to, unit, length}) => {
    const actual = direction(rigPoints[from], rigPoints[to]);
    const delta = unit && actual ? sub(actual, unit) : null;
    return {
      from, to,
      errorDeg: delta ? 2 * Math.asin(Math.min(1, Math.hypot(...delta) / 2)) * 180 / Math.PI : null,
      residualMm: delta ? delta.map(x => x * length * 1000) : null
    };
  });
  return {rootMm, segments, residual: [...(rootMm ?? []), ...segments.flatMap(s => s.residualMm ?? [])]};
}
