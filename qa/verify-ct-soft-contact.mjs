import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFileSync} from "node:fs";
import {pathToFileURL} from "node:url";

const epsilonM = 1e-8;
const padLimits = {
  heel: {bone: "CALCANEUS", thicknessMm: [12, 14, 20], maxCompression: .50},
  mt1: {bone: "METATARSAL_1", thicknessMm: [12, 15, 18], maxCompression: .45},
  mt5: {bone: "METATARSAL_5", thicknessMm: [7.4, 10.4, 13.4], maxCompression: .45}
};

function assertClose(actual, expected, message, epsilon = epsilonM) {
  assert(Number.isFinite(actual) && Math.abs(actual - expected) <= epsilon,
    `${message}: expected ${expected}, got ${actual}`);
}

function assertPointClose(actual, expected, message) {
  assert.equal(actual.length, 3, message);
  for (let axis = 0; axis < 3; axis++) {
    assertClose(actual[axis], expected[axis], `${message}, axis ${axis}`);
  }
}

// This replay uses the source affine columns directly, independent of the contact evaluator.
function affine(matrix, [x, y, z], homogeneous) {
  const [a, b, c, , d, e, f, , g, h, i, , j, k, l] = matrix;
  return [
    a*x + d*y + g*z + j*homogeneous,
    b*x + e*y + h*z + k*homogeneous,
    c*x + f*y + i*z + l*homogeneous
  ];
}

function checkGaps(stats, points, floor, label) {
  const gaps = points.map(([, y]) => (y - floor)*1000);
  const min = Math.min(...gaps);
  assertClose(stats.minGapMm, min, `${label}, smallest signed gap`);
  assertClose(stats.maxGapMm, Math.max(...gaps), `${label}, largest signed gap`);
  assertClose(stats.positiveGapMm, Math.max(0, min), `${label}, positive gap`);
  assertClose(stats.penetrationMm, Math.max(0, -min), `${label}, penetration depth`);
  assert.equal(stats.penetrationVertexCount, gaps.filter(gap => gap < -1e-6).length,
    `${label}, penetration count`);
  return min;
}

const centroid = points => [0, 1, 2].map(axis =>
  points.reduce((total, point) => total + point[axis], 0)/points.length);

function adjustedMatrix(raw, scale) {
  const result = raw.slice();
  for (let column = 0; column < 3; column++) {
    for (let row = 0; row < 4; row++) result[column*4 + row] /= scale[column];
  }
  return result;
}

function verifyPatchGeometry(region) {
  const {id, vertices, triangles, normal, meshScale, centerLocalM} = region;
  assert.equal(meshScale.length, 3, `${id} source geometry scale`);
  assert(meshScale.every(scale => Number.isFinite(scale) && scale > 0),
    `${id} source geometry scale`);
  assertPointClose(centerLocalM, centroid(vertices), `${id} local centroid`);
  assert(triangles.length >= 3, `${id} original mesh triangles`);
  const weighted = [0, 0, 0];
  let twiceArea = 0;
  for (const triangle of triangles) {
    assert.equal(triangle.length, 3, `${id} triangle vertex count`);
    const [a, b, c] = triangle.map(index => {
      assert(Number.isInteger(index) && index >= 0 && index < vertices.length,
        `${id} triangle vertex index`);
      return vertices[index];
    });
    const [ux, uy, uz] = b.map((coordinate, axis) => coordinate - a[axis]);
    const [vx, vy, vz] = c.map((coordinate, axis) => coordinate - a[axis]);
    const cross = [uy*vz - uz*vy, uz*vx - ux*vz, ux*vy - uy*vx];
    const area = Math.hypot(...cross);
    assert(area > 0, `${id} degenerate triangle`);
    twiceArea += area;
    for (let axis = 0; axis < 3; axis++) weighted[axis] += cross[axis];
  }
  const length = Math.hypot(...weighted);
  assert(length > 0, `${id} ambiguous aggregate normal`);
  assertPointClose(normal, weighted.map(value => value/length), `${id} area-weighted normal`);
  assertClose(region.patchAreaMm2, twiceArea*500000, `${id} patch area`);
  assert.match(region.sourcePositionsSha256, /^[0-9a-f]{64}$/, `${id} mesh position digest`);
  const restMatrix = adjustedMatrix(region.originalRestToWorld, meshScale);
  for (let i = 0; i < restMatrix.length; i++) {
    assertClose(region.restToWorld[i], restMatrix[i], `${id} rest transform index ${i}`);
  }
}

