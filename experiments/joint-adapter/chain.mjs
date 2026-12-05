import {Matrix4, Vector3} from './.inputs/baseline/opensim-lab/vendor/three-anatomy.mjs';
import {measurePose} from './landmarks.mjs';

const jointNames = ['talocrural', 'subtalar', 'midtarsal'];
const requiredBones = ['tibia', 'fibula', 'talus', 'calcaneus'];
const closingToleranceMm = 1e-5;
const up = new Vector3(0, 1, 0);
const radToDeg = 180 / Math.PI;
const mat = coefficients => new Matrix4().fromArray(coefficients);
const vec = point => new Vector3().fromArray(point);
const clamp = (x, [lo, hi]) => Math.max(lo, Math.min(hi, x));
const squaredNorm = x => x.reduce((sum, item) => sum + item * item, 0);

function footFrame(heel, foreMedial, foreLateral) {
  // Keep the constraint plane fixed to the archived standing landmarks.
  const forward = foreMedial.clone().add(foreLateral).multiplyScalar(.5).sub(heel);
  forward.addScaledVector(up, -forward.dot(up)).normalize();
  const lateral = forward.clone().cross(up).normalize();
  if (!forward.lengthSq()) throw Error('Degenerate plantar landmark frame');
  return {forward, lateral};
}

// At most three active variables. Solve the damped normal equations with
// pivoting so a locally dependent direction does not destabilize the sweep.
function linearSolve(rows, rhs) {
  const size = rhs.length;
  const system = rows.map((row, i) => [...row, rhs[i]]);
  for (let col = 0; col < size; col++) {
    let pivot = col;
    for (let row = col + 1; row < size; row++) {
      if (Math.abs(system[row][col]) > Math.abs(system[pivot][col])) pivot = row;
    }
    [system[col], system[pivot]] = [system[pivot], system[col]];
    const divisor = system[col][col];
    if (Math.abs(divisor) < 1e-18) return null;
    for (let j = col; j <= size; j++) system[col][j] /= divisor;
    for (let row = 0; row < size; row++) {
      if (row === col) continue;
      const multiple = system[row][col];
      for (let j = col; j <= size; j++) system[row][j] -= multiple * system[col][j];
    }
  }
  return system.map(row => row[size]);
}

export function fitChainResidual(residual, initial, bounds) {
  let x = initial.map((value, index) => clamp(value, bounds[index]));
  const active = bounds.flatMap(([lo, hi], index) => hi > lo ? [index] : []);
  let error = residual(x);
  let damping = 1e-6;
  for (let iteration = 0; active.length && iteration < 80 && squaredNorm(error) > 1e-20; iteration++) {
    const jacobian = active.map(index => {
      const above = x.slice(), below = x.slice();
      above[index] = clamp(x[index] + 1e-4, bounds[index]);
      below[index] = clamp(x[index] - 1e-4, bounds[index]);
      const p = residual(above), q = residual(below);
      return p.map((value, row) => (value - q[row]) / (above[index] - below[index]));
    });
    const product = (a, b) => a.reduce((sum, value, index) => sum + value * b[index], 0);
    const gram = jacobian.map((a, i) => jacobian.map((b, j) => product(a, b) + (i === j ? damping : 0)));
    const step = linearSolve(gram, jacobian.map(column => -product(column, error)));
    if (!step) break;
    const candidate = x.slice();
    active.forEach((index, i) => { candidate[index] = clamp(x[index] + step[i], bounds[index]); });
    const next = residual(candidate);
    if (squaredNorm(next) < squaredNorm(error)) {
      x = candidate;
      error = next;
      damping = Math.max(1e-12, damping / 3);
    } else {
      damping *= 10;
      if (damping > 1e9) break;
    }
  }
  return x;
}

function worldLandmarks(anatomy, standing) {
  if (anatomy.landmarksWorld) {
    return Object.fromEntries(['heel', 'mt1', 'mt5'].map(id => [id, vec(anatomy.landmarksWorld[id])]));
  }
  return Object.fromEntries(['heel', 'mt1', 'mt5'].map(id => {
    const {bone, local} = anatomy.landmarks[id];
    return [id, vec(local).applyMatrix4(standing[bone])];
  }));
}

