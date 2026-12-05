import {readFileSync} from 'node:fs';
import {Box3, Matrix4, Quaternion, Vector3} from './.inputs/baseline/opensim-lab/vendor/three-anatomy.mjs';
import {
  ctAnkleProfile, ctCalibratedSubtalarMotion, ctFibulaMotion,
  ctSubtalarMotion, ctSubtalarProfile, ctTalocruralMotion,
} from './.inputs/baseline/qa/ct-ankle-motion.mjs';
import {
  anatomicalAnkleProfile, anatomicalFootChain, mirrorPoseRightToLeft, symmetricModel,
} from './.inputs/claude/experiments/ankle-recalibration/module/ct-ankle-anatomical.mjs';

const THREE = {Matrix4, Quaternion, Vector3};
const dofs = ['talocrural', 'subtalar', 'midtarsal'];
const matrix = elements => new Matrix4().fromArray(elements);
const vector = values => new Vector3().fromArray(values);
const rad = Math.PI / 180;
const pinnedAtlas = new URL('./.inputs/claude/experiments/ankle-recalibration/data/atlas-data.json', import.meta.url);

export const symmetricReferenceMatrix = Object.freeze([...symmetricModel().standingToSymmetricFrame]);
const toSymmetric = matrix(symmetricReferenceMatrix);
const fromSymmetric = toSymmetric.clone().invert();

function assertSide(side) {
  if (side !== 'r' && side !== 'l') throw new RangeError('Expected CT side r or l');
}

function assertJoint(joint) {
  if (!dofs.includes(joint)) throw new RangeError('Unknown independent joint ' + joint);
}

function distalAndProximal(points, fraction) {
  const box = new Box3().setFromPoints(points);
  const reach = (box.max.y - box.min.y) * fraction;
  return [
    new Box3().setFromPoints(points.filter(point => point.y <= box.min.y + reach)).getCenter(new Vector3()),
    new Box3().setFromPoints(points.filter(point => point.y >= box.max.y - reach)).getCenter(new Vector3()),
  ];
}

function atlasWorldPoints(atlas, side, bone, limit) {
  const structure = atlas.sides[side];
  const index = structure.meshes.findIndex(mesh => mesh.name === bone);
  const zero = structure.motions.ankle.frames.find(frame => frame.angle === 0);
  const record = structure.meshes[index];
  if (!record?.positionsF32LE || !zero?.matrices[index]) throw Error('Missing registered ankle atlas mesh ' + bone);
  const bytes = Buffer.from(record.positionsF32LE, 'base64');
  if (bytes.length !== record.triangles * 36) throw Error('Unexpected mesh array size for ' + record.id);
  const transform = matrix(zero.matrices[index]);
  const vertices = bytes.length / 12;
  const stride = Math.max(1, Math.ceil(vertices / limit));
  const points = [];
  for (let i = 0; i < vertices; i += stride) {
    points.push(new Vector3(bytes.readFloatLE(i * 12), bytes.readFloatLE(i * 12 + 4), bytes.readFloatLE(i * 12 + 8))
      .applyMatrix4(transform));
  }
  return points;
}

function baselineFibulaReference(atlas, side) {
  // Same sampling strides, Y bands and AABB centres as the pinned reserve audit.
  const [distal, proximal] = distalAndProximal(atlasWorldPoints(atlas, side, 'TIBIA', 6000), .12);
  const tibialUp = proximal.sub(distal).normalize();
  const anterior = new Vector3(1, 0, 0).addScaledVector(tibialUp, -tibialUp.x).normalize();
  const lateral = anterior.clone().cross(tibialUp).normalize().multiplyScalar(side === 'r' ? 1 : -1);
  const [tip, head] = distalAndProximal(atlasWorldPoints(atlas, side, 'FIBULA', 10000), .07);
  return {head, tip, anterior, lateral};
}

function baselineRange(side, joint) {
  if (joint === 'talocrural') return [...ctAnkleProfile(side).range];
  if (joint === 'subtalar') return [...ctSubtalarProfile(side).range];
  return [0, 0];
}

function claudeRange(side, joint) {
  const profile = anatomicalAnkleProfile(side);
  if (joint === 'talocrural') {
    // Pinned conversion-table coverage; anatomicalFootChain keeps its native guard.
    return [profile.rotationToClinical[0][0], profile.rotationToClinical.at(-1)[0]];
  }
  if (joint === 'subtalar') return [-profile.subtalarV2.supinationRangeDeg || 0, profile.subtalarV2.pronationRangeDeg];
  // Pinned chain4 nonlinear search window; the native pure-rotation API has no clip.
  return [-25, 25];
}

