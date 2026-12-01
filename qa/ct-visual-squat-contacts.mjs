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
