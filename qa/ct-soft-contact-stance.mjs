import {contact} from '../experiments/soft-contact/contact.mjs';

export const softContactRegions = Object.freeze({
  heel: {mesh: 'CALCANEUS', radiusMm: 12, thicknessMm: [12, 14, 20], compression: [0, .2, .4, .5]},
  mt1: {mesh: 'METATARSAL_1', radiusMm: 7, thicknessMm: [12, 15, 18], compression: [0, .15, .30, .45]},
  mt5: {mesh: 'METATARSAL_5', radiusMm: 7, thicknessMm: [7.4, 10.4, 13.4], compression: [0, .15, .30, .45]}
});

export const softContactThresholds = Object.freeze({gapMm: 5, penetrationMm: .02});
const mm = .001;
const norm = v => Math.hypot(...v);
const meanPoint = points => [0, 1, 2].map(i => points.reduce((s, p) => s + p[i], 0) / points.length);
const clamp = (x, [lo, hi]) => Math.max(lo, Math.min(hi, x));
const transform = (m, p, w = 1) => [0, 1, 2].map(i => m[i]*p[0] + m[i+4]*p[1] + m[i+8]*p[2] + w*m[i+12]);
export const moderateCompression = regions => Object.fromEntries(regions.map(r => [r.id, r.region === 'heel' ? .4 : .30]));

/**
 * Register a reproducible plantar-cap patch from the source mesh. Positions
 * retain the source triangles in metres in the bone's local space.
 */
export function registerSoftContactRegion({THREE, side, region, mesh, meshKey, rawRestMatrix, landmark, up}) {
  const spec = softContactRegions[region];
  const scale = new THREE.Vector3().fromArray(mesh.userData.scale);
  if (scale.toArray().some(x => !Number.isFinite(x) || x <= 0)) throw new Error('Invalid CT mesh scale ' + meshKey);
  const restMatrix = rawRestMatrix.clone().scale(new THREE.Vector3(1/scale.x, 1/scale.y, 1/scale.z));
  const restNormalMatrix = new THREE.Matrix3().getNormalMatrix(restMatrix);
  const position = mesh.geometry.getAttribute('position'), index = mesh.geometry.index;
  const cap = [];
  const radius = spec.radiusMm * mm;
  let minHeight = Infinity;
  for (let i = 0; i < (index?.count ?? position.count); i += 3) {
    const points = [0, 1, 2].map(j =>
      new THREE.Vector3().fromBufferAttribute(position, index ? index.getX(i + j) : i + j).multiply(scale));
    const worldPoints = points.map(p => p.clone().applyMatrix4(restMatrix));
    const centroidOffset = worldPoints[0].clone().add(worldPoints[1]).add(worldPoints[2]).multiplyScalar(1/3).sub(landmark);
    const height = centroidOffset.dot(up);
    if (centroidOffset.addScaledVector(up, -height).length() > radius || Math.abs(height) > radius) continue;
    const triangle = new THREE.Triangle(...points);
    const normal = triangle.getNormal(new THREE.Vector3());
    if (normal.clone().applyNormalMatrix(restNormalMatrix).dot(up) > -.35) continue;
    const area = triangle.getArea();
    if (area <= 1e-12) continue;
    cap.push({points, normal, height, area});
    minHeight = Math.min(minHeight, height);
  }
  const patch = cap.filter(t => t.height <= minHeight + .006);
  if (patch.length < 3) throw new Error('Insufficient plantar CT patch for ' + meshKey);
  const weights = new THREE.Vector3(), vertices = [], byPoint = new Map(), triangles = [];
  let area = 0;
  for (const t of patch) {
    weights.addScaledVector(t.normal, t.area);
    area += t.area;
    triangles.push(t.points.map(p => {
      const row = p.toArray(), key = row.join(':');
      if (!byPoint.has(key)) {
        byPoint.set(key, vertices.length);
        vertices.push(row);
      }
      return byPoint.get(key);
    }));
  }
  const normal = weights.normalize();
  if (normal.lengthSq() < .99) throw new Error('Undefined plantar normal ' + meshKey);
  return {
    id: side + '-' + region, side, region, bone: meshKey, meshFile: mesh.userData.file,
    meshScale: scale.toArray(), sourceMeshVertexCount: position.count, centerLocalM: meanPoint(vertices),
    normal: normal.toArray(), vertices, triangles, patchAreaMm2: area / (mm*mm),
    restToWorld: restMatrix.toArray(), originalRestToWorld: rawRestMatrix.toArray(),
    radiusMm: spec.radiusMm, thickness: spec.thicknessMm[1] * mm, maxCompression: spec.compression.at(-1),
    thicknessSensitivityMm: spec.thicknessMm, compressionSensitivity: spec.compression,
    sesamoidHandling: region === 'mt1' ? 'CT distal MT1 plantar patch. Sesamoid mesh or added sesamoid-height term absent.' : null
  };
}

