import {visualSquatMeshKey} from './ct-visual-squat-orbit.mjs';

const spine = ['sacrum', 'lumbar5', 'lumbar4', 'lumbar3', 'lumbar2', 'lumbar1', 'thoracic12'];
const hips = [['pelvis_r', 'R', 'HIP_RIGHT.stl'], ['pelvis_l', 'L', 'HIP_LEFT.stl']];
const pairSpecs = [
  ...spine.slice(1).map((child, i) => ({bones: [spine[i], child], joint: 'intervertebral'})),
  ...hips.map(([name]) => ({bones: ['sacrum', name], joint: 'sacroiliac'})),
  {bones: ['pelvis_r', 'pelvis_l'], joint: 'pubic-symphysis'},
];

export function findAxialMeshes(meshes) {
  function one(name, accept) {
    const matches = meshes.filter(mesh => mesh.isMesh && accept(mesh.userData));
    if (matches.length !== 1) throw Error('Missing or ambiguous registered axial mesh ' + name);
    return [name, {mesh: matches[0], key: visualSquatMeshKey(matches[0])}];
  }
  return new Map([
    ...spine.map(body => one(body, data => data.group === 'CTNeck' && data.body === body)),
    ...hips.map(([name, side, file]) => one(name, data =>
      data.group === 'CTPelvis' && data.body === 'pelvis' && data.side === side && data.file === file)),
  ]);
}

function prepareTrack(THREE, track, entries) {
  if (track?.version !== 1 || !track.rigReference ||
      !Array.isArray(track.meshKeys) || new Set(track.meshKeys).size !== track.meshKeys.length ||
      !Array.isArray(track.frames) || !track.frames.length) {
    throw Error('Expected a registered axial CT replay with unique mesh keys');
  }
  const slots = [...entries].map(([name, {key}]) => {
    const index = track.meshKeys.indexOf(key);
    if (index < 0) throw Error('Missing exact axial CT track key ' + key);
    return [name, index];
  });
  let priorTime = -Infinity;
  return track.frames.map(({t, matrices, ankleAdvanceDeg, lumbarFlexDeg}) => {
    if (!Number.isFinite(t) || t <= priorTime || matrices?.length !== track.meshKeys.length) {
      throw Error('Incomplete axial CT replay at time ' + t);
    }
    priorTime = t;
    const world = new Map(slots.map(([name, index]) => {
      const elements = matrices[index];
      if (elements?.length !== 16 || !elements.every(Number.isFinite) ||
          [3, 7, 11].some(i => Math.abs(elements[i]) > 1e-10) || Math.abs(elements[15] - 1) > 1e-10) {
        throw Error('Invalid affine matrix for axial bone ' + name);
      }
      const matrix = new THREE.Matrix4().fromArray(elements);
      if (Math.abs(matrix.determinant()) < 1e-12) throw Error('Singular matrix for axial bone ' + name);
      return [name, matrix];
    }));
    return {t, ankleAdvanceDeg, lumbarFlexDeg, world};
  });
}

async function hashPositions(mesh) {
  const {array, count} = mesh.geometry.getAttribute('position');
  const bytes = await crypto.subtle.digest('SHA-256', array);
  return {
    positionCount: count,
    positionsSha256: Array.from(new Uint8Array(bytes), x => x.toString(16).padStart(2, '0')).join(''),
  };
}

function linesSummary(THREE, lines) {
  const bounds = new THREE.Box3();
  for (const point of lines.segments) bounds.expandByPoint(point);
  return {
    triangleHits: lines.hits,
    segmentCount: lines.segments.length / 2,
    coplanarOrDegenerate: lines.coplanar,
    truncated: lines.truncated,
    segmentBoundsWorldMm: bounds.isEmpty() ? null : {
      min: bounds.min.toArray().map(value => value * 1000),
      max: bounds.max.toArray().map(value => value * 1000),
    },
  };
}

function compareHits(current, baseline) {
  const previous = new Map(baseline.map(row => [row.pair, row]));
  return {
    added: current.filter(row => row.hit && !previous.get(row.pair).hit).map(row => row.pair),
    cleared: current.filter(row => !row.hit && previous.get(row.pair).hit).map(row => row.pair),
    changedIntersectingTriangleCounts: current.flatMap(row => {
      const old = previous.get(row.pair);
      return row.hit && old.hit && row.triangleHits !== old.triangleHits ? [{
        pair: row.pair, before: old.triangleHits, after: row.triangleHits,
        truncated: old.truncated || row.truncated,
      }] : [];
    }),
  };
}

