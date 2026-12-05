import {BufferAttribute, BufferGeometry, Matrix4, Vector3} from 'three';
import {MeshBVH} from 'three-mesh-bvh';

const metresToMm = 1000;
const meshNames = ['tibia', 'fibula', 'talus', 'calcaneus', 'navicular', 'cuboid'];
const pairSpecs = [
  ['tibia', 'tibia', 'talus'],
  ['fibula', 'fibula', 'talus'],
  ['talus_calc', 'talus', 'calcaneus'],
  ['talus_nav', 'talus', 'navicular'],
  ['calc_cuboid', 'calcaneus', 'cuboid'],
  ['calc_nav', 'calcaneus', 'navicular'],
  ['calc_fibula', 'calcaneus', 'fibula'],
];

function quantizeMetres(value) {
  // Match NumPy round-to-even when welding the 1 μm normal samples.
  const scaled = value * 1e6;
  const lower = Math.floor(scaled);
  if (scaled - lower === .5) return lower % 2 === 0 ? lower : lower + 1;
  return Math.round(scaled);
}

function weldedSurface(vertices, name) {
  if (!ArrayBuffer.isView(vertices) || !vertices.length || vertices.length % 9 !== 0 ||
      !vertices.every(Number.isFinite)) {
    throw Error('Expected finite unindexed CT triangles for ' + name);
  }
  const byCoordinate = new Map();
  const a = new Vector3(), b = new Vector3(), c = new Vector3();
  const cross = new Vector3(), offset = new Vector3().fromArray(vertices);
  let orientedVolume = 0;
  for (let i = 0; i < vertices.length; i += 9) {
    a.fromArray(vertices, i).sub(offset);
    b.fromArray(vertices, i + 3).sub(offset);
    c.fromArray(vertices, i + 6).sub(offset);
    orientedVolume += a.dot(cross.crossVectors(b, c)) / 6;
    b.sub(a);
    c.sub(a);
    cross.crossVectors(b, c);
    for (let vertex = i; vertex < i + 9; vertex += 3) {
      const q = [quantizeMetres(vertices[vertex]), quantizeMetres(vertices[vertex + 1]),
        quantizeMetres(vertices[vertex + 2])];
      const key = q.join(',');
      let point = byCoordinate.get(key);
      if (!point) {
        point = {q, normal: new Vector3()};
        byCoordinate.set(key, point);
      }
      point.normal.add(cross);
    }
  }
  // With donor STL normals the volume is positive. A raw mirror reverses
  // orientation and invalidates the signed distance convention.
  if (!(orientedVolume > 0)) throw Error('Invalid outward winding for signed penetration of ' + name);

  const points = [...byCoordinate.values()].sort((a, b) =>
    a.q[0] - b.q[0] || a.q[1] - b.q[1] || a.q[2] - b.q[2]);
  const coordinates = new Float64Array(points.length * 3);
  const normals = new Float64Array(coordinates.length);
  for (const [i, {q, normal}] of points.entries()) {
    const divisor = normal.length() + 1e-15;
    for (let axis = 0; axis < 3; axis++) {
      coordinates[3 * i + axis] = q[axis] / 1e6;
      normals[3 * i + axis] = normal.getComponent(axis) / divisor;
    }
  }

  return {vertices, coordinates, normals, orientedVolume};
}

function makeKdIndex(coordinates, indices) {
  // Keep the search space fixed in the target bone's coordinates.
  const next = new Int32Array(coordinates.length / 3);
  const previous = new Int32Array(next.length);
  const axes = new Uint8Array(next.length);
  function divide(ids, level) {
    if (!ids.length) return -1;
    const axis = level % 3;
    ids.sort((a, b) => coordinates[3 * a + axis] - coordinates[3 * b + axis] || a - b);
    const middle = Math.floor(ids.length / 2);
    const pivot = ids[middle];
    axes[pivot] = axis;
    previous[pivot] = divide(ids.slice(0, middle), level + 1);
    next[pivot] = divide(ids.slice(middle + 1), level + 1);
    return pivot;
  }
  const root = divide([...indices], 0);
  if (root < 0) throw Error('Empty signed-distance target');
  return {
    coordinates,
    nearest(point, matched = {index: -1, distance2: Infinity}) {
      matched.index = -1;
      matched.distance2 = Infinity;
      function visit(index) {
        if (index < 0) return;
        const offset = index * 3;
        const dx = point.x - coordinates[offset];
        const dy = point.y - coordinates[offset + 1];
        const dz = point.z - coordinates[offset + 2];
        const distance2 = dx * dx + dy * dy + dz * dz;
        if (distance2 < matched.distance2 || (distance2 === matched.distance2 && index < matched.index)) {
          matched.index = index;
          matched.distance2 = distance2;
        }
        const axis = axes[index];
        const delta = axis === 0 ? dx : axis === 1 ? dy : dz;
        visit(delta < 0 ? previous[index] : next[index]);
        if (delta * delta <= matched.distance2) visit(delta < 0 ? next[index] : previous[index]);
      }
      visit(root);
      return matched;
    },
  };
}

