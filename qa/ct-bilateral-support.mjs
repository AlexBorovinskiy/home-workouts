import {Matrix4, Vector3} from '../opensim-lab/vendor/three-anatomy.mjs';

const sides = ['r', 'l'];
const tolerance = 1e-9;
const proxyProfiles = [
  {id: 'lightUpper', upperWeight: .55, upperFraction: .50},
  {id: 'nominal', upperWeight: .60, upperFraction: .55},
  {id: 'heavyUpper', upperWeight: .65, upperFraction: .60},
];

function check(condition, message) {
  if (!condition) throw Error(message);
}

function vector(values) {
  check(values?.length === 3 && values.every(Number.isFinite), 'Invalid CT support point');
  return new Vector3(...values);
}

function matrix(values) {
  check(values?.length === 16 && values.every(Number.isFinite) &&
    [3, 7, 11].every(index => values[index] === 0) && values[15] === 1,
  'Invalid affine CT support transform');
  const transform = new Matrix4().fromArray(values);
  check(transform.determinant() > 0, 'Non-positive or singular CT support transform');
  return transform;
}

function checkRigid(transform) {
  const basis = [0, 4, 8].map(index => new Vector3().fromArray(transform.elements, index));
  check(basis.every((column, i) => basis.every((other, j) =>
    Math.abs(column.dot(other) - Number(i === j)) < tolerance)), 'CT support transport must be rigid');
  return transform;
}

function matrixError(a, b) {
  check(a?.length === 16 && b?.length === 16 && a.every(Number.isFinite) && b.every(Number.isFinite),
    'Missing CT mesh transform');
  return Math.max(...a.map((value, i) => Math.abs(value - b[i])));
}

function meshIndices(keys) {
  const indices = new Map(keys.map((key, index) => [key, index]));
  check(indices.size === keys.length, 'Duplicate CT mesh identifier');
  return indices;
}

// Same counterclockwise hull and inward edge margin as the standing audit.
function convexHull(points) {
  const sorted = points.slice().sort((a, b) => a[0] - b[0] || a[1] - b[1]);
  const turn = ([ax, az], [bx, bz], [cx, cz]) => (bx - ax) * (cz - az) - (bz - az) * (cx - ax);
  function half(vertices) {
    const chain = [];
    for (const point of vertices) {
      while (chain.length >= 2 && turn(chain.at(-2), chain.at(-1), point) <= 0) chain.pop();
      chain.push(point);
    }
    return chain.slice(0, -1);
  }
  return [...half(sorted), ...half(sorted.reverse())];
}

function marginMm(polygon, point) {
  check(polygon.length >= 3, 'Degenerate support polygon');
  return Math.min(...polygon.map(([ax, az], i) => {
    const [bx, bz] = polygon[(i + 1) % polygon.length];
    const dx = bx - ax, dz = bz - az;
    return 1000 * (dx * (point.z - az) - dz * (point.x - ax)) / Math.hypot(dx, dz);
  }));
}

function archivedShell(comparison) {
  const {active} = comparison.diagnostics;
  const patches = comparison.modes.compressed.map(patch => ({
    id: patch.id,
    points: patch.surfaceVerticesM.map(vector).filter(point =>
      Math.abs(point.y - comparison.floorY) * 1000 <= active.thresholdMm),
  })).filter(patch => patch.points.length);
  const polygon = convexHull(patches.flatMap(patch => patch.points.map(point => [point.x, point.z])));
  check(polygon.length === active.polygonXZ.length, 'Compressed support hull vertex count differs');
  const hullRebuildResidualMm = 1000 * Math.max(...polygon.map(([x, z], i) =>
    Math.hypot(x - active.polygonXZ[i][0], z - active.polygonXZ[i][1])));
  check(hullRebuildResidualMm < tolerance * 1000,
  'Compressed support hull differs from archived standing fit');
  check(patches.length === active.registeredPatchIds.length && patches.every((patch, i) =>
    patch.id === active.registeredPatchIds[i]), 'Active compressed patch IDs differ from archived standing fit');
  return {polygonXZ: active.polygonXZ, activePatchIds: patches.map(patch => patch.id),
    thresholdMm: active.thresholdMm, hullRebuildResidualMm};
}