/**
 * Audit the exact registered axial meshes in a shared-pelvis replay. The
 * standing and frame-matched rigid comparisons report triangle surface
 * crossings. Intersection segments localize the crossings. They do not
 * measure cartilage clearance, penetration depth or force.
 *
 * buildTree(mesh) returns a disposable geometry with boundsTree.
 * testPair(treeA, treeB, worldA, worldB) returns a crossing boolean.
 * locateDepth(treeA, treeB, inverse(worldA) * worldB, worldA) returns
 * the scene's segment, triangle count, coplanarity and truncation fields.
 */
export async function auditCtBilateralAxialSurfaces({
  THREE, meshes, tracks, buildTree, testPair, locateDepth, captureSegments,
}) {
  const entries = findAxialMeshes(meshes);
  const rigid = prepareTrack(THREE, tracks.rigid, entries);
  const flexed = tracks.flexed && prepareTrack(THREE, tracks.flexed, entries);
  if (flexed && (tracks.flexed.rigReference !== tracks.rigid.rigReference ||
      flexed.length !== rigid.length || flexed.some((frame, i) =>
        frame.t !== rigid[i].t || frame.ankleAdvanceDeg !== rigid[i].ankleAdvanceDeg))) {
    throw Error('Rigid and lumbar CT replays must share sample times and shank angles');
  }

  const registrations = Object.fromEntries(await Promise.all([...entries].map(async ([name, {key, mesh}]) =>
    [name, {key, ...await hashPositions(mesh)}])));
  const trees = new Map();
  try {
    for (const [name, {mesh}] of entries) trees.set(name, buildTree(mesh));
    const standing = rigid[0].world;
    const referenceRelatives = pairSpecs.map(({bones: [a, b]}) =>
      standing.get(a).clone().invert().multiply(standing.get(b)));

    function auditFrame({t, ankleAdvanceDeg, lumbarFlexDeg, world}) {
      const pairs = pairSpecs.map(({bones: [a, b], joint}, i) => {
        const treeA = trees.get(a), treeB = trees.get(b);
        const worldA = world.get(a), worldB = world.get(b);
        const relative = worldA.clone().invert().multiply(worldB);
        const forward = testPair(treeA, treeB, worldA, worldB);
        const reverse = testPair(treeB, treeA, worldB, worldA);
        const hit = forward || reverse;
        const maxRelativeMatrixErrorFromStanding = Math.max(...relative.elements.map((value, j) =>
          Math.abs(value - referenceRelatives[i].elements[j])));
        const localization = hit && (forward
          ? locateDepth(treeA, treeB, relative, worldA)
          : locateDepth(treeB, treeA, worldB.clone().invert().multiply(worldA), worldB));
        if (localization && captureSegments) captureSegments(t, a + '–' + b, localization.segments);
        return {
          pair: a + '–' + b, bones: [a, b], joint, hit, directionDisagrees: forward !== reverse,
          maxRelativeMatrixErrorFromStanding,
          ...localization && linesSummary(THREE, localization),
        };
      });
      return {t, ankleAdvanceDeg, lumbarFlexDeg, pairs};
    }

    async function auditTrack(frames, baseline, matchedRigid) {
      const result = [];
      for (const [i, frame] of frames.entries()) {
        const sample = auditFrame(frame);
        result.push({
          ...sample,
          relativeToStanding: compareHits(sample.pairs, baseline),
          ...matchedRigid && {relativeToRigid: compareHits(sample.pairs, matchedRigid[i].pairs)},
        });
        await new Promise(resolve => setTimeout(resolve, 0));
      }
      return result;
    }

    const baseline = auditFrame(rigid[0]).pairs;
    const rigidResult = await auditTrack(rigid, baseline);
    const flexedResult = flexed && await auditTrack(flexed, baseline, rigidResult);
    return {
      schema: 'ct-bilateral-axial-surface-v1',
      rigReference: tracks.rigid.rigReference,
      scope: 'Selected registered CT axial surfaces. Crossings at archived standing are recorded separately. No clinical limit or continuous-motion certification.',
      pairTestsPerFrame: pairSpecs.length,
      directedCastsPerFrame: 2 * pairSpecs.length,
      registrations,
      baseline,
      tracks: {rigid: rigidResult, ...flexedResult && {flexed: flexedResult}},
    };
  } finally {
    for (const tree of trees.values()) {
      tree.boundsTree = null;
      tree.dispose();
    }
  }
}
