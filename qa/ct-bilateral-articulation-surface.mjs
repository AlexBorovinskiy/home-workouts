import {visualSquatMeshKey} from './ct-visual-squat-orbit.mjs';
import {softContactThresholds} from './ct-soft-contact-stance.mjs';

const sides = ['r', 'l'];
const moving = ['FEMUR', 'TIBIA', 'FIBULA', 'PATELLA'];
const shank = ['TIBIA', 'FIBULA', 'TALUS'];

function boneName(mesh) {
  const {group, file} = mesh.userData;
  return group === 'CTFemur' ? 'FEMUR' : file.replace(/_(RIGHT|LEFT)\.stl$/i, '');
}

function intraSidePairs(entries) {
  const distal = [...entries.keys()].filter(name => !moving.includes(name));
  const belowKnee = [...entries.keys()].filter(name => name !== 'FEMUR' && name !== 'PATELLA');
  // Same tested pairs as the planted-leg gate and its three explicit joint additions.
  return [
    ...shank.flatMap(a => distal.filter(b => b !== 'TALUS').map(b => [a,b])),
    ...distal.filter(b => b !== 'CALCANEUS' && b !== 'TALUS').map(b => ['CALCANEUS',b]),
    ['TIBIA','FIBULA'],
    ...['FEMUR','PATELLA'].flatMap(a => belowKnee.map(b => [a,b])),
    ['TIBIA','TALUS'], ['FIBULA','TALUS'], ['FEMUR','PATELLA'],
  ];
}

function maxMatrixError(a, b) {
  return Math.max(...a.map((value, i) => Math.abs(value-b[i])));
}

async function verifyMesh(mesh, metadata, restToWorld) {
  const attribute = mesh.geometry.getAttribute('position');
  if (attribute.count !== metadata.positionCount) throw Error('CT position count changed for '+boneName(mesh));
  const bytes = await crypto.subtle.digest('SHA-256', attribute.array);
  const digest = Array.from(new Uint8Array(bytes), x => x.toString(16).padStart(2, '0')).join('');
  const transformError = maxMatrixError(restToWorld(mesh).elements, metadata.restToWorld);
  if (digest !== metadata.positionsSha256 || transformError > 1e-10) {
    throw Error('CT registration changed for '+visualSquatMeshKey(mesh));
  }
  return {positionCount:attribute.count, positionsSha256:digest, restTransformError:transformError};
}

function floorGapMm(entry, matrix, planeY) {
  const points = entry.mesh.geometry.getAttribute('position');
  const m = matrix.elements;
  let min = Infinity;
  for (let i=0; i<points.count; i++) {
    min = Math.min(min, m[1]*points.getX(i) + m[5]*points.getY(i) + m[9]*points.getZ(i) + m[13]);
  }
  return 1000*(min-planeY);
}

