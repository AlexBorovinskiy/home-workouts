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