export function createClosedChain({mechanism, side, anatomy}) {
  const zero = Object.fromEntries(Object.entries(anatomy.donorZero).map(([name, values]) => [name, mat(values)]));
  const standing = Object.fromEntries(Object.entries(anatomy.standing).map(([name, values]) => [name, mat(values)]));
  if (requiredBones.some(bone => !zero[bone]) || !standing.tibia || !standing.calcaneus) {
    throw Error('The chain requires original donor-zero and archived standing matrices');
  }
  const forefootKeys = Object.keys(zero).filter(name => !requiredBones.includes(name));
  const footAnchor = 'navicular';
  if (!forefootKeys.includes(footAnchor) || forefootKeys.some(name => !standing[name])) {
    throw Error('The chain must register the archived forefoot block');
  }
  const landmarks = worldLandmarks(anatomy, standing);
  const {forward, lateral} = footFrame(landmarks.heel, landmarks.mt1, landmarks.mt5);
  const {distal, proximal} = anatomy.tibiaLandmarks ?? {};
  if ([distal, proximal].some(point => point?.length !== 3 || !point.every(Number.isFinite))) {
    throw Error('The chain requires registered local ankle and knee centres');
  }
  const measure = matrices => {
    const metrics = measurePose(anatomy, matrices);
    const knee = vec(metrics.kneeWorldM);
    const ankle = vec(metrics.ankleWorldM);
    const shank = knee.clone().sub(ankle);
    return {
      ...metrics, knee, heelPoint: vec(metrics.plantarWorldM.heel),
      fixedFootShankInclinationDeg: Math.atan2(shank.dot(forward), shank.dot(up)) * radToDeg,
      fixedFootPlaneDeviationMm: knee.clone().sub(landmarks.heel).dot(lateral) * 1000,
    };
  };
  const target = measure(anatomy.standing);
  function pose(parameters, includeMatrices = false) {
    const [talocrural, subtalar, midtarsal] = parameters;
    const deltas = mechanism.pose({side, talocrural, subtalar, midtarsal});
    if (!deltas) throw Error('Mechanism rejected a requested pose within the comparison search');
    const movedForefoot = mat(deltas.forefoot).multiply(zero[footAnchor]);
    const parent = standing[footAnchor].clone().multiply(movedForefoot.clone().invert());
    const tibia = parent.clone().multiply(zero.tibia);
    const calcaneus = parent.clone().multiply(mat(deltas.calcaneus)).multiply(zero.calcaneus);
    const placement = {tibia: tibia.toArray(), calcaneus: calcaneus.toArray()};
    for (const {bone} of Object.values(anatomy.landmarks)) {
      if (bone !== 'calcaneus') placement[bone] = anatomy.standing[bone];
    }
    const result = measure(placement);
    if (includeMatrices) {
      result.matrices = {
        ...Object.fromEntries(forefootKeys.map(name => [name, anatomy.standing[name]])), ...placement,
        ...Object.fromEntries(['talus', 'fibula'].map(name =>
          [name, parent.clone().multiply(mat(deltas[name])).multiply(zero[name]).toArray()])),
      };
      const planted = parent.clone().multiply(movedForefoot);
      result.forefootMatrixError = Math.max(...planted.elements.map((value, index) =>
        Math.abs(value - standing[footAnchor].elements[index])));
    }
    return result;
  }
  return {pose, target, forward, lateral};
}

function samplingSteps(extent, increment) {
  const steps = [];
  for (let value = 0; value <= extent + 1e-12; value += increment) steps.push(Math.min(value, extent));
  if (extent - steps.at(-1) > 1e-9) steps.push(extent);
  return steps;
}