export function verifyPairedContacts(regions, pose, standing = null, donorThicknessMm = null) {
  assert(Number.isFinite(pose.floorY), `${pose.id} floor in metres`);
  assert.equal(pose.meshKeys.length, pose.matrices.length, `${pose.id} mesh count`);
  const matrices = new Map(pose.meshKeys.map((key, index) => [key, pose.matrices[index]]));
  assert.equal(matrices.size, pose.meshKeys.length, `${pose.id} duplicate mesh keys`);
  assert.equal(regions.length, 6, "Expected heel, MT1 and MT5 on each side");
  assert.equal(new Set(regions.map(region => region.id)).size, 6, "Duplicate regions");
  const seen = new Set();
  for (const {id, region: role, side, bone, thickness, maxCompression, normal, vertices} of regions) {
    const pad = padLimits[role];
    assert(pad && ["r", "l"].includes(side), `Unknown plantar region ${side}/${role}`);
    const [library, , , boneSide, name] = JSON.parse(bone);
    const sideName = side === "r" ? "RIGHT" : "LEFT";
    assert.equal(library, "CTLower", "Plantar anchors must come from the current CT donor");
    assert.equal(boneSide, side.toUpperCase());
    assert.equal(name, `${pad.bone}_${sideName}.stl`,
      "The skin thickness must be referenced to the named bone, without adding sesamoid thickness");
    seen.add(`${side}/${role}`);
    if (donorThicknessMm) {
      assertClose(thickness*1000, donorThicknessMm[id], `${id} fixed donor thickness`);
    } else {
      assert(thickness*1000 >= pad.thicknessMm[0] - epsilonM &&
        thickness*1000 <= pad.thicknessMm[2] + epsilonM, `${side}/${role} thickness outside sensitivity interval`);
    }
    assertClose(maxCompression, pad.maxCompression, `${side}/${role} compression cap`);
    assert.equal(normal.length, 3, `${side}/${role} normal dimension`);
    assertClose(Math.hypot(...normal), 1, `${side}/${role} normal length`);
    assert(vertices.length >= 3 && vertices.every(point => point.length === 3 && point.every(Number.isFinite)),
      `${side}/${role} local vertices`);
  }
  assert.equal(seen.size, 6, "Expected three distinct pad regions on each side");

  const gapsMm = {};
  const centroids = {};
  const floorFitBoundsMm = [];
  for (const mode of ["bone", "unloaded", "compressed"]) {
    const reported = pose.modes[mode];
    const rows = new Map(reported.map(row => [row.id, row]));
    assert.equal(rows.size, 6, `${pose.id}/${mode} region count`);
    assert.equal(reported.length, rows.size, `${pose.id}/${mode} duplicate region`);
    gapsMm[mode] = {};
    centroids[mode] = {surface: {}, bone: {}};
    for (const region of regions) {
      const {id, bone, normal, vertices, thickness, maxCompression, meshScale} = region;
      const label = `${pose.id}/${mode}/${id}`;
      const row = rows.get(id);
      assert(row, `${label} region missing`);
      assert.equal(row.meshKey, bone, `${label} bone changed`);
      assert.equal(row.side, region.side, `${label} side changed`);
      assert.equal(row.region, region.region, `${label} region changed`);
      const raw = matrices.get(bone);
      assert(raw?.length === 16 && raw.every(Number.isFinite), `${label} matrix missing or invalid`);
      const matrix = adjustedMatrix(raw, meshScale);
      const reportedMatrix = pose.regionContactMatrices[bone];
      assert.equal(reportedMatrix.length, matrix.length, `${label} contact transform shape`);
      for (let i = 0; i < matrix.length; i++) {
        assertClose(reportedMatrix[i], matrix[i], `${label} contact transform index ${i}`);
      }
      assert([3, 7, 11].every(index => Math.abs(matrix[index]) <= epsilonM), `${label} is not affine`);
      assertClose(matrix[15], 1, `${label} affine scale`);
      assert(Number.isFinite(row.compression) && row.compression >= 0 &&
        row.compression <= maxCompression, `${label} compression outside sensitivity interval`);
      if (mode !== "compressed") assertClose(row.compression, 0, `${label} ${mode} compression`);

      const remaining = mode === "bone" ? 0 : thickness*(1 - row.compression);
      assertClose(row.thicknessMm, remaining*1000, `${label} remaining thickness`);
      const normalWorld = affine(matrix, normal, 0);
      assert(normalWorld[1] < 0, `${label} normal is not plantar in posed coordinates`);
      const points = vertices.map(point => affine(matrix, point, 1));
      const surface = points.map(point => point.map((value, axis) => value + remaining*normalWorld[axis]));
      assert.equal(row.boneVerticesM.length, points.length, `${label} bone sample count`);
      assert.equal(row.surfaceVerticesM.length, surface.length, `${label} surface sample count`);
      for (let i = 0; i < points.length; i++) {
        assertPointClose(row.boneVerticesM[i], points[i], `${label} bone point ${i}`);
        assertPointClose(row.surfaceVerticesM[i], surface[i], `${label} surface point ${i}`);
      }
      checkGaps(row.bone, points, pose.floorY, `${label} bone`);
      gapsMm[mode][id] = checkGaps(row.soft, surface, pose.floorY, `${label} surface`);
      const boneCenter = centroid(points), softCenter = centroid(surface);
      centroids[mode].bone[id] = boneCenter;
      centroids[mode].surface[id] = softCenter;
      assertPointClose(row.boneCenterM, boneCenter, `${label} bone centroid`);
      assertPointClose(row.centerM, softCenter, `${label} surface centroid`);
      assertClose(row.boneDriftMm, standing ? planarMovementMm(boneCenter, standing.centroids[mode].bone[id]) : 0,
        `${label} bone centroid drift`);
      assertClose(row.driftMm, standing ? planarMovementMm(softCenter, standing.centroids[mode].surface[id]) : 0,
        `${label} surface centroid drift`);
      if (mode === "compressed") {
        const height = Math.min(...points.map(point => point[1]));
        floorFitBoundsMm.push([
          (height + thickness*normalWorld[1] - pose.floorY)*1000,
          (height + thickness*(1 - maxCompression)*normalWorld[1] - pose.floorY)*1000
        ]);
      }
    }
  }
  // These are additional independent bounds, not force-bearing areas or gate overrides.
  const lower = Math.max(...floorFitBoundsMm.map(([min]) => min));
  const upper = Math.min(...floorFitBoundsMm.map(([, max]) => max));
  return {
    gapsMm, centroids,
    commonFloorOffsetMm: [lower, upper],
    minimumRemainingGapMm: Math.max(0, lower - upper)
  };
}