export function contactMatricesFromTrack(regions, meshKeys, matrices) {
  const byKey = new Map(meshKeys.map((key, i) => [key, matrices[i]]));
  return Object.fromEntries(regions.map(region => {
    const raw = byKey.get(region.bone);
    if (!Array.isArray(raw) || raw.length !== 16 || !raw.every(Number.isFinite))
      throw new Error('Missing or invalid exact CT mesh matrix ' + region.bone);
    const matrix = raw.map((entry, i) => i < 12 ? entry / region.meshScale[Math.floor(i/4)] : entry);
    return [region.bone, matrix];
  }));
}

export function patchContactIntervals(regions, matrices, {priorCompression, maxCompressionStep = 1} = {}) {
  return regions.map(r => {
    const m = matrices[r.bone];
    const drop = -transform(m, r.normal, 0)[1] * r.thickness;
    const boneMin = Math.min(...r.vertices.map(p => transform(m, p)[1]));
    if (drop <= 0) throw new Error('Plantar direction points away from floor ' + r.id);
    const prior = priorCompression?.[r.id];
    const bounds = prior === undefined ? [0, r.maxCompression] :
      [Math.max(0, prior - maxCompressionStep), Math.min(r.maxCompression, prior + maxCompressionStep)];
    return {id: r.id, boneMin, drop, bounds, low: boneMin - drop*(1-bounds[0]), high: boneMin - drop*(1-bounds[1])};
  });
}

/** One horizontal plane, one shared morphology; compression varies regionally within the configured bounds. */
export function fitBoundedSoftContact(regions, matrices, floorY, options) {
  const intervals = patchContactIntervals(regions, matrices, options);
  const floor = floorY ?? Math.min(...intervals.map(i => i.high));
  const compression = Object.fromEntries(intervals.map(i =>
    [i.id, clamp(1 - (i.boneMin-floor)/i.drop, i.bounds)]));
  const residualMm = intervals.map(i => (i.boneMin - i.drop*(1-compression[i.id]) - floor) / mm);
  return {floorY: floor, compression, residualMm, intervals};
}

function reportSurface(stats) {
  return {
    minGapMm: stats.min / mm,
    maxGapMm: Math.max(...stats.gaps) / mm,
    positiveGapMm: Math.max(0, stats.min / mm),
    penetrationMm: stats.penetrationDepth / mm,
    penetrationVertexCount: stats.penetrationCount
  };
}

export function reportSoftContact(regions, matrices, compression, floorY, standing = null) {
  return contact(regions, matrices, compression, floorY).map((row, i) => {
    const {id, side, region} = regions[i];
    const centroid = meanPoint(row.soft), boneCenter = meanPoint(row.bone);
    return {id, side, region, meshKey: row.boneId, compression: row.compression, thicknessMm: row.remainingThickness / mm,
      bone: reportSurface(row.boneStats), soft: reportSurface(row.softStats),
      boneVerticesM: row.bone, surfaceVerticesM: row.soft, centerM: centroid,
      driftMm: standing ? Math.hypot(centroid[0] - standing[i].centerM[0], centroid[2] - standing[i].centerM[2]) / mm : 0,
      boneCenterM: boneCenter,
      boneDriftMm: standing ? Math.hypot(boneCenter[0]-standing[i].boneCenterM[0], boneCenter[2]-standing[i].boneCenterM[2]) / mm : 0};
  });
}

export function contactModes(regions, matrices, floorY, compression = moderateCompression(regions), standing) {
  const bone = regions.map(r => ({...r, thickness: 0}));
  return {
    bone: reportSoftContact(bone, matrices, {}, floorY, standing?.bone),
    unloaded: reportSoftContact(regions, matrices, {}, floorY, standing?.unloaded),
    compressed: reportSoftContact(regions, matrices, compression, floorY, standing?.compressed)
  };
}

export function softContactLimits(rows) {
  const gap = Math.max(...rows.map(r => r.soft.positiveGapMm));
  const penetration = Math.max(...rows.map(r => r.soft.penetrationMm));
  return {maxGapMm: gap, maxPenetrationMm: penetration, maxDriftMm: Math.max(...rows.map(r => r.driftMm)),
    supportPass: gap <= softContactThresholds.gapMm && penetration <= softContactThresholds.penetrationMm};
}

/** Whole-profile sensitivity at fixed matrices and floor. Profile is identical throughout exact replay. */
export function probeSoftContactSensitivity(regions, matrices, floorY) {
  const thicknessProfiles = ['thin', 'nominal', 'thick'];
  return thicknessProfiles.flatMap((id, i) => {
    const profile = regions.map(r => ({...r, thickness: r.thicknessSensitivityMm[i] * mm}));
    return softContactRegions.heel.compression.flatMap(heel => softContactRegions.mt1.compression.map(forefoot => {
      const c = Object.fromEntries(regions.map(r => [r.id, r.region === 'heel' ? heel : forefoot]));
      const rows = reportSoftContact(profile, matrices, c, floorY);
      return {id, heel, forefoot, ...softContactLimits(rows),
        patches: rows.map(r => ({id: r.id, minGapMm: r.soft.minGapMm, penetrationMm: r.soft.penetrationMm}))};
    }));
  });
}
