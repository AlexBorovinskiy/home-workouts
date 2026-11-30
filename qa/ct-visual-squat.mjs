// A procedural standing-to-standing profile. Units are seconds and metres.
export const visualSquatDuration = 3;
export const visualSquatFps = 24;

// Standing parameters reproduced from aligned-shank-3 in CT QA run 46462488061.
// They seed the visual cycle without running the strict stance search.
export const visualSquatStance = {
  source:'aligned-shank-3',
  v:[0,0,0,
    5.361383457429151,-5.0983800111168485,-15.581852104244831,20,-23,
    4.31761644777511,4.693834582686631,4.869195301163142,18,-35],
  knee:{r:0,l:0},
  lean:10,
  floorY:-.9351702324641004
};

function ease(u) {
  const t = Math.min(1, Math.max(0, u));
  return t ** 3 * (10 + t * (-15 + 6 * t));
}

export function visualSquatSteering(progress) {
  return ease((progress - .2) / .5);
}

export function visualSquatSample(t) {
  const progress = t <= 1.5 ? ease((t - .25) / 1.125) : ease((2.75 - t) / 1.125);
  const phase = t <= .25 ? 'standing' : t < 1.375 ? 'descent' : t <= 1.625 ? 'bottom' :
    t < 2.75 ? 'ascent' : 'return';
  return {t, phase, progress};
}

// A single anterior/posterior pelvis target leaves two equations in height and
// lateral displacement. Intersect the two ankle-centred limb spheres at that X
// to preserve the physically posed length of both limbs.
export function plantedPelvisTranslation(THREE, legs, preferred, previous) {
  const [a, b] = legs;
  const dy = b.center.y - a.center.y, dz = b.center.z - a.center.z;
  const distance = Math.hypot(dy, dz);
  if (distance < 1e-8) return null;
  const uy = dy / distance, uz = dz / distance;
  const offsets = [0, .005, -.005, .01, -.01, .02, -.02, .035, -.035, .05, -.05];
  let best = null, bestScore = Infinity;
  for (const offset of offsets) {
    const x = preferred.x + offset;
    const r2 = a.length ** 2 - (x - a.center.x) ** 2;
    const s2 = b.length ** 2 - (x - b.center.x) ** 2;
    const along = (r2 - s2 + distance ** 2) / (2 * distance);
    const h2 = r2 - along ** 2;
    if (r2 < 0 || s2 < 0 || h2 < -1e-12) continue;
    const h = Math.sqrt(Math.max(0, h2));
    for (const sign of [-1, 1]) {
      const y = a.center.y + uy * along - uz * h * sign;
      const z = a.center.z + uz * along + uy * h * sign;
      if (y <= Math.max(a.center.y, b.center.y)) continue;
      const score = 2 * Math.abs(offset) + Math.abs(z - preferred.z) + .25 * Math.hypot(y - previous.y, z - previous.z);
      if (score < bestScore) {
        bestScore = score;
        best = new THREE.Vector3(x, y, z);
      }
    }
  }
  return best;
}

function chordBasis(THREE, chord, front) {
  const x = chord.clone().normalize();
  const y = front.clone().addScaledVector(x, -front.dot(x));
  if (y.lengthSq() < 1e-14) return null;
  y.normalize();
  return new THREE.Matrix4().makeBasis(x, y, x.clone().cross(y));
}

export function plantedFemurRotation(THREE, sourceChord, sourceAxis, targetChord, targetAxis) {
  const source = chordBasis(THREE, sourceChord, sourceAxis);
  const target = chordBasis(THREE, targetChord, targetAxis);
  if (!source || !target) return null;
  return target.multiply(source.transpose());
}

export function visualSquatFramePrefix(index) {
  return 'visual-squat-' + String(index).padStart(5, '0');
}
