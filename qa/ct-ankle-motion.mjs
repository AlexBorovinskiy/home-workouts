// Pinned CT-only talocrural profile used by the squat reserve audit. Glide
// lookup tables are in millimetres. The hinge center is in metres in the
// reference CT coordinates. These support bounds do not model clinical ROM.
function freezeProfile(profile) {
  for (const row of [...profile.knots, ...profile.residual]) Object.freeze(row);
  for (const value of Object.values(profile)) Object.freeze(value);
  return Object.freeze(profile);
}

const ankleProfiles = Object.freeze({
  r: freezeProfile({
    center: [0.020554501261560307, -0.8813377929524339, 0.1811617337046643],
    axis: [-0.07300393947146874, 0.003013063093515664, 0.9973271009415321],
    range: [-25, 23],
    knots: [
      [-3.375,-2.25,-1.75], [-3.375,-2.125,-1.625], [-3.125,-1.875,-1.625], [-3.125,-1.75,-1.5], [-3,-1.625,-1.375], [-2.625,-1.375,-1.25],
      [-2.25,-1.25,-0.875], [-2,-1.125,-0.625], [-1.875,-1,-0.5], [-1.75,-0.75,-0.375], [-1.625,-0.5,-0.375], [-1.5,-0.25,-0.375],
      [-1.5,-0.125,-0.25], [-1.375,-0.125,-0.125], [-1.25,0,0], [-1.125,0,0], [-1,0,0], [-0.875,0,0],
      [-0.75,0,0], [-0.625,0,0], [-0.5,0,0], [-0.375,0,0], [-0.25,0,0], [-0.125,0,0],
      [0,0,0], [0,0,0], [0,0,0], [0,0,0], [0,0,-0.125], [0,0,-0.25],
      [0,0,-0.375], [0,0,-0.375], [0,0,-0.375], [0,0,-0.375], [0,0,-0.375], [0.125,0,-0.375],
      [0.25,0,-0.375], [0.25,0,-0.375], [0.125,-0.125,-0.5], [0,-0.25,-0.75], [-0.125,-0.375,-1.125], [-0.25,-0.625,-1.25],
      [-0.375,-0.75,-1.5], [-0.375,-0.875,-1.75], [-0.375,-1.125,-1.875], [-0.375,-1.25,-2], [-0.375,-1.5,-2.125], [-0.375,-1.625,-2.375],
      [-0.375,-1.75,-2.5],
    ],
    residual: [
      [1.125,0.125,-0.375,0.75], [0.875,0.125,-0.5,0.75], [0.875,0.125,-0.375,0.75], [1,0.25,-0.5,0.75], [0.75,0.25,-0.5,0.75], [0.75,0.25,-0.5,0.75],
      [0.5,0.25,-0.5,0.5], [0.5,0.5,-0.75,0.25], [0.5,0.5,-0.75,0.5], [0.75,0.375,-0.625,0.75], [0.75,0.25,-0.375,0.5], [0.375,0,0,0.5],
      [0.125,0.125,-0.375,0.5], [-0.125,0,-0.25,0.5], [0,0.125,-0.125,0.25], [0,0.375,-0.125,0.25], [-0.125,0.5,-0.125,0.25], [-0.25,0.625,-0.125,0.25],
      [-0.125,0.75,0.125,0.5], [-0.125,0.5,0.125,0.5], [-0.125,0.375,0.125,0.5], [0,0.375,0.125,0.5], [0,0.375,0,0.5], [-0.125,0.25,0,0.5],
      [-0.25,0.125,0,0.5], [0,0,0,0.5], [0.125,0.125,0,0.5], [-0.125,0.375,-0.125,0.5], [-0.375,0.75,-0.25,0.5], [-0.5,1,-0.125,0.25],
      [-0.375,1.125,0,0.25], [-0.5,1,0,0.25], [-0.75,0.75,0,0.25], [-0.5,0.625,0.125,0.25], [-0.375,0.5,0.125,0.25], [-0.375,0.25,0.125,0.25],
      [-0.625,0,-0.125,0.25], [-0.875,0,-0.375,0.25], [-0.75,0,-0.375,0.25], [-0.75,0,-0.375,0.5], [-0.625,-0.125,-0.5,0.5], [-0.5,0,-0.375,0.5],
      [-0.5,0,-0.375,0.5], [-0.25,0,-0.25,0.5], [-0.25,0,-0.25,0.25], [-0.375,0,-0.125,0.25], [-0.375,0,-0.125,0.25], [-0.25,0,-0.125,0.25],
      [-0.25,0,-0.125,0.25],
    ],
  }),
  l: freezeProfile({
    center: [0.020724203617134812, -0.8781332523874819, -0.15838618451728453],
    axis: [0.1253637128503148, 0.12093161017279162, 0.9847128947878158],
    range: [-16, 21],
    knots: [
      [0.375,0.125,0.375], [0.125,0.125,0.125], [0,0.25,0], [0,0.375,-0.125], [-0.125,0.5,-0.25], [-0.25,0.625,-0.25],
      [-0.5,0.625,-0.25], [-0.5,0.75,-0.25], [-0.5,0.75,-0.125], [-0.5,0.75,0], [-0.375,0.625,0], [-0.25,0.5,0],
      [-0.125,0.375,0], [0,0.25,0], [0,0.125,0], [0,0,0], [0,0,0], [0,0,0],
      [0,-0.125,0], [0,-0.25,0.125], [0,-0.375,0.25], [0,-0.5,0.375], [0,-0.625,0.375], [0,-0.625,0.375],
      [0,-0.625,0.375], [0,-0.625,0.375], [0,-0.75,0.375], [0,-0.875,0.375], [0,-1,0.375], [0.125,-1.25,0.375],
      [0.25,-1.375,0.5], [0.375,-1.5,0.625], [0.375,-1.75,0.625], [0.5,-1.875,0.75], [0.375,-2,1], [0.25,-2.125,1.375],
      [0,-2.25,1.75], [-0.25,-2.375,2.125],
    ],
    residual: [
      [-0.375,-0.375,0.625,1], [-0.125,-0.125,0.625,0.75], [0,-0.125,0.5,0.75], [0.125,0,0.5,0.75], [0.25,0,0.5,0.75], [0.25,0,0.5,0.75],
      [0.5,0.125,0.25,0.75], [0.375,0.125,0.125,0.75], [0,0.125,0,0.75], [-0.125,0.125,0.125,0.75], [-0.375,0.25,0.25,0.75], [-0.5,0.5,0.125,0.75],
      [-0.5,0.5,0,0.5], [-0.5,0.5,0,0.5], [-0.375,0.375,-0.125,0.5], [-0.125,0.125,-0.125,0.5], [0,0,0,0.5], [-0.125,0.125,-0.125,0.5],
      [-0.25,0.375,0,0.5], [-0.375,0.5,0,0.5], [-0.625,0.5,0.25,0.5], [-0.625,0.625,0.25,0.5], [-0.75,0.75,0.25,0.5], [-0.5,0.75,0.25,0.25],
      [-0.5,0.5,0.25,0.25], [-0.75,0.25,0.25,0.25], [-0.875,0.25,0.375,0.25], [-0.625,0.25,0.625,0.25], [-0.875,0.25,0.875,0.25], [-1.125,0.25,0.75,0.5],
      [-1.125,0.25,0.875,0.5], [-1.375,0.125,0.875,0.5], [-1.375,0.125,0.875,0.75], [-1.25,0.125,0.625,0.75], [-1.5,0.125,0.75,0.75], [-1.5,0.125,1,0.5],
      [-1.25,0.125,0.75,0.5], [-1.25,0.125,0.75,0.5],
    ],
  }),
});