function standingInputs(track, articulation, planted, hip, softStance) {
  check(track.version === 1 && track.rigReference &&
    [articulation.rigReference, planted.rigReference, hip.referenceSequence, softStance.rigReference]
      .every(reference => reference === track.rigReference), 'Mismatched CT support reference');
  const comparison = softStance.fit.comparison;
  check(comparison.diagnostics.passed && comparison.diagnostics.active.bilateralSupport &&
    comparison.diagnostics.id === softStance.fit.selected, 'Missing qualified bilateral soft stance');
  check(Number.isFinite(track.floorY) &&
    [articulation.planeYM, planted.planeYM, comparison.floorY].every(value => value === track.floorY),
  'Mismatched CT support plane');

  const archivedIndices = meshIndices(comparison.meshKeys);
  const fixedFootKeys = sides.flatMap(side => {
    const keys = articulation.footMeshKeys[side];
    check(keys.length === 16 && keys.join('\n') === planted.sides[side].footMeshKeys.join('\n'),
      'Foot inventory differs from the planted leg study');
    return keys;
  });
  const pelvisKeys = sides.map(side => {
    const file = hip.sides[side].meshes.pelvis.file;
    const matches = comparison.meshKeys.filter(key => {
      const [group, , body, , meshFile] = JSON.parse(key);
      return group === 'CTPelvis' && body === 'pelvis' && meshFile === file;
    });
    check(matches.length === 1, 'Missing archived CT hemipelvis ' + side);
    return matches[0];
  });
  const expectedKeys = sides.flatMap((side, i) => [...articulation.meshKeys[side], pelvisKeys[i]]);
  check(track.meshKeys.join('\n') === expectedKeys.join('\n'), 'Paired track mesh inventory differs');
  const pairedIndices = meshIndices(track.meshKeys);
  const fixedFootIndices = fixedFootKeys.map(key => {
    const index = pairedIndices.get(key);
    const archivedMatrix = comparison.matrices[archivedIndices.get(key)];
    check(matrixError(track.frames[0].matrices[index], archivedMatrix) === 0,
      'Fixed foot differs from the qualified archived standing matrix');
    return index;
  });
  const skullKeys = comparison.meshKeys.filter(key => {
    const [group, , body] = JSON.parse(key);
    return group === 'CTSkull' && body === 'skull';
  });
  check(skullKeys.length === 1, 'Missing or ambiguous archived CT skull');
  const skullKey = skullKeys[0];
  return {comparison, fixedFootIndices, skullKey, skullMatrix: comparison.matrices[archivedIndices.get(skullKey)]};
}

function assessPose({head, hip, legs, footMean, landmarkPolygon, shellPolygon}) {
  const proxies = proxyProfiles.map(({id, upperWeight, upperFraction}) => {
    const point = hip.clone().lerp(head, upperFraction).multiplyScalar(upperWeight);
    const legMass = (1 - upperWeight) / 2;
    for (const leg of legs) {
      point.addScaledVector(leg.hip.clone().lerp(leg.knee, .43), legMass * .70);
      point.addScaledVector(leg.knee.clone().lerp(leg.ankle, .43), legMass * .225);
    }
    // Both feet have the same weight. Their aggregate term equals the archived
    // mean of all six landmarks, including the inactive left first metatarsal.
    point.addScaledVector(footMean, 2 * legMass * .075);
    return {
      id, pointM: point.toArray(), landmarkMarginMm: marginMm(landmarkPolygon, point),
      compressedShellMarginMm: marginMm(shellPolygon, point),
    };
  });
  const worstLandmarkMarginMm = Math.min(...proxies.map(proxy => proxy.landmarkMarginMm));
  const worstCompressedShellMarginMm = Math.min(...proxies.map(proxy => proxy.compressedShellMarginMm));
  return {proxies, worstLandmarkMarginMm, worstCompressedShellMarginMm,
    withinBothPolygons: worstLandmarkMarginMm >= 0 && worstCompressedShellMarginMm >= 0};
}