export function verifyOriginalMatrices(pose, original) {
  const matrices = new Map(original.meshKeys.map((key, index) => [key, original.matrices[index]]));
  assert.equal(pose.meshKeys.length, matrices.size, `${pose.id} comparison mesh count`);
  for (let i = 0; i < pose.meshKeys.length; i++) {
    assert.deepEqual(pose.matrices[i], matrices.get(pose.meshKeys[i]),
      `${pose.id}, source matrix changed for ${pose.meshKeys[i]}`);
  }
}

function planarMovementMm(point, origin) {
  return 1000*Math.hypot(point[0] - origin[0], point[2] - origin[2]);
}

function verifySensitivity(regions, pose, result, thresholds) {
  const profiles = ["thin", "nominal", "thick"];
  const heel = [0, .2, .4, .5], forefoot = [0, .15, .30, .45];
  const keys = new Set(profiles.flatMap(profile => heel.flatMap(h => forefoot.map(f => `${profile}/${h}/${f}`))));
  for (const trial of pose.sensitivity) {
    const key = `${trial.id}/${trial.heel}/${trial.forefoot}`;
    assert(keys.delete(key), `${pose.id} duplicate or unknown sensitivity case ${key}`);
    assert.equal(trial.patches.length, regions.length, `${pose.id}/${key} patch count`);
    const gaps = regions.map(region => {
      const {id, bone, normal} = region;
      const t0 = padLimits[region.region].thicknessMm[profiles.indexOf(trial.id)];
      const c = region.region === "heel" ? trial.heel : trial.forefoot;
      const normalWorld = affine(pose.regionContactMatrices[bone], normal, 0);
      const gap = result.gapsMm.bone[id] + t0*(1 - c)*normalWorld[1];
      const patch = trial.patches.find(row => row.id === id);
      assertClose(patch.minGapMm, gap, `${pose.id}/${key}/${id} signed gap`);
      assertClose(patch.penetrationMm, Math.max(0, -gap), `${pose.id}/${key}/${id} penetration`);
      return gap;
    });
    const gap = Math.max(0, ...gaps);
    const penetration = Math.max(0, -Math.min(...gaps));
    assertClose(trial.maxGapMm, gap, `${pose.id}/${key} worst gap`);
    assertClose(trial.maxPenetrationMm, penetration, `${pose.id}/${key} worst penetration`);
    assert.equal(trial.supportPass, gap <= thresholds.gapMm && penetration <= thresholds.penetrationMm,
      `${pose.id}/${key} support indicator`);
  }
  assert.equal(keys.size, 0, `${pose.id} missing sensitivity cases`);
}