const degreesToRadians = Math.PI / 180;
const oldRangeToleranceDeg = 1e-6;

export function ctAnkleProfile(side) {
  if (side !== 'r' && side !== 'l') throw new Error('Invalid CT ankle side ' + side);
  return ankleProfiles[side];
}

export function sampleCtAnkle(side, degrees) {
  const {range: [lo, hi], knots, residual} = ctAnkleProfile(side);
  if (!Number.isFinite(degrees) || degrees < lo - oldRangeToleranceDeg || degrees > hi + oldRangeToleranceDeg) {
    return null;
  }
  const u = Math.max(lo, Math.min(hi, degrees)) - lo;
  const i = Math.min(knots.length - 2, Math.floor(u));
  const fraction = u - i;
  const lerp = (a, b) => a + (b - a) * fraction;
  return {
    glide: knots[i].map((value, j) =>
      (lerp(value, knots[i + 1][j]) + lerp(residual[i][j], residual[i + 1][j])) * .001),
    fibulaScale: lerp(residual[i][3], residual[i + 1][3]),
  };
}

function jointMotion(THREE, center, axis, radians, glide) {
  const hinge = new THREE.Matrix4().makeTranslation(...center.toArray())
    .multiply(new THREE.Matrix4().makeRotationAxis(axis, radians))
    .multiply(new THREE.Matrix4().makeTranslation(...center.clone().negate().toArray()));
  return new THREE.Matrix4().makeTranslation(...glide.toArray()).multiply(hinge);
}