/** Audit the existing engineering balance projections on the admitted paired CT track. */
export function auditCtBilateralSupport({track, articulation, planted, hip, softStance, wholeBodyTrack}) {
  const {comparison, fixedFootIndices, skullKey, skullMatrix} = standingInputs(track, articulation, planted, hip, softStance);
  const standing = comparison.diagnostics.checks.balance;
  const shell = archivedShell(comparison);
  const standingHead = vector(standing.head);
  const footMean = vector(standing.center);
  const hipReference = sides.map(side => vector(hip.sides[side].referenceCenterM));
  const candidates = new Map(articulation.samples.map(sample => [sample.ankleAdvanceDeg, sample]));
  const origin = candidates.get(0);
  check(origin?.closed && track.frames.length >= 3 && track.frames[0].ankleAdvanceDeg === 0 &&
    track.frames.every(({t, ankleAdvanceDeg}, i) => Number.isFinite(t) &&
      (i === 0 || t > track.frames[i - 1].t) && ankleAdvanceDeg === track.frames.at(-1 - i).ankleAdvanceDeg),
  'Paired support requires a closed accepted round trip');
  const inverseOrigin = checkRigid(matrix(origin.pelvisMatrix)).invert();
  const wholeBodyIndices = wholeBodyTrack && meshIndices(wholeBodyTrack.meshKeys);
  if (wholeBodyTrack) {
    check(wholeBodyTrack.version === 1 && wholeBodyTrack.rigReference === track.rigReference &&
      wholeBodyTrack.floorY === track.floorY && wholeBodyTrack.frames.length === track.frames.length &&
      wholeBodyIndices.has(skullKey) && track.meshKeys.every(key => wholeBodyIndices.has(key)),
    'Whole-body support track does not match the paired CT track');
    const skullIndex = wholeBodyIndices.get(skullKey);
    check(matrixError(wholeBodyTrack.frames[0].matrices[skullIndex],
      wholeBodyTrack.frames.at(-1).matrices[skullIndex]) === 0, 'Whole-body skull fails round-trip closure');
  }
  const inverseSkullMatrix = matrix(skullMatrix).invert();

  const samples = track.frames.map((frame, index) => {
    const {t, ankleAdvanceDeg} = frame;
    const candidate = candidates.get(ankleAdvanceDeg);
    check(candidate?.closed, 'Missing admitted bilateral support sample');
    const exactMatrices = sides.flatMap(side => [...candidate.sides[side].matrices, candidate.pelvisMatrices[side]]);
    check(frame.matrices.length === exactMatrices.length && frame.matrices.every((value, i) =>
      matrixError(value, exactMatrices[i]) === 0), 'Paired support sample differs from audited matrices');
    check(fixedFootIndices.every(i => matrixError(frame.matrices[i], track.frames[0].matrices[i]) === 0),
      'Fixed foot changed during bilateral support replay');
    const pelvis = checkRigid(matrix(candidate.pelvisMatrix));
    const wholeBodyFrame = wholeBodyTrack?.frames[index];
    let headDelta = pelvis.clone().multiply(inverseOrigin);
    if (wholeBodyFrame) {
      check(wholeBodyFrame.t === t && wholeBodyFrame.ankleAdvanceDeg === ankleAdvanceDeg &&
        wholeBodyFrame.matrices.length === wholeBodyTrack.meshKeys.length &&
        track.meshKeys.every((key, i) => matrixError(wholeBodyFrame.matrices[wholeBodyIndices.get(key)],
          frame.matrices[i]) === 0), 'Whole-body sample altered the paired ground chain');
      headDelta = matrix(wholeBodyFrame.matrices[wholeBodyIndices.get(skullKey)]).multiply(inverseSkullMatrix);
    }
    const head = standingHead.clone().applyMatrix4(checkRigid(headDelta));
    const hipCenter = hipReference[0].clone().add(hipReference[1]).multiplyScalar(.5).applyMatrix4(pelvis);
    const legs = sides.map((side, i) => {
      const history = planted.sides[side];
      const posed = history.samples.find(sample => sample.accepted &&
        sample.angleDeg === history.standingAnkleDeg + ankleAdvanceDeg);
      check(posed && posed.angleDeg === candidate.sides[side].ankleDeg, 'Missing validated knee and ankle sample');
      return {hip: hipReference[i].clone().applyMatrix4(pelvis),
        knee: vector(posed.kneeCenterM), ankle: vector(posed.ankleAxis.centerM)};
    });
    return {t, ankleAdvanceDeg, headM: head.toArray(), hipMidpointM: hipCenter.toArray(),
      ...assessPose({head, hip: hipCenter, legs, footMean,
        landmarkPolygon: standing.supportPolygonXZ, shellPolygon: shell.polygonXZ})};
  });
  const baseline = samples[0];
  const baselineErrors = baseline.proxies.map((proxy, i) => {
    const archived = standing.proxies[i], compressed = comparison.diagnostics.active.proxyMargins[i];
    check(archived.id === proxy.id && compressed.id === proxy.id, 'Archived support proxy IDs differ');
    return {id: proxy.id, pointResidualMm: vector(proxy.pointM).distanceTo(vector(archived.point)) * 1000,
      landmarkMarginResidualMm: Math.abs(proxy.landmarkMarginMm - archived.marginMm),
      compressedMarginResidualMm: Math.abs(proxy.compressedShellMarginMm - compressed.marginMm)};
  });
  check(baselineErrors.every(({pointResidualMm, landmarkMarginResidualMm, compressedMarginResidualMm}) =>
    Math.max(pointResidualMm, landmarkMarginResidualMm, compressedMarginResidualMm) < .000001),
  'Cannot reproduce the archived standing support proxy');
  return {
    schema: 'ct-bilateral-support-v1', rigReference: track.rigReference, standingId: softStance.fit.selected,
    floorYM: track.floorY, activeShell: shell, landmarkPolygonXZ: standing.supportPolygonXZ,
    upperBody: wholeBodyTrack ? 'supplied archived-skull-relative whole-body track' : 'archived standing skull carried by shared pelvis delta',
    scope: 'Quasi-static engineering projections against a fixed archived contact envelope. Contact forces, body mass distribution, friction, dynamic balance and clinical stability are outside this calculation.',
    baselineErrors, samples,
    minimumLandmarkMarginMm: Math.min(...samples.map(sample => sample.worstLandmarkMarginMm)),
    minimumCompressedShellMarginMm: Math.min(...samples.map(sample => sample.worstCompressedShellMarginMm)),
    firstOutside: samples.find(sample => !sample.withinBothPolygons)?.t ?? null,
  };
}