export async function auditCtBilateralSurfaces({
  THREE, candidate, knee, hip, meshes, reference, restToWorld, buildTree, testPair, buildHipQuery,
}) {
  if (candidate.rigReference !== reference || knee.referenceSequence !== reference || hip.referenceSequence !== reference) {
    throw Error('Bilateral surface sources require the same registered reference');
  }
  if (candidate.samples.length !== 9 || !Number.isFinite(candidate.planeYM) ||
      !candidate.samples.every((row, i) => row.closed && row.ankleAdvanceDeg === i*.25)) {
    throw Error('Incomplete fixed-foot bilateral sample grid');
  }
  const exact = new Map();
  for (const mesh of meshes.filter(mesh => mesh.isMesh && ['CTFemur','CTLower'].includes(mesh.userData.group))) {
    const key = visualSquatMeshKey(mesh);
    if (exact.has(key)) throw Error('Duplicate CT mesh '+key);
    exact.set(key, mesh);
  }
  const pelvis = Object.fromEntries(sides.map(side => {
    const name = hip.sides[side].meshes.pelvis.file;
    const matches = meshes.filter(mesh => mesh.isMesh && mesh.userData.group === 'CTPelvis' && mesh.userData.file === name);
    if (matches.length !== 1) throw Error('Missing or ambiguous CT pelvis '+name);
    return [side, matches[0]];
  }));
  const trees = [], queries = new Map(), registrations = {};
  const kinds = Object.fromEntries(sides.map(side => {
    const entries = candidate.meshKeys[side].map((key, index) => {
      const mesh = exact.get(key);
      if (!mesh) throw Error('Missing registered CT mesh '+key);
      return [boneName(mesh), {key, index, mesh}];
    });
    const map = new Map(entries);
    if (entries.length !== 21 || map.size !== 21 || candidate.footMeshKeys[side].length !== 16) {
      throw Error('Bilateral surface mesh inventory changed for '+side);
    }
    return [side, map];
  }));
  try {
    for (const side of sides) {
      registrations[side] = {};
      for (const [name, evidence] of Object.entries(knee.sides[side].meshes)) {
        registrations[side][name] = await verifyMesh(kinds[side].get(name.toUpperCase()).mesh, evidence, restToWorld);
      }
      registrations[side].pelvis = await verifyMesh(pelvis[side], hip.sides[side].meshes.pelvis, restToWorld);
      for (const entry of kinds[side].values()) {
        entry.tree = buildTree(entry.mesh);
        trees.push(entry.tree);
      }
      queries.set(side, buildHipQuery(side));
    }

    const asMatrix = elements => {
      if (elements?.length !== 16 || !elements.every(Number.isFinite)) throw Error('Invalid pose matrix');
      const matrix = new THREE.Matrix4().fromArray(elements);
      if (Math.abs(matrix.determinant()) < 1e-12 ||
          [3,7,11].some(index => Math.abs(elements[index]) > 1e-10) || Math.abs(elements[15]-1) > 1e-10) {
        throw Error('Non-affine or singular pose matrix');
      }
      return matrix;
    };
    const standing = candidate.samples[0];
    const fixedFoot = Object.fromEntries(sides.map(side => [
      side, [...kinds[side].values()].filter(entry => candidate.footMeshKeys[side].includes(entry.key)),
    ]));
    const sidePairs = Object.fromEntries(sides.map(side => [side, intraSidePairs(kinds[side])]));
    const otherPairs = [...kinds.r.keys()].flatMap(r => [...kinds.l.keys()].map(l => [r,l]));
    const groundGapMm = Object.fromEntries(sides.map(side => {
      if (fixedFoot[side].length !== 16) throw Error('Unmatched fixed-foot mesh key');
      return [side, Math.min(...fixedFoot[side].map(entry =>
        floorGapMm(entry, asMatrix(standing.sides[side].matrices[entry.index]), candidate.planeYM)))];
    }));

    const samples = [];
    for (const pose of candidate.samples) {
      const world = Object.fromEntries(sides.map(side => {
        if (pose.sides[side].matrices.length !== kinds[side].size) throw Error('Incomplete CT pose');
        return [side, new Map([...kinds[side]].map(([name, entry]) => [
          name, asMatrix(pose.sides[side].matrices[entry.index]),
        ]))];
      }));
      const hit = (sideA, a, sideB, b) => testPair(kinds[sideA].get(a).tree, kinds[sideB].get(b).tree,
        world[sideA].get(a), world[sideB].get(b));
      const legs = {};
      const pelvisDelta = asMatrix(pose.pelvisMatrix);
      for (const side of sides) {
        const pelvisWorld = pelvisDelta.clone().multiply(restToWorld(pelvis[side]));
        const femurDelta = asMatrix(pose.femurMatrices[side]);
        const femurWorld = femurDelta.clone().multiply(restToWorld(kinds[side].get('FEMUR').mesh));
        if (maxMatrixError(pelvisWorld.elements, pose.pelvisMatrices[side]) > 1e-10 ||
            maxMatrixError(femurWorld.elements, world[side].get('FEMUR').elements) > 1e-10) {
          throw Error('Bilateral local-to-world registration mismatch for '+side);
        }
        const relative = pelvisDelta.clone().invert().multiply(femurDelta);
        const hipRotation = new THREE.Quaternion().setFromRotationMatrix(relative).normalize();
        if (maxMatrixError(hipRotation.toArray(),pose.sides[side].hipRotation) > 1e-10) {
          throw Error('Bilateral pelvis-relative hip rotation mismatch for '+side);
        }
        const intersections = sidePairs[side].filter(([a,b]) => hit(side,a,side,b))
          .map(([a,b]) => a+'–'+b);
        const footMatrixError = Math.max(...fixedFoot[side].map(({index}) =>
          maxMatrixError(pose.sides[side].matrices[index], standing.sides[side].matrices[index])));
        legs[side] = {intersections, footMatrixError, groundGapMm:groundGapMm[side],
          hip:queries.get(side).classify(hipRotation)};
      }
      const crossSideIntersections = otherPairs.filter(([r,l]) => hit('r',r,'l',l)).map(([r,l]) => 'r:'+r+'–l:'+l);
      const accepted = !crossSideIntersections.length && sides.every(side => {
        const leg = legs[side];
        return !leg.intersections.length && leg.hip.allowed && leg.footMatrixError === 0 &&
          leg.groundGapMm >= -softContactThresholds.penetrationMm;
      });
      samples.push({ankleAdvanceDeg:pose.ankleAdvanceDeg, accepted, legs, crossSideIntersections});
      await new Promise(resolve => setTimeout(resolve, 0));
    }
    return {
      schema:'ct-bilateral-surface-v1', rigReference:reference,
      scope:'Exact registered CT surfaces at sampled fixed-foot poses. Hip head seating uses the existing gate. Soft tissue compression and whole-body balance are outside the surface sweep.',
      inputsSha256:candidate.inputsSha256, registrations,
      pairTestsPerSample:{right:sidePairs.r.length, left:sidePairs.l.length, crossSide:otherPairs.length, hipSeating:2},
      sidePairs, samples, firstRejected:samples.find(row => !row.accepted) ?? null,
    };
  } finally {
    for (const query of queries.values()) query.dispose();
    for (const tree of trees) {tree.boundsTree=null; tree.dispose();}
  }
}
