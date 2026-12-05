import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {fileURLToPath} from 'node:url';
import {Matrix4, Vector3} from 'three';
import {createMechanisms, symmetricReferenceMatrix} from './adapter.mjs';
import {createClosedChain, solveClosedChain} from './chain.mjs';
import {createGeometryMetrics, mirrorGeometryPositions} from './geometry.mjs';
import {loadAdapterInputs, symmetricAnatomy} from './inputs.mjs';
import {measurePose} from './landmarks.mjs';
import {anatomicalAnkleProfile} from './.inputs/claude/experiments/ankle-recalibration/module/ct-ankle-anatomical.mjs';

const matrix = elements => new Matrix4().fromArray(elements);
const toSymmetric = matrix(symmetricReferenceMatrix);
const fromSymmetric = toSymmetric.clone().invert();
const sides = ['r', 'l'];
const tolerance = 1e-6;

function inDonorFrame(mechanism) {
  return {
    ...mechanism,
    pose(parameters) {
      const deltas = mechanism.pose(parameters);
      if (!deltas) return null;
      return Object.fromEntries(Object.entries(deltas).map(([bone, delta]) =>
        [bone, fromSymmetric.clone().multiply(matrix(delta)).multiply(toSymmetric).toArray()]));
    },
  };
}

function mirrorChecks(runs, mechanism, anatomy) {
  const {r, l} = runs;
  assert.equal(r.rows.length, l.rows.length);
  const deviations = {
    ankleAdvanceDeg: 0, shankAngleDeg: 0, kneeLateralMm: 0, shankLateralDeg: 0,
    signedGapMm: 0, limitShankAngleDeg: 0, determinant: 0,
  };
  const max = (key, value) => { deviations[key] = Math.max(deviations[key], Math.abs(value)); };
  for (const [index, row] of r.rows.entries()) {
    const mirror = l.rows[index];
    max('ankleAdvanceDeg', row.ankleAdvanceDeg - mirror.ankleAdvanceDeg);
    max('shankAngleDeg', row.shankInclinationDeg - mirror.shankInclinationDeg);
    max('kneeLateralMm', row.kneeLateralDeviationMm + mirror.kneeLateralDeviationMm);
    max('shankLateralDeg', row.shankLateralDeg + mirror.shankLateralDeg);
    for (const key of Object.keys(row.gapsMm)) max('signedGapMm', row.gapsMm[key] - mirror.gapsMm[key]);
    assert.deepEqual(row.triangleIntersections, mirror.triangleIntersections);
  }
  for (const key of Object.keys(r.limits)) {
    assert.equal(Boolean(r.limits[key]), Boolean(l.limits[key]));
    if (r.limits[key]) max('limitShankAngleDeg', r.limits[key].shankInclinationDeg - l.limits[key].shankInclinationDeg);
  }
  for (const side of sides) {
    for (const row of runs[side].rows) {
      const deltas = mechanism.pose({
        side, talocrural: row.talocruralDeg, subtalar: row.subtalarDeg, midtarsal: row.midtarsalDeg,
      });
      for (const pose of Object.values(deltas)) max('determinant', matrix(pose).determinant() - 1);
    }
  }
  for (const value of Object.values(deviations)) assert(value <= tolerance, 'Reflection parity outside tolerance');
  const invertedWinding = Object.fromEntries(Object.entries(anatomy.r.positions).map(([bone, positions]) =>
    [bone, mirrorGeometryPositions(positions, {reverseWinding: false})]));
  let windingRejection;
  assert.throws(() => createGeometryMetrics({positions: invertedWinding, donorZero: anatomy.l.donorZero}),
    error => {
      windingRejection = error.message;
      return /outward winding/.test(error.message);
    });
  return {tolerance, deviations, windingNegativeControl: windingRejection};
}

function probeMirrorGrid(mechanism, side, anatomy, geometry) {
  const chain = createClosedChain({mechanism, side, anatomy});
  const ranges = ['talocrural', 'subtalar', 'midtarsal'].map(joint => mechanism.range(side, joint));
  return Array.from({length: 13}, (_, index) => {
    const parameters = ranges.map(([low, high]) => low + (high - low) * (index / 12));
    const {matrices} = chain.pose(parameters, true);
    const {gapsMm, triangleIntersections} = geometry.evaluate(matrices);
    return {parameters, gapsMm, triangleIntersections};
  });
}