export async function solveClosedChain({
  mechanism, side, anatomy, geometry, stepDeg = 1, maxAdvanceDeg = 45,
  heelToleranceMm = closingToleranceMm,
}) {
  if (!(stepDeg > 0) || !Number.isFinite(stepDeg) || !(maxAdvanceDeg >= 0) || !Number.isFinite(maxAdvanceDeg) ||
      !Number.isFinite(heelToleranceMm) || heelToleranceMm < 0) {
    throw Error('Invalid closed-chain protocol');
  }
  const ranges = Object.fromEntries(jointNames.map(joint => [joint, mechanism.range(side, joint)]));
  if (jointNames.some(joint => ranges[joint]?.length !== 2 || !ranges[joint].every(Number.isFinite) || ranges[joint][1] < ranges[joint][0])) {
    throw Error('The mechanism must describe finite closed-chain search ranges');
  }
  const chain = createClosedChain({mechanism, side, anatomy});
  const standingBounds = jointNames.map(joint => ranges[joint]);
  const standing = fitChainResidual(
    angles => {
      const row = chain.pose(angles);
      const shankError = row.fixedFootShankInclinationDeg - chain.target.fixedFootShankInclinationDeg;
      const heelError = (row.heelPoint.y - chain.target.heelPoint.y) * 1000;
      return [shankError, heelError, (row.fixedFootPlaneDeviationMm - chain.target.fixedFootPlaneDeviationMm) / 10];
    },
    [20, 0, 0], standingBounds,
  );
  const initial = chain.pose(standing);
  const standShellShift = (initial.heelPoint.y - chain.target.heelPoint.y) * 1000;
  const standKneeDelta = initial.fixedFootPlaneDeviationMm - chain.target.fixedFootPlaneDeviationMm;
  const extent = Math.min(maxAdvanceDeg, ranges.talocrural[1] - standing[0]);
  const rows = [];
  const limits = {absoluteSignedZero: null, fittedStandingSigned: null, triangleClear: null};
  const failures = {};
  let correction = standing.slice(1);
  let referenceGaps;
  for (const ankleAdvanceDeg of samplingSteps(extent, stepDeg)) {
    const talocrural = standing[0] + ankleAdvanceDeg;
    const residual = values => {
      const p = chain.pose([talocrural, ...values]);
      return [(p.fixedFootPlaneDeviationMm - initial.fixedFootPlaneDeviationMm) / 10,
        (p.heelPoint.y - chain.target.heelPoint.y) * 1000];
    };
    if (ankleAdvanceDeg > 0) correction = fitChainResidual(residual, correction, [ranges.subtalar, ranges.midtarsal]);
    const p = chain.pose([talocrural, ...correction], true);
    const {matrices, knee, heelPoint, ...metrics} = p;
    const surfaces = await geometry.evaluate(matrices);
    const gaps = Object.values(surfaces.gapsMm);
    if (!gaps.length || gaps.some(value => !Number.isFinite(value)) ||
        typeof surfaces.anySurfaceIntersection !== 'boolean') throw Error('Incomplete CT pair geometry');
    referenceGaps ??= surfaces.gapsMm;
    const kneeTravel = knee.clone().sub(initial.knee);
    const heelChangeMm = (heelPoint.y - initial.heelPoint.y) * 1000;
    const kneePlaneChangeMm = metrics.fixedFootPlaneDeviationMm - initial.fixedFootPlaneDeviationMm;
    const geometryClear = !surfaces.anySurfaceIntersection;
    const heelErrorFromArchiveMm = (heelPoint.y - chain.target.heelPoint.y) * 1000;
    const constraints = Math.abs(kneePlaneChangeMm) <= closingToleranceMm &&
      Math.abs(heelErrorFromArchiveMm) <= heelToleranceMm;
    const row = {
      ankleAdvanceDeg, talocruralDeg: talocrural, subtalarDeg: correction[0], midtarsalDeg: correction[1],
      ...metrics, constraints, kneePlaneChangeMm, kneeForwardTravelMm: kneeTravel.dot(chain.forward) * 1000,
      heelHeightM: heelPoint.y, heelChangeMm, heelErrorFromArchiveMm,
      ...surfaces,
    };
    rows.push(row);
    const matches = {
      absoluteSignedZero: constraints && gaps.every(value => value >= 0),
      fittedStandingSigned: constraints && Object.entries(surfaces.gapsMm)
        .every(([name, value]) => value >= Math.min(0, referenceGaps[name])),
      triangleClear: constraints && geometryClear,
    };
    for (const name of Object.keys(limits)) {
      if (Object.hasOwn(failures, name)) continue;
      if (matches[name]) limits[name] = row;
      else failures[name] = row;
    }
    if (Object.keys(failures).length === Object.keys(limits).length && ankleAdvanceDeg > 0) break;
  }
  return {
    protocol: 'bounded', side, stepDeg, shankTargetDeg: chain.target.fixedFootShankInclinationDeg,
    standingShankErrorDeg: initial.fixedFootShankInclinationDeg - chain.target.fixedFootShankInclinationDeg,
    standingHeelErrorMm: standShellShift, standingKneePlaneErrorMm: standKneeDelta,
    ranges, closingToleranceMm, heelToleranceMm, limits, failures, rows,
  };
}
