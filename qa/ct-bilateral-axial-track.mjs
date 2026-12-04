import {Matrix4} from '../opensim-lab/vendor/three-anatomy.mjs';

const spine = ['sacrum', 'lumbar5', 'lumbar4', 'lumbar3', 'lumbar2', 'lumbar1', 'thoracic12'];
const layoutTolerance = 1e-7;
const sameMatrix = (a, b, tolerance = 0) => a.length === 16 && b.length === 16 &&
  a.every((value, i) => Number.isFinite(value) && Math.abs(value - b[i]) <= tolerance);

function readKeys(keys, matrices) {
  if (!Array.isArray(keys) || keys.length !== matrices?.length || new Set(keys).size !== keys.length) {
    throw Error('Invalid CT matrix inventory');
  }
  return new Map(keys.map((key, index) => {
    const values = matrices[index];
    if (!Array.isArray(values) || !sameMatrix(values, values) ||
        [3, 7, 11].some(i => Math.abs(values[i]) > 1e-10) || Math.abs(values[15] - 1) > 1e-10) {
      throw Error('Invalid CT world matrix for ' + key);
    }
    const matrix = new Matrix4().fromArray(values);
    if (Math.abs(matrix.determinant()) < 1e-12) throw Error('Degenerate CT world matrix for ' + key);
    return [key, values];
  }));
}

export function extendCtBilateralAxialTrack({track, candidate, softContact}) {
  const standing = softContact.fit?.comparison;
  if (track.version !== 1 || candidate.rigReference !== track.rigReference ||
      softContact.rigReference !== track.rigReference || candidate.planeYM !== track.floorY ||
      standing?.floorY !== track.floorY || standing?.id !== 'soft-stance') {
    throw Error('The bilateral and plantar controls require the same CT reference, stance and floor');
  }
  const standingMatrices = readKeys(standing.meshKeys, standing.matrices);
  const keys = standing.meshKeys;
  const lowerKeys = new Set(track.meshKeys);
  const fixedFeet = [...candidate.footMeshKeys.r, ...candidate.footMeshKeys.l];
  if (new Set(fixedFeet).size !== 32 || !fixedFeet.every(key => lowerKeys.has(key))) {
    throw Error('The bilateral track requires all 32 fixed CT foot meshes');
  }
  const pelvisKeys = keys.filter(key => JSON.parse(key)[0] === 'CTPelvis');
  if (pelvisKeys.length !== 2 || !pelvisKeys.every(key => lowerKeys.has(key))) {
    throw Error('The shared pelvis requires both anchored CT hip bones');
  }
  for (const body of spine) {
    const matching = keys.filter(key => {
      const [group, , name] = JSON.parse(key);
      return group === 'CTNeck' && name === body;
    });
    if (matching.length !== 1 || lowerKeys.has(matching[0])) throw Error('Missing CT axial mesh ' + body);
  }

  const tested = new Map(candidate.samples.map(sample => [sample.ankleAdvanceDeg, sample]));
  const first = track.frames[0];
  const last = track.frames.at(-1);
  const neutral = tested.get(0);
  if (!neutral?.closed || first?.ankleAdvanceDeg !== 0 || last?.ankleAdvanceDeg !== 0) {
    throw Error('Missing completed bilateral standing and return');
  }
  const inverseNeutral = new Matrix4().fromArray(neutral.pelvisMatrix).invert();
  const scratch = new Matrix4();
  const frames = track.frames.map((frame, i) => {
    if (!Number.isFinite(frame.t) || (i > 0 && frame.t <= track.frames[i - 1].t)) {
      throw Error('Nonmonotonic bilateral track');
    }
    const sample = tested.get(frame.ankleAdvanceDeg);
    if (!sample?.closed) throw Error('Missing paired pelvis solution for angle ' + frame.ankleAdvanceDeg);
    const lower = readKeys(track.meshKeys, frame.matrices);
    for (const [key, values] of lower) {
      if (!standingMatrices.has(key) || (frame.ankleAdvanceDeg === 0 &&
          !sameMatrix(values, standingMatrices.get(key), layoutTolerance))) {
        throw Error('Bilateral and archived stance placements differ for ' + key);
      }
    }
    const rigid = new Matrix4().fromArray(sample.pelvisMatrix).multiply(inverseNeutral);
    if (fixedFeet.some(key => !sameMatrix(lower.get(key), standingMatrices.get(key)))) {
      throw Error('Fixed CT foot matrices changed in the bilateral track');
    }
    for (const key of pelvisKeys) {
      scratch.fromArray(standingMatrices.get(key)).premultiply(rigid);
      if (!sameMatrix(lower.get(key), scratch.elements, layoutTolerance)) {
        throw Error('Shared pelvis relative frame differs from ' + key);
      }
    }
    const matrices = keys.map(key => {
      if (lower.has(key)) return lower.get(key);
      const values = standingMatrices.get(key);
      return frame.ankleAdvanceDeg === 0 ? values : scratch.fromArray(values).premultiply(rigid).toArray();
    });
    return {t: frame.t, ankleAdvanceDeg: frame.ankleAdvanceDeg, lumbarFlexDeg: 0, matrices};
  });
  const ends = frames[0].matrices;
  if (ends.some((matrix, i) => !sameMatrix(matrix, frames.at(-1).matrices[i]))) {
    throw Error('The axial track does not return to exact standing');
  }
  return {
    version: 1, rigReference: track.rigReference, floorY: track.floorY, meshKeys: keys, frames,
  };
}