function compareHistorical(pinned, replayed, mechanisms) {
  const protocols = Object.fromEntries(Object.keys(pinned).filter(key => key.includes('_mortise')).map(key => {
    const expected = pinned[key].limit;
    const result = replayed[key].limit;
    const differenceDeg = result.shank_fwd - expected.shank_fwd;
    assert(Math.abs(differenceDeg) <= .05, 'Historical solver failed its published shank value');
    const side = key[0];
    const angles = {
      side, talocrural: result.rot, subtalar: result.phi, midtarsal: result.psi,
      mortise: key.endsWith('1.0'), standingRotationDeg: replayed[key].standing.rot,
    };
    return [key, {
      publishedShankInclinationDeg: expected.shank_fwd,
      replayedShankInclinationDeg: result.shank_fwd,
      differenceDeg,
      resultingTalocruralDeg: result.rot,
      resultingSubtalarDeg: result.phi,
      resultingMidtarsalDeg: result.psi,
      acceptedByDonorAdapter: Boolean(mechanisms['claude-donor'].pose(angles)),
      acceptedBySymmetricAdapter: Boolean(mechanisms['claude-symmetric'].pose(angles)),
      minimumSignedGapMm: Math.min(...['tibia', 'fibula', 'talus_calc', 'talus_nav', 'calc_cuboid', 'calc_nav',
        'calc_fibula'].map(bone => result[bone])),
    }];
  }));
  return {
    scope: 'Immutable Python symmetric_check.py and build_sym.py. Historical bounds and shank-axis definition.',
    pinnedReferenceShankInclinationDeg: 14.711,
    comparisonToleranceDeg: .05,
    protocols,
  };
}

const referenceReplay = process.argv[2] ??
  fileURLToPath(new URL('./.inputs/reference-replay/results/symmetric-chain.json', import.meta.url));
const [inputs, replayed] = await Promise.all([loadAdapterInputs(), readFile(referenceReplay, 'utf8').then(JSON.parse)]);
const mechanisms = createMechanisms(inputs.atlas);
const symmetric = mechanisms['claude-symmetric'];
const sameInputs = {...mechanisms, 'claude-symmetric': inDonorFrame(symmetric)};
const comparison = {}, geometryProtocols = {};
const rightHeelSensitivity = {
  side: 'r', heelToleranceMm: .5, mechanisms: {},
  scope: 'Heel-height observation sensitivity on the exact archived right forefoot. The knee closure and zero penetration thresholds stay strict.',
};
for (const side of sides) {
  const anatomy = inputs.sides[side];
  const geometry = createGeometryMetrics(anatomy);
  try {
    geometryProtocols[side] = geometry.describe();
    const calcaneusOrigin = new Vector3().setFromMatrixPosition(matrix(anatomy.standing.calcaneus));
    const forefootOrigin = new Vector3().setFromMatrixPosition(matrix(anatomy.standing.navicular));
    const heelAtDonorZero = new Vector3(...anatomy.landmarks.heel.local).applyMatrix4(matrix(anatomy.donorZero.calcaneus));
    const {centre, axis} = anatomicalAnkleProfile(side).midtarsal;
    comparison[side] = {archivedStanding: {...geometry.evaluate(anatomy.standing),
      landmarkMetrics: measurePose(anatomy, anatomy.standing),
      forefootCalcaneusOriginSeparationMm: forefootOrigin.distanceTo(calcaneusOrigin) * 1000,
      heelDistanceToClaudeMidtarsalAxisMm: heelAtDonorZero.sub(new Vector3(...centre))
        .cross(new Vector3(...axis).normalize()).length() * 1000}, mechanisms: {}};
    for (const [name, mechanism] of Object.entries(sameInputs)) {
      console.error('Identical donor inputs:', side, name);
      comparison[side].mechanisms[name] = await solveClosedChain({mechanism, side, anatomy, geometry});
    }
    if (side === rightHeelSensitivity.side) {
      for (const [name, mechanism] of Object.entries(sameInputs)) {
        console.error('Right heel sensitivity:', name);
        rightHeelSensitivity.mechanisms[name] = await solveClosedChain({
          mechanism, side, anatomy, geometry, heelToleranceMm: rightHeelSensitivity.heelToleranceMm,
        });
      }
    }
  } finally { geometry.dispose(); }
}

