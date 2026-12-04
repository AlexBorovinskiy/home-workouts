// Anatomical talocrural mechanism for the registered VHM CT rig (experimental).
// Axis: circular-cylinder fit to the talar trochlea at donor zero (claude/ankle-recalibration).
// Coordinates: reference CT rig metres, +X anterior, +Y superior, +Z anatomical right,
// the same frame as the pivot/axis of qa/ct-ankle-motion.mjs. Angles in degrees.
// "rotation" is measured from donor registration zero; "clinical" is the sagittal
// tibia-to-plantar-line angle (0 = shank perpendicular to the heel-MT1/MT5 line, + = dorsiflexion).
// No glide tables: the motion is a pure rotation about the fitted axis.
import profile from './profile.json' with {type: 'json'};

const toRad = Math.PI / 180;

export function anatomicalAnkleProfile(side) {
  const p = profile[side];
  if (!p) throw new Error('Unknown side ' + side);
  return p;
}

function interp(table, x, from, to) {
  if (!Number.isFinite(x)) return null;
  if (x < table[0][from] || x > table[table.length - 1][from]) return null;
  for (let i = 0; i < table.length - 1; i++) {
    const a = table[i], b = table[i + 1];
    if (x >= a[from] && x <= b[from]) {
      const u = b[from] === a[from] ? 0 : (x - a[from]) / (b[from] - a[from]);
      return a[to] + u * (b[to] - a[to]);
    }
  }
  return null;
}

export const rotationToClinical = (side, deg) => interp(anatomicalAnkleProfile(side).rotationToClinical, deg, 0, 1);
export const clinicalToRotation = (side, deg) => interp(anatomicalAnkleProfile(side).rotationToClinical, deg, 1, 0);

// Bony envelope for a given penetration tolerance key ('0', '0.5' or '1.0' mm).
export function anatomicalAnkleRange(side, toleranceKey = '0') {
  const r = anatomicalAnkleProfile(side).bonyRangeClinicalDeg[toleranceKey];
  if (!r) throw new Error('Unknown tolerance ' + toleranceKey);
  return r;
}

function about(THREE, centre, axis, radians) {
  return new THREE.Matrix4().makeTranslation(centre.x, centre.y, centre.z)
    .multiply(new THREE.Matrix4().makeRotationAxis(axis, radians))
    .multiply(new THREE.Matrix4().makeTranslation(-centre.x, -centre.y, -centre.z));
}

/**
 * Talus (and its subtree) delta relative to donor zero, in reference coordinates,
 * for a clinical angle. Returns null outside the requested bony envelope.
 * Same role as ctTalocruralMotion().delta; glide is always zero.
 */
export function anatomicalTalocruralMotion(THREE, side, clinicalDeg, {toleranceKey = '0', clamp = false} = {}) {
  const p = anatomicalAnkleProfile(side);
  const [lo, hi] = anatomicalAnkleRange(side, toleranceKey);
  let c = clinicalDeg;
  if (c < lo || c > hi) { if (!clamp) return null; c = Math.min(hi, Math.max(lo, c)); }
  const rotationDeg = clinicalToRotation(side, c);
  const centre = new THREE.Vector3(...p.centre);
  const axis = new THREE.Vector3(...p.axis).normalize();
  return {
    delta: about(THREE, centre, axis, rotationDeg * toRad),
    pivot: centre, axis, rotationDeg, clinicalDeg: c,
    glide: new THREE.Vector3(0, 0, 0), talarPivot: centre.clone(),
  };
}

// Subtalar rotation about the existing rig subtalar axis (pure rotation, no glide).
export function anatomicalSubtalarMotion(THREE, side, degrees) {
  const s = anatomicalAnkleProfile(side).subtalar;
  return about(THREE, new THREE.Vector3(...s.pivotM), new THREE.Vector3(...s.axis).normalize(), degrees * toRad);
}

// Standing solution with the original planted foot and tibia direction.
export const anatomicalStanding = side => anatomicalAnkleProfile(side).standing;

// ---- v2: subtalar (talocalcaneonavicular) and midtarsal mechanisms ----
// Subtalar: rotation of calcaneus + forefoot block about an axis through the talar head centre,
// chosen kinematically (talocalcaneal facets and talonavicular contact congruent). + = pronation.
export function anatomicalSubtalarMotionV2(THREE, side, degrees) {
  const p = anatomicalAnkleProfile(side).subtalarV2;
  if (degrees < -p.supinationRangeDeg - 1e-9 || degrees > p.pronationRangeDeg + 1e-9) return null;
  return about(THREE, new THREE.Vector3(...p.centre), new THREE.Vector3(...p.axis).normalize(), degrees * toRad);
}