function verifyFitSupport(pose, thresholds) {
  const {active, checks, fullBoneFloor, gates} = pose.diagnostics;
  const rows = pose.modes.compressed;
  const onFloor = ({surfaceVerticesM}) => surfaceVerticesM.filter(([, y]) =>
    Math.abs(y - pose.floorY)*1000 <= active.thresholdMm);
  const activeRows = rows.filter(row => onFloor(row).length);
  assert.deepEqual(active.registeredPatchIds, activeRows.map(row => row.id), `${pose.id} active contact patches`);
  const contacts = activeRows.flatMap(row => onFloor(row)).map(([x, , z]) => [x, z]);
  const bilateralSupport = ["r", "l"].every(side => activeRows.some(row => row.side === side && row.region === "heel") &&
    activeRows.some(row => row.side === side && row.region !== "heel"));
  assert.equal(active.bilateralSupport, bilateralSupport, `${pose.id} bilateral active support`);
  assert.equal(gates.bilateralSupport, bilateralSupport, `${pose.id} bilateral support gate`);
  const polygon = active.polygonXZ;
  let worst = null;
  if (polygon.length >= 3) {
    for (const [x, z] of polygon) {
      assert(contacts.some(point => Math.hypot(x - point[0], z - point[1]) <= epsilonM),
        `${pose.id} support polygon contains a vertex which lacks contact`);
    }
    const distance = ([x, z]) => Math.min(...polygon.map(([ax, az], i) => {
      const [bx, bz] = polygon[(i + 1) % polygon.length];
      return 1000*((bx - ax)*(z - az) - (bz - az)*(x - ax))/Math.hypot(bx - ax, bz - az);
    }));
    assert(contacts.every(point => distance(point) >= -epsilonM),
      `${pose.id} support polygon omits a contact point`);
    const margins = checks.balance.proxies.map(({id, point}) => {
      const margin = distance([point[0], point[2]]);
      assertClose(active.proxyMargins.find(item => item.id === id).marginMm, margin,
        `${pose.id} ${id} active projection margin`);
      return margin;
    });
    worst = Math.min(...margins);
    assertClose(active.worstMarginMm, worst, `${pose.id} worst active margin`);
  } else {
    assert.equal(active.worstMarginMm, null, `${pose.id} no nondegenerate support polygon`);
  }
  assert.equal(gates.activeBalance, worst !== null && worst >= 0);
  assert.equal(gates.boneFloor, Object.values(fullBoneFloor).every(row => row.minGapMm >= -thresholds.penetrationMm));
  assert.equal(gates.supportProximity, rows.every(row =>
    row.soft.minGapMm <= thresholds.gapMm && row.soft.penetrationMm <= thresholds.penetrationMm));
}