const mirroredAnatomy = symmetricAnatomy(inputs.sides.r, symmetricReferenceMatrix);
const mirroredRuns = {}, mirrorGrid = {};
for (const side of sides) {
  const anatomy = mirroredAnatomy[side];
  const geometry = createGeometryMetrics(anatomy);
  try {
    console.error('Right-derived symmetry control:', side);
    mirroredRuns[side] = await solveClosedChain({mechanism: symmetric, side, anatomy, geometry});
    mirrorGrid[side] = probeMirrorGrid(symmetric, side, anatomy, geometry);
  } finally { geometry.dispose(); }
}
const symmetry = mirrorChecks(mirroredRuns, symmetric, mirroredAnatomy);
let maximumGridGapDifferenceMm = 0;
for (const [index, row] of mirrorGrid.r.entries()) {
  const other = mirrorGrid.l[index];
  assert.deepEqual(row.parameters, other.parameters);
  for (const pair of Object.keys(row.gapsMm)) {
    maximumGridGapDifferenceMm = Math.max(maximumGridGapDifferenceMm, Math.abs(row.gapsMm[pair] - other.gapsMm[pair]));
  }
  assert.deepEqual(row.triangleIntersections, other.triangleIntersections);
}
assert(maximumGridGapDifferenceMm <= tolerance);
const historical = compareHistorical(inputs.benchmark, replayed, mechanisms);

console.log(JSON.stringify({
  schema: 'ct-joint-adapter-comparison-v1',
  rigReference: inputs.rigReference,
  inputs: {
    atlasSha256: 'f14ab3a97cd7adf035d8177727397bee6e1907ad86f68e03a3699db92f3fd2ba',
    standingSha256: '461f115e40c6066153e9171d3c9138d8641121de6adcaa41edd646352a89c701',
    plantarSha256: '8348f8fb97852e1669727176a075cc5c9763b12147b9d1112e06378e0b0686ff',
    meshCommit: 'b1b581763ff0e81d5fd57ceab7972d336b751d5d',
  },
  mechanismDescriptions: Object.fromEntries(Object.entries(mechanisms).map(([key, mechanism]) => [key, mechanism.describe()])),
  method: {
    comparison: 'Same archived forefoot, floor and landmarks per donor side for each mechanism. Symmetric deltas re-expressed in donor coordinates.',
    shank: 'Inclination of the registered knee-to-ankle line in the current foot sagittal plane, relative to floor up. The archived plane projection is reported separately for closure.',
    clinical: 'ANATOMY signed shank inclination plus pitch of the heel-to-mid-metatarsal line in its sagittal plane.',
    geometry: 'Signed nearest-vertex gap and independent BVH triangle-pair count, evaluated on the same poses.',
    strictLimit: 'Last contiguous pose from fitted standing at 1 degree input steps with closed geometric constraints and all signed gaps >= 0.',
    symmetricOnDonor: 'Negative control for transferring mirrored-right axes to the original donor bones, especially the unmatched left geometry.',
    symmetry: 'Right-derived mirrored anatomy in a separate control. Both meshes and poses are reflected.',
  },
  trainerMarkerProxyPeakDeg: {r: 37.24, l: 35.52,
    source: 'https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7422625289',
    scope: 'Marker-proxy values, distinct from these joint-centre angles.'},
  geometryProtocols, comparison, rightHeelSensitivity, symmetry: {...symmetry, runs: mirroredRuns,
    additionalPoseGrid: {sampledPerSide: mirrorGrid.r.length, maximumGridGapDifferenceMm, sides: mirrorGrid}}, historical,
}, null, 2));
