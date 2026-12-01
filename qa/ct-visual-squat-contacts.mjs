const anklePairs = [
  ['TALUS', 'TIBIA'],
  ['TALUS', 'FIBULA'],
  ['TALUS', 'CALCANEUS'],
  ['TALUS', 'NAVICULAR'],
  ['TIBIA', 'CALCANEUS'],
  ['FIBULA', 'CALCANEUS'],
  ['TIBIA', 'FIBULA'],
];

const patchPairs = anklePairs.slice(0, 4);

function measureDistances(samples, other, matrix, otherMatrix) {
  const relative = otherMatrix.clone().invert().multiply(matrix);
  return samples.map(point => {
    const local = point.clone().applyMatrix4(relative);
    const hit = other.boundsTree.closestPointToPoint(local, {});
    if (!hit) throw new Error('Missing ankle contact surface');
    return point.clone().applyMatrix4(matrix).distanceTo(hit.point.applyMatrix4(otherMatrix)) * 1000;
  });
}

function quantile(values, p) {
  const ordered = values.slice().sort((a, b) => a - b);
  return ordered[Math.floor((ordered.length - 1) * p)];
}

// Compare the same CT surface points throughout the motion. These are
// unsigned, sampled mesh gaps in the standing contact neighborhood.
export function createVisualAnkleContactCheck({geometries, points, standingWorld, collisionHit}) {
  const patches = patchPairs.map(([a, b]) => {
    const talusPoints = points(a);
    const distances = measureDistances(talusPoints, geometries.get(b), standingWorld(a), standingWorld(b));
    const ranked = talusPoints.map((point, i) => ({point, distance: distances[i]}))
      .sort((x, y) => x.distance - y.distance);
    const near = ranked.filter(row => row.distance <= 5);
    const sample = (near.length >= 12 ? near.slice(0, 64) : ranked.slice(0, 12));
    return {a, b, samples: sample.map(row => row.point), standingMedianMm: quantile(sample.map(row => row.distance), .5)};
  });
  return world => {
    const matrices = new Map([...new Set(anklePairs.flat())].map(name => [name, world(name)]));
    const hits = anklePairs.filter(([a, b]) => collisionHit(
      geometries.get(a), geometries.get(b), matrices.get(a), matrices.get(b),
    )).map(pair => pair.join('–'));
    const gaps = Object.fromEntries(patches.map(({a, b, samples, standingMedianMm}) => {
      const distances = measureDistances(samples, geometries.get(b), matrices.get(a), matrices.get(b));
      return [b, {medianMm: quantile(distances, .5), p90Mm: quantile(distances, .9), standingMedianMm}];
    }));
    const gapErrorMm = Object.values(gaps).reduce((sum, row) =>
      sum + Math.abs(row.medianMm - row.standingMedianMm), 0);
    return {hits, gaps, gapErrorMm};
  };
}

// Use the proximal tibial surface, where the plateau meets the femur.
// The standing surface distances provide a common comparison datum.
export function createVisualKneeContactCheck({geometries, points, standingWorld, collisionHit}) {
  const tibia = geometries.get('TIBIA'), femur = geometries.get('FEMUR'), patella = geometries.get('PATELLA');
  const standingTibia = standingWorld('TIBIA'), standingFemur = standingWorld('FEMUR');
  const ordered = points('TIBIA').map(point => ({point, height:point.clone().applyMatrix4(standingTibia).y}))
    .sort((a, b) => b.height - a.height);
  const top = ordered.slice(0, Math.ceil(.16 * ordered.length)).map(row => row.point);
  const distances = measureDistances(top, femur, standingTibia, standingFemur);
  const patch = top.map((point, i) => ({point, distance:distances[i]}))
    .sort((a,b) => a.distance-b.distance).slice(0, 64);
  const samples = patch.map(row => row.point);
  const standingMedianMm = quantile(patch.map(row => row.distance), .5);
  return world => {
    const t=world('TIBIA'), f=world('FEMUR'), p=world('PATELLA');
    const distances = measureDistances(samples, femur, t, f);
    const medianMm = quantile(distances, .5);
    return {
      gotGapMm: medianMm, standingMedianMm, p90GapMm: quantile(distances, .9),
      excessGapMm: Math.max(0, medianMm-standingMedianMm),
      intersections: Number(collisionHit(tibia, femur, t, f)) +
        Number(collisionHit(tibia, patella, t, p)) + Number(collisionHit(femur, patella, f, p)),
    };
  };
}

// Compare proximal and distal tibiofibular neighborhoods to the same standing
// bone surfaces. The result protects the proximal articulation against a distal fit.
export function createCtTibiofibularCheck({geometries, points, standingWorld}) {
  const fib = standingWorld('FIBULA'), tib = standingWorld('TIBIA'), tibia = geometries.get('TIBIA');
  const rows = points('FIBULA').map(point=>({point,y:point.clone().applyMatrix4(fib).y}))
    .sort((a,b)=>a.y-b.y);
  const end = Math.ceil(rows.length*.15);
  const patches = [rows.slice(-end),rows.slice(0,end)].map(region=>{
    const points = region.map(row=>row.point);
    const distances = measureDistances(points,tibia,fib,tib);
    const ranked = points.map((point,i)=>({point,gap:distances[i]})).sort((a,b)=>a.gap-b.gap).slice(0,48);
    return {points:ranked.map(row=>row.point),median:quantile(ranked.map(row=>row.gap),.5),
      p95:quantile(ranked.map(row=>row.gap),.95)};
  });
  return world=>Object.fromEntries(patches.map((patch,i)=>{
    const distances = measureDistances(patch.points,tibia,world('FIBULA'),world('TIBIA'));
    return [i===0?'proximal':'distal',{
      medianChangeMm:quantile(distances,.5)-patch.median,
      p95IncreaseMm:quantile(distances,.95)-patch.p95,
    }];
  }));
}