function verifyMotion(regions, fit, calibration) {
  const {motion, comparison} = fit;
  if (!motion?.frames?.length) return;
  const allowedSubtalar = comparison.diagnostics.calibrationModel === "nominal" ?
    calibration.nominalRanges : calibration.historicalRanges;
  const {frames} = motion;
  let standing;
  for (const [index, frame] of frames.entries()) {
    const label = `motion frame ${index}`;
    assert(frame.accepted && Object.values(frame.gates).every(Boolean), `${label} failed an acceptance gate`);
    const transforms = new Map(frame.track.meshKeys.map((key, i) => [key, frame.track.matrices[i]]));
    const footprints = {};
    for (const region of regions) {
      const {id, bone, meshScale, normal, thickness, vertices, maxCompression} = region;
      const row = frame.regionChecks.find(candidate => candidate.id === id);
      assert(row.compression >= 0 && row.compression <= maxCompression, `${label}/${id} compression range`);
      const matrix = adjustedMatrix(transforms.get(bone), meshScale);
      const drop = affine(matrix, normal, 0).map(v => v*thickness*(1 - row.compression));
      const at = vertices.map(vertex => affine(matrix, vertex, 1));
      const floor = comparison.floorY;
      const minBone = Math.min(...at.map(([, y]) => y - floor))*1000;
      const gap = minBone + drop[1]*1000;
      const soft = at.map(vertex => vertex.map((v, i) => v + drop[i]));
      footprints[id] = soft;
      assertClose(row.gapMm, gap, `${label}/${id} soft gap`);
      assertClose(row.penetrationMm, Math.max(0, -gap), `${label}/${id} soft penetration`);
      assertClose(row.boneGapMm, minBone, `${label}/${id} bone gap`);
      const drift = standing ? Math.max(...soft.map((point, i) => planarMovementMm(point, standing[id][i]))) : 0;
      assertClose(row.driftMm, drift, `${label}/${id} greatest planar vertex drift`);
    }
    standing ??= footprints;

    for (const side of ["r", "l"]) {
      const {ankle, subtalar} = frame.checks.legs[side].angles;
      const [aMin, aMax] = calibration.talocruralRanges[side];
      const [sMin, sMax] = allowedSubtalar[side];
      assert(ankle >= aMin - epsilonM && ankle <= aMax + epsilonM, `${label}/${side} talocrural limit`);
      assert(subtalar >= sMin - epsilonM && subtalar <= sMax + epsilonM, `${label}/${side} subtalar limit`);
    }
  }
  assertClose(motion.depthMm, Math.max(...frames.map(frame => frame.depthMm)), "Greatest motion depth");
  assertClose(motion.peakKneeDeg, Math.max(...frames.map(frame => frame.kneeExcursionDeg)), "Greatest knee excursion");
  if (motion.returnedToStanding) {
    assertClose(frames.at(-1).kneeExcursionDeg, 0, "Round trip knee closure");
    verifyOriginalMatrices({id: "round trip", ...frames.at(-1).track}, frames[0].track);
  }
  if (motion.returnMethod === "checked-kinematic-retrace") {
    const firstAscent = frames.findIndex(frame => frame.phase === "ascent");
    const descent = frames.slice(0, firstAscent - 1).reverse();
    const ascent = frames.slice(firstAscent);
    assert.equal(ascent.length, descent.length, "Retraced ascent sample count");
    for (const [i, frame] of ascent.entries()) {
      const source = descent[i];
      assertClose(frame.kneeExcursionDeg, source.kneeExcursionDeg, "Retraced knee excursion");
      verifyOriginalMatrices({id: "return step " + i, ...frame.track}, source.track);
      assert.deepEqual(frame.regionChecks.map(region => region.compression),
        source.regionChecks.map(region => region.compression), "Retraced plantar compression");
    }
  }
}

