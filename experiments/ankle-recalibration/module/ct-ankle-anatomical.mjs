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