// Midtarsal: forefoot block (navicular, cuboid, cuneiforms, metatarsals, phalanges) relative to the
// calcaneus about the longitudinal heel-to-talar-head axis, expressed in the donor-zero calcaneus frame.
export function anatomicalMidtarsalMotion(THREE, side, degrees) {
  const p = anatomicalAnkleProfile(side).midtarsal;
  return about(THREE, new THREE.Vector3(...p.centre), new THREE.Vector3(...p.axis).normalize(), degrees * toRad);
}

// Optional mortise accommodation: talus and fibula translate laterally along the talocrural axis,
// ramping to maxLateralShiftMm over rampDegBeyondStanding of talocrural rotation beyond standing.
export function mortiseShift(THREE, side, rotationDeg, standingRotationDeg) {
  const p = anatomicalAnkleProfile(side), m = p.mortiseAccommodation;
  const a = new THREE.Vector3(...p.axis).normalize();
  const lateral = (a.z > 0) === (side === 'r') ? a : a.clone().multiplyScalar(-1);
  const mm = Math.min(m.maxLateralShiftMm, m.maxLateralShiftMm * Math.max(0, rotationDeg - standingRotationDeg) / m.rampDegBeyondStanding);
  return new THREE.Matrix4().makeTranslation(lateral.x * mm / 1000, lateral.y * mm / 1000, lateral.z * mm / 1000);
}

/**
 * Reference-frame poses (tibia fixed at its donor placement) for the composed foot chain.
 * Returns deltas to premultiply the donor-zero local-to-world matrices of:
 * talus, calcaneus, forefoot block (all calcn-body meshes except the calcaneus, plus phalanges), fibula.
 */
export function anatomicalFootChain(THREE, side, {talocruralRotationDeg, subtalarDeg, midtarsalDeg, mortise = false, standingRotationDeg = null}) {
  const p = anatomicalAnkleProfile(side);
  const Rn = about(THREE, new THREE.Vector3(...p.centre), new THREE.Vector3(...p.axis).normalize(), talocruralRotationDeg * toRad);
  const S = mortise ? mortiseShift(THREE, side, talocruralRotationDeg, standingRotationDeg ?? p.standingV2.talocruralRotationDeg) : new THREE.Matrix4();
  const talus = S.clone().multiply(Rn);
  const Rs = anatomicalSubtalarMotionV2(THREE, side, subtalarDeg);
  if (!Rs) return null;
  const calcaneus = talus.clone().multiply(Rs);
  const forefoot = calcaneus.clone().multiply(anatomicalMidtarsalMotion(THREE, side, midtarsalDeg));
  return {talus, calcaneus, forefoot, fibula: S};
}

// ---- v3: symmetric lower limbs (experimental) ----
// Mirror a right-side triangle soup (x,y,z per vertex, 3 vertices per triangle) into the left side:
// negate z in the local frame and swap the 2nd and 3rd vertex of every triangle so normals stay outward.
export function mirrorPositionsRightToLeft(positions) {
  const out = new Float32Array(positions.length);
  for (let t = 0; t < positions.length; t += 9) {
    const v = [0, 6, 3];                  // vertex order 0,2,1
    for (let k = 0; k < 3; k++) {
      const src = t + v[k], dst = t + 3 * k;
      out[dst] = positions[src]; out[dst + 1] = positions[src + 1]; out[dst + 2] = -positions[src + 2];
    }
  }
  return out;
}

// Pose of the mirrored bone in the symmetric frame: S * M_right * S (column-major arrays).
export function mirrorPoseRightToLeft(m) {
  const s = [1, 1, -1, 1], out = new Array(16);
  for (let c = 0; c < 4; c++) for (let r = 0; r < 4; r++) out[c * 4 + r] = s[r] * m[c * 4 + r] * s[c];
  return out;
}

// Mirrored joint (pivot, axis) keeping the same angle sign for the same anatomical motion.
export const mirrorJoint = ({pivot, axis}) => ({pivot: [pivot[0], pivot[1], -pivot[2]], axis: [-axis[0], -axis[1], axis[2]]});
export const symmetricModel = () => profile.symmetric;