export function ctTalocruralMotion(THREE, side, degrees) {
  const sample = sampleCtAnkle(side, degrees);
  if (!sample) return null;
  const profile = ctAnkleProfile(side);
  const pivot = new THREE.Vector3().fromArray(profile.center);
  const axis = new THREE.Vector3().fromArray(profile.axis).normalize();
  const glide = new THREE.Vector3().fromArray(sample.glide);
  return {
    delta: jointMotion(THREE, pivot, axis, degrees * degreesToRadians, glide),
    pivot,
    axis,
    angleDeg: degrees,
    glide,
    talarPivot: pivot.clone().add(glide),
    fibulaScale: sample.fibulaScale,
  };
}

// The caller provides the separately calibrated talocalcaneal pivot and axis
// and the sampled local glide in metres. The talocrural table is independent.
export function ctSubtalarMotion(THREE, {pivot, axis, angleDeg, glide}) {
  return jointMotion(THREE, pivot, axis, angleDeg * degreesToRadians, glide);
}

// Frozen subtalar glide from the registered CT comparison in QA run #24.
const subtalarProfiles = Object.freeze({
  r: freezeSubtalarProfile({
    center: [0.016795294870927298, -0.8940215801785336, 0.17807933499738032],
    axis: [0.9242488232085179, 0.2376192798811762, 0.29883304808274064],
    range: [-15, 9],
    bump: [-14, [0.00459460082258125, -0.010963992571805595, -0.003864001833142351]],
    knots: [
      [-0.273717202,0.055384791,0.375181847], [-0.194831751,0.206128384,0.327187528], [-0.148384707,0.304881899,0.388141735],
      [-0.004521788,0.300571222,0.285502178], [0.139341131,0.296260545,0.182862622], [0.092894087,0.19750703,0.121908414],
      [0.092894087,0.19750703,0.121908414], [0.092894087,0.19750703,0.121908414], [0.046447044,0.098753515,0.060954207],
      [0.046447044,0.098753515,0.060954207], [0,0,0], [0,0,0],
      [0,0,0], [0,0,0], [0,0,0],
      [0,0,0], [0,0,0], [0,0,0],
      [-0.111424512,0.056300755,-0.00630897], [0.032438407,0.051990078,-0.108948527], [-0.06045568,-0.145516952,-0.230856941],
      [-0.26477428,-0.286723227,-0.359074326], [-0.246243855,-0.540531012,-0.47467377], [-0.037403468,-0.69989596,-0.631958564],
      [-0.051311451,-1.005693823,-0.638609481],
    ],
  }),
  l: freezeSubtalarProfile({
    center: [0.01861779243187843, -0.8945416922251377, -0.15897227778696565],
    axis: [-0.872063040142498, -0.30692493611884386, 0.3811864866517013],
    range: [-15, 8],
    bump: [3, [-0.015129002555859748, -0.02215728667105958, -0.04219203632252508]],
    knots: [
      [0.048862119,-0.250474809,0.114016943], [0.081694665,-0.148938367,0.048921822], [0.114527211,-0.047401924,-0.016173299],
      [0.114527211,-0.047401924,-0.016173299], [0.152349717,0.007991292,0.089306791], [0.152349717,0.007991292,0.089306791],
      [0.114527211,-0.047401924,-0.016173299], [0.114527211,-0.047401924,-0.016173299], [0,0,0],
      [0,0,0], [0,0,0], [0,0,0],
      [0,0,0], [0,0,0], [0,0,0],
      [0,0,0], [0,0,0], [0,0,0],
      [0,0,0], [0.081694665,-0.148938367,0.048921822], [-0.021792933,-0.407404468,0.073631974],
      [-0.087458024,-0.610477353,0.203822217], [-0.153123115,-0.813550237,0.33401246], [-0.218788206,-1.016623122,0.464202702],
    ],
  }),
});

function freezeSubtalarProfile(profile) {
  for (const row of profile.knots) Object.freeze(row);
  Object.freeze(profile.bump[1]);
  for (const values of Object.values(profile)) Object.freeze(values);
  return Object.freeze(profile);
}

export function ctSubtalarProfile(side) {
  if (side !== 'r' && side !== 'l') throw new Error('Invalid CT ankle side ' + side);
  return subtalarProfiles[side];
}