function verifyDonorThickness(report, donorInput) {
  const control = report.controls?.donorPlantarRays;
  assert(control?.jsonSha256 && donorInput, "Donor profile requires its pinned native-ray JSON");
  assert.equal(createHash("sha256").update(donorInput).digest("hex"), control.jsonSha256,
    "Donor profile native-ray JSON digest");
  const donors = JSON.parse(donorInput);
  assert.equal(donors.workflowSourceCommit, control.sourceCommit, "Donor native-ray source commit");
  assert.equal(donors.status, "native-patch-rays-sampled");
  assert(donors.scope.includes("unknown loading"));
  const published = report.calibration.morphologiesMm?.["vhm-donor-median"];
  assert(published, "Missing fixed donor profile");
  const medians = {};
  for (const {id} of report.regions) {
    const nativeRegion = donors.regions[id]?.summary;
    const median = nativeRegion?.thickness?.medianMm;
    assert(nativeRegion?.usableRays > 0 && Number.isFinite(median) && median > 0, `Invalid donor ray median ${id}`);
    assertClose(published[id], median, `${id} published donor median`);
    medians[id] = median;
  }
  return medians;
}

function verifyReserveStudy(fit, calibration) {
  const study = fit.reserveStudy;
  if (!study) return;
  const maximum = calibration.talocruralRanges;
  const reserve = trial => Math.min(...["r", "l"].map(side => maximum[side][1] - trial.parameters[side][4]));
  for (const trial of fit.trials) {
    for (const side of ["r", "l"]) {
      const ankle = trial.parameters[side][4];
      assertClose(trial.jointGates[side].ankleReserveDeg, maximum[side][1] - ankle, `${trial.id} ${side} reserve`);
      assert(ankle >= maximum[side][0] - epsilonM &&
        maximum[side][1] - ankle >= trial.reserveSeedDeg - epsilonM, `${trial.id} ${side} requested reserve`);
      const subtalar = trial.parameters[side][5];
      const [min, max] = calibration.nominalRanges[side];
      assert(subtalar >= min - epsilonM && subtalar <= max + epsilonM, `${trial.id} ${side} original subtalar range`);
    }
  }
  const expected = [0, 2, 4, 6].map(requestedDeg => {
    const rows = fit.trials.filter(trial => trial.reserveSeedDeg === requestedDeg);
    return {requestedDeg, checked: rows.length, qualified: rows.filter(trial => trial.passed).length};
  });
  assert.deepEqual(study.targets, expected, "Reserve trial counts");
  if (study.bestQualified) {
    const qualified = fit.trials.filter(trial => trial.passed);
    const best = qualified.find(trial => trial.id === study.bestQualified.id);
    assert(best, "Best reserve requires a qualified trial");
    const largestReserve = Math.max(...qualified.map(reserve));
    assertClose(study.bestQualified.minimumAnkleReserveDeg, reserve(best), "Best trial actual reserve");
    assertClose(reserve(best), largestReserve, "Largest verified bilateral reserve");
  } else {
    assert(!fit.trials.some(trial => trial.passed), "Missing best reserve for a qualified trial");
  }
}