function indicesFor(coordinates) {
  return Array.from({length: coordinates.length / 3}, (_, index) => index);
}

function fromLocalToWorld(values, label) {
  if (!values || values.length !== 16 || !Array.from(values).every(Number.isFinite) ||
      [3, 7, 11].some(index => Math.abs(values[index]) > 1e-8) || Math.abs(values[15] - 1) > 1e-8) {
    throw Error('Expected an affine column-major matrix for ' + label);
  }
  const matrix = new Matrix4().fromArray(values);
  if (Math.abs(matrix.determinant() - 1) > 1e-6) {
    throw Error('Expected a proper pose rotation for ' + label);
  }
  const x = new Vector3(), y = new Vector3(), z = new Vector3();
  matrix.extractBasis(x, y, z);
  if ([x.lengthSq() - 1, y.lengthSq() - 1, z.lengthSq() - 1,
    x.dot(y), x.dot(z), y.dot(z)].some(value => Math.abs(value) > 1e-6)) {
    throw Error('Expected a rigid pose for ' + label);
  }
  return matrix;
}

function relative(from, to) {
  return to.clone().invert().multiply(from);
}

function nearbyIndices(source, selection, targetTree, sourceToTarget, radius) {
  const point = new Vector3();
  const match = {index: -1, distance2: Infinity};
  return selection.filter(index => {
    point.fromArray(source.coordinates, index * 3).applyMatrix4(sourceToTarget);
    return targetTree.nearest(point, match).distance2 < radius * radius;
  });
}

function minimumSignedGap(source, indices, destination, tree, sourceToDestination) {
  const point = new Vector3();
  const match = {index: -1, distance2: Infinity};
  let min = Infinity;
  for (const index of indices) {
    point.fromArray(source.coordinates, index * 3).applyMatrix4(sourceToDestination);
    tree.nearest(point, match);
    const slot = match.index * 3;
    const [x, y, z] = [point.x, point.y, point.z];
    const coordinates = destination.coordinates;
    const normals = destination.normals;
    const normalComponent = (x - coordinates[slot]) * normals[slot] +
      (y - coordinates[slot + 1]) * normals[slot + 1] +
      (z - coordinates[slot + 2]) * normals[slot + 2];
    const distance = Math.sqrt(match.distance2);
    min = Math.min(min, normalComponent < 0 ? -distance : distance);
  }
  return min;
}

function freshBvh(positions) {
  const geometry = new BufferGeometry();
  geometry.setAttribute('position', new BufferAttribute(new Float32Array(positions), 3));
  return {geometry, tree: new MeshBVH(geometry, {indirect: true, maxLeafSize: 10})};
}

function triangleHitCount(a, b, bToA) {
  let count = 0;
  a.tree.bvhcast(b.tree, bToA, {
    intersectsTriangles(first, second) {
      if (first.intersectsTriangle(second, null, true)) count++;
      return false;
    },
  });
  return count;
}

/**
 * Use the same signed and BVH metrics for all mechanisms. The nearest-vertex
 * signed gap is an oriented surface proxy, with the original 12/15 mm
 * donor-zero query windows. The BVH checks the complete original triangle soup.
 */