export function sampleCtSubtalarGlideMm(THREE, side, degrees) {
  const {range: [lo, hi], knots, bump} = ctSubtalarProfile(side);
  if (!Number.isFinite(degrees) || degrees < lo - oldRangeToleranceDeg || degrees > hi + oldRangeToleranceDeg) {
    return null;
  }
  const q = Math.max(lo, Math.min(hi, degrees)) - lo;
  const i = Math.min(knots.length - 2, Math.floor(q)), t = q - i;
  const knot = index => new THREE.Vector3().fromArray(knots[index]);
  const tangent = index => {
    if (index === 0) return knot(1).sub(knot(0));
    if (index === knots.length - 1) return knot(index).sub(knot(index - 1));
    return knot(index + 1).sub(knot(index - 1)).multiplyScalar(.5);
  };
  const glide = knot(i).multiplyScalar(2*t*t*t-3*t*t+1)
    .addScaledVector(tangent(i), t*t*t-2*t*t+t)
    .addScaledVector(knot(i+1), -2*t*t*t+3*t*t)
    .addScaledVector(tangent(i+1), t*t*t-t*t);
  // Zero value and derivative at each endpoint keep the local correction smooth.
  if (i + lo === bump[0]) glide.addScaledVector(new THREE.Vector3().fromArray(bump[1]), 16*t*t*(1-t)*(1-t));
  return glide;
}

export function ctCalibratedSubtalarMotion(THREE, side, angleDeg) {
  const {center, axis} = ctSubtalarProfile(side);
  const glideMm = sampleCtSubtalarGlideMm(THREE, side, angleDeg);
  if (!glideMm) return null;
  return ctSubtalarMotion(THREE, {
    pivot: new THREE.Vector3().fromArray(center),
    axis: new THREE.Vector3().fromArray(axis),
    angleDeg,
    glide: glideMm.multiplyScalar(.001),
  });
}

// Isolated fibula offset in the original tibial reference frame. The supplied
// directions and endpoint landmarks come from the same CT meshes as the audit.
export function ctFibulaMotion(THREE, {side, degrees, fibulaScale, head, tip, anterior, lateral}) {
  const [lo, hi] = ctAnkleProfile(side).range;
  const fraction = degrees / (hi - lo) * fibulaScale;
  const displacement = lateral.clone().multiplyScalar(fraction * .001)
    .addScaledVector(anterior, -fraction * .001);
  const externalRotation = -(side === 'r' ? 1 : -1) * 1.2 * fraction * degreesToRadians;
  const shaft = head.clone().sub(tip).normalize();
  const rotation = new THREE.Quaternion().setFromUnitVectors(
    tip.clone().sub(head).normalize(), tip.clone().add(displacement).sub(head).normalize())
    .multiply(new THREE.Quaternion().setFromAxisAngle(shaft, externalRotation)).normalize();
  return fibularRotationAboutHead(THREE, head, rotation);
}

function fibularRotationAboutHead(THREE, head, rotation) {
  return new THREE.Matrix4().makeTranslation(...head.toArray())
    .multiply(new THREE.Matrix4().makeRotationFromQuaternion(rotation))
    .multiply(new THREE.Matrix4().makeTranslation(...head.clone().negate().toArray()));
}

// Aim the distal landmark toward its requested offset in the tibial reference
// frame. The rotation preserves the proximal landmark and the shaft length.
export function ctFibulaResidual(THREE, {head, tip, distalShift}) {
  const from = tip.clone().sub(head);
  const to = from.clone().add(distalShift);
  if (![from.lengthSq(), to.lengthSq()].every(length => Number.isFinite(length) && length > 0)) {
    throw new Error('Degenerate fibular landmark direction');
  }
  const rotation = new THREE.Quaternion().setFromUnitVectors(from.normalize(), to.normalize());
  return fibularRotationAboutHead(THREE, head, rotation);
}

export function ctAnkleRangeReport(side) {
  const {center, axis, range} = ctAnkleProfile(side);
  return {
    side,
    supportedAngleDeg: [...range],
    neutralAngleDeg: 0,
    neutralGlideM: sampleCtAnkle(side, 0).glide,
    referenceFrame: 'Pinned CT neutral; reference bone frame at zero relative motion',
    pivotM: [...center],
    calibratedAxis: [...axis],
    interpretation: 'Engineering profile support bounds in the CT model; clinical ROM is unmeasured.',
  };
}