function wrap(id, nativeSide, pose, range, details) {
  return Object.freeze({
    pose({side, talocrural = 0, subtalar = 0, midtarsal = 0, mortise = false, standingRotationDeg} = {}) {
      assertSide(side);
      if (![talocrural, subtalar, midtarsal].every(Number.isFinite) || typeof mortise !== 'boolean' ||
          (standingRotationDeg !== undefined && !Number.isFinite(standingRotationDeg))) {
        throw new TypeError('Expected finite donor-zero angles in degrees and a boolean mortise flag');
      }
      return pose(side, {talocrural, subtalar, midtarsal, mortise, standingRotationDeg});
    },
    range(side, joint) {
      assertSide(side);
      assertJoint(joint);
      return range(nativeSide(side), joint);
    },
    describe() {
      return {
        id,
        units: {translation: 'metres', angle: 'degrees'},
        transform: 'column-major donor-zero-relative deltas, premultiply registered rest matrices',
        ...details,
      };
    },
  });
}

function createBaseline(getAtlas) {
  const fibularReferences = new Map();
  return wrap('baseline', side => side, (side, {talocrural, subtalar, midtarsal, mortise}) => {
    if (midtarsal !== 0 || mortise) return null;
    const ankle = ctTalocruralMotion(THREE, side, talocrural);
    const hindfoot = ctCalibratedSubtalarMotion(THREE, side, subtalar);
    if (!ankle || !hindfoot) return null;
    if (!fibularReferences.has(side)) fibularReferences.set(side, baselineFibulaReference(getAtlas(), side));
    const {head, tip, anterior, lateral} = fibularReferences.get(side);
    const calcaneus = ankle.delta.clone().multiply(hindfoot);
    // The pinned reserve audit has a 0.3 right midfoot/subtalar coupling
    // and a fixed left midfoot. Neither side has an independent midtarsal DOF.
    const forefoot = calcaneus.clone();
    if (side === 'r') {
      const centre = new Vector3(.04131828902952476, -.912664275637475, .18689142116181065);
      const axis = vector(ctSubtalarProfile(side).axis);
      const coupling = ctSubtalarMotion(THREE, {pivot: centre, axis, angleDeg: subtalar * .3, glide: new Vector3()});
      forefoot.multiply(coupling);
    }
    const fibula = ctFibulaMotion(THREE, {side, degrees: talocrural, fibulaScale: ankle.fibulaScale,
      head, tip, anterior, lateral});
    return {
      talus: ankle.delta.toArray(), calcaneus: calcaneus.toArray(),
      forefoot: forefoot.toArray(), fibula: fibula.toArray(),
    };
  }, baselineRange, {
    source: '06ababdf2422a8d177bdf0bd4c829d3841e59604',
    referenceFrame: 'registered donor',
    angleConvention: 'Native signed donor-zero rotations. Positive subtalar is inversion.',
    forefoot: 'Pinned subtalar-coupled rotation right (0.3), no relative left rotation.',
    fibula: 'Pinned native fibula motion relative to the unchanged tibia.',
    ranges: 'Pinned engineering support bounds. Only zero independent midtarsal is supported.',
    mortise: false,
  });
}

function createClaude(symmetric) {
  const id = symmetric ? 'claude-symmetric' : 'claude-donor';
  const nativeSide = side => symmetric ? 'r' : side;
  return wrap(id, nativeSide, (side, {talocrural, subtalar, midtarsal, mortise, standingRotationDeg}) => {
    const chain = anatomicalFootChain(THREE, nativeSide(side), {
      talocruralRotationDeg: talocrural, subtalarDeg: subtalar, midtarsalDeg: midtarsal,
      mortise, standingRotationDeg,
    });
    if (!chain) return null;
    return Object.fromEntries(Object.entries(chain).map(([bone, delta]) => {
      if (!symmetric) return [bone, delta.toArray()];
      const elements = toSymmetric.clone().multiply(delta).multiply(fromSymmetric).toArray();
      return [bone, side === 'l' ? mirrorPoseRightToLeft(elements) : elements];
    }));
  }, claudeRange, {
    source: '87989c59a0b44d2ce71337f7402fc110ad10aa03',
    referenceFrame: symmetric ? 'registered symmetric reference' : 'registered donor',
    ...(symmetric && {referenceTransform: symmetricReferenceMatrix, reflection: 'S = diag(1,1,-1)'}),
    angleConvention: 'Native signed donor-zero rotations. Positive subtalar is pronation.',
    ranges: 'Talocrural conversion table and historical midtarsal search bounds describe sampling; the wrapped chain enforces the pinned subtalar guard.',
    mortise: 'Optional; disabled in strict comparison.',
  });
}

export function createMechanisms(atlas) {
  let loaded;
  const getAtlas = () => atlas ?? (loaded ??= JSON.parse(readFileSync(pinnedAtlas, 'utf8')));
  return Object.freeze({
    baseline: createBaseline(getAtlas),
    'claude-donor': createClaude(false),
    'claude-symmetric': createClaude(true),
  });
}

export const mechanisms = createMechanisms();