export function createGeometryMetrics({positions, donorZero}) {
  const bones = Object.fromEntries(meshNames.map(name => {
    const surface = weldedSurface(positions[name], name);
    const indices = indicesFor(surface.coordinates);
    const distal = /^(tibia|fibula)$/.test(name) ?
      indices.filter(index => surface.coordinates[index * 3 + 1] < -.33) : indices;
    return [name, {
      ...surface, indices, distal,
      tree: makeKdIndex(surface.coordinates, indices),
      distalTree: distal !== indices ? makeKdIndex(surface.coordinates, distal) : null,
      donorZero: fromLocalToWorld(donorZero[name], name + ' donor zero'),
    }];
  }));
  const talus = bones.talus;
  const talusNear = new Set(['tibia', 'fibula'].flatMap(name => {
    const bone = bones[name];
    return nearbyIndices(talus, talus.indices, bone.distalTree,
      relative(talus.donorZero, bone.donorZero), .015);
  }));
  const pairs = pairSpecs.map(([name, aName, bName]) => {
    const a = bones[aName], b = bones[bName];
    const ankle = name === 'tibia' || name === 'fibula';
    const aTree = ankle ? a.distalTree : a.tree;
    const aIndices = nearbyIndices(a, ankle ? a.distal : a.indices, b.tree,
      relative(a.donorZero, b.donorZero), ankle ? .015 : .012);
    const bIndices = ankle ? talus.indices.filter(index => talusNear.has(index)) :
      nearbyIndices(b, b.indices, aTree, relative(b.donorZero, a.donorZero), .012);
    if (!aIndices.length && !bIndices.length) throw Error('No donor-zero signed-gap samples for ' + name);
    return {name, aName, bName, a, b, aTree, aIndices, bIndices};
  });
  let bvh;

  return {
    describe() {
      return {
        gap: 'Symmetric minimum of signed nearest-vertex distances with area-weighted normals from 1 μm-welded coordinates',
        windows: 'Mortise: local tibia/fibula y < -0.33 m and the common 15 mm talus neighborhood; other pairs: 12 mm donor-zero source neighborhoods',
        triangle: 'Exact triangle-pair counts from both directions using MeshBVH 0.9.5 on raw buffers',
        pairQueryCounts: Object.fromEntries(pairs.map(({name, aIndices, bIndices}) =>
          [name, [aIndices.length, bIndices.length]])),
        meshTriangles: Object.fromEntries(Object.entries(bones).map(([name, bone]) =>
          [name, bone.vertices.length / 9])),
        meshOrientedVolumeM3: Object.fromEntries(Object.entries(bones).map(([name, bone]) =>
          [name, bone.orientedVolume])),
      };
    },
    evaluate(worldMatrices, {intersections = true} = {}) {
      const world = Object.fromEntries(meshNames.map(name =>
        [name, fromLocalToWorld(worldMatrices[name], name)]));
      if (intersections && !bvh) {
        bvh = Object.fromEntries(meshNames.map(name => [name, freshBvh(bones[name].vertices)]));
      }
      const gapsMm = {}, penetrationMm = {}, triangleIntersections = {}, directionCounts = {};
      for (const {name, aName, bName, a, b, aTree, aIndices, bIndices} of pairs) {
        const aToB = relative(world[aName], world[bName]);
        const bToA = aToB.clone().invert();
        const distanceM = Math.min(
          minimumSignedGap(a, aIndices, b, b.tree, aToB),
          minimumSignedGap(b, bIndices, a, aTree, bToA),
        );
        gapsMm[name] = distanceM * metresToMm;
        penetrationMm[name] = Math.max(0, -gapsMm[name]);
        if (intersections) {
          const direct = triangleHitCount(bvh[aName], bvh[bName], bToA);
          const reverse = triangleHitCount(bvh[bName], bvh[aName], aToB);
          triangleIntersections[name] = Math.max(direct, reverse);
          directionCounts[name] = [direct, reverse];
        }
      }
      const totalTriangleIntersections = intersections ?
        Object.values(triangleIntersections).reduce((sum, count) => sum + count, 0) : null;
      return {
        gapsMm, penetrationMm,
        triangleIntersections: intersections ? triangleIntersections : null,
        directionCounts: intersections ? directionCounts : null,
        totalTriangleIntersections,
        anySurfaceIntersection: intersections ? totalTriangleIntersections > 0 : null,
      };
    },
    dispose() {
      if (bvh) for (const {geometry} of Object.values(bvh)) geometry.dispose();
      bvh = undefined;
    },
  };
}

/** Mirror local triangle positions, reversing each face to retain outward normals. */
export function mirrorGeometryPositions(positions, {reverseWinding = true} = {}) {
  const result = new Float32Array(positions.length);
  for (let i = 0; i < positions.length; i += 9) {
    for (let j = 0; j < 3; j++) {
      const source = i + (reverseWinding && j > 0 ? 3 - j : j) * 3;
      const target = i + j * 3;
      result[target] = positions[source];
      result[target + 1] = positions[source + 1];
      result[target + 2] = -positions[source + 2];
    }
  }
  return result;
}