export function verifyContactStudy(report, nominal, visualTrack, donorInput) {
  const {regions, replay, fit} = report;
  const thresholds = report.calibration.supportThresholds;
  for (const region of regions) verifyPatchGeometry(region);
  assert.deepEqual(replay.map(pose => pose.id), ["nominal-tangent-21", "coupled-tangent-12",
    "squat-standing", "squat-mid-descent", "squat-bottom", "squat-mid-ascent"]);
  const [nominalPose, coupledPose, ...visualPoses] = replay;
  const pinnedCandidate = nominal.surfaceSensitivity.trials.find(({id}) => id === nominalPose.diagnostics.sourceTrialId);
  assert.equal(pinnedCandidate.id, "tangent-21");
  assert.equal(nominalPose.floorY, pinnedCandidate.floorY);
  assert.deepEqual(nominalPose.diagnostics.parameters, pinnedCandidate.parameters);
  verifyOriginalMatrices(coupledPose, nominal.tracks.candidate);
  const pinnedCoupled = nominal.coupledStance.trials.find(({id}) => id === coupledPose.diagnostics.sourceTrialId);
  assert.equal(coupledPose.floorY, pinnedCoupled.floorY);
  let standing;
  const diagnostics = Object.fromEntries([nominalPose, coupledPose].map(pose =>
    [pose.id, verifyPairedContacts(regions, pose)]));
  for (const pose of visualPoses) {
    const {index, t} = pose.diagnostics;
    const frame = visualTrack.frames[index];
    assert.equal(frame.t, t, `${pose.id} source timestamp`);
    assert.equal(visualTrack.floorY, pose.floorY, `${pose.id} source floor`);
    verifyOriginalMatrices(pose, {meshKeys: visualTrack.meshKeys, matrices: frame.matrices});
    const result = verifyPairedContacts(regions, pose, standing);
    standing ??= result;
    diagnostics[pose.id] = result;
  }

  const profile = report.calibration.morphologiesMm?.[fit.comparison.morphology];
  if (report.calibration.morphologiesMm) {
    assert(profile, "Fitted pose must identify a fixed registered morphology");
    assert.equal(fit.comparison.morphology, fit.comparison.diagnostics.morphology);
  }
  const patches = profile ? regions.map(region => ({
    ...region,thickness:(profile[region.id]??profile[region.region])/1000
  })) : regions;
  const donorThicknessMm = report.calibration.donorShapeSensitivity ? verifyDonorThickness(report, donorInput) : null;
  if (donorThicknessMm) {
    assert.equal(fit.comparison.morphology, "vhm-donor-median");
  }
  const fitPose = verifyPairedContacts(patches, fit.comparison, null, donorThicknessMm);
  for (const motion of fit.motion?.poses ?? []) {
    if (profile) assert.equal(motion.morphology, fit.comparison.morphology, "Morphology changed during motion");
    verifyPairedContacts(patches, motion, fitPose, donorThicknessMm);
  }
  diagnostics[fit.comparison.id] = fitPose;
  for (const pose of [...replay, fit.comparison]) {
    verifySensitivity(regions, pose, diagnostics[pose.id], thresholds);
  }
  verifyFitSupport(fit.comparison, thresholds);
  verifyMotion(patches, fit, report.calibration);
  verifyReserveStudy(fit, report.calibration);
  const selected = fit.trials.filter(trial => trial.passed);
  for (const trial of fit.trials) {
    assert(Object.values(trial.gates).every(value => typeof value === "boolean"),
      `${trial.id} has non-boolean acceptance checks`);
    assert.equal(trial.passed, Object.values(trial.gates).every(Boolean),
      `${trial.id} accepted without all gates passing`);
  }
  assert.equal(fit.selected === null, selected.length === 0, "Inconsistent fit selection");
  if (fit.selected) {
    assert(selected.some(trial => trial.id === fit.selected), "Selected fit failed an acceptance gate");
    const gaps = Object.values(fitPose.gapsMm.compressed);
    assert(Math.max(...gaps) <= report.calibration.supportThresholds.gapMm + epsilonM,
      "Selected fit has a lifted surface");
    assert(Math.min(...gaps) >= -report.calibration.supportThresholds.penetrationMm - epsilonM,
      "Selected fit penetrates the floor");
  }
  return Object.fromEntries(Object.entries(diagnostics).map(([id, result]) => [id, {
    gapsMm: result.gapsMm, commonFloorOffsetMm: result.commonFloorOffsetMm,
    minimumRemainingGapMm: result.minimumRemainingGapMm
  }]));
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const files = process.argv.slice(2);
  assert(files.length === 3 || files.length === 4,
    "Usage: node qa/verify-ct-soft-contact.mjs SOFT-STANCE.json NOMINAL-STANCE.json VISUAL-TRACK.json [DONOR-RAYS.json]");
  const inputs = files.slice(0, 3).map(file => JSON.parse(readFileSync(file, "utf8")));
  const donorInput = files[3] && readFileSync(files[3]);
  console.log(JSON.stringify(verifyContactStudy(...inputs, donorInput), null, 2));
}
