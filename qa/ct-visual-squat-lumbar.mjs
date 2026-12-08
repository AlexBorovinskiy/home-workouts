// Visual flexion shares, from the sacrum toward the thorax.
// The standing lean already acts at L5–S1, so give it the smallest extra share.
export const visualLumbarFlexionShares = Object.freeze({
  lumbar5: .12,
  lumbar4: .24,
  lumbar3: .24,
  lumbar2: .22,
  lumbar1: .18,
});
const lumbarFlexionShare = new Map(Object.entries(visualLumbarFlexionShares));

// The baseline rig already contains the pelvis pose and the standing trunk lean.
// jointOrder is parent-first. Compose each hinge at its baseline anchor and
// inherit the full correction in the thorax, neck and shoulder subsystem.
export function applyVisualLumbarFlexion(THREE, baselineRig, jointOrder, extraLeanRad) {
  if (extraLeanRad === 0) return baselineRig;

  const sacrum = baselineRig.moves.get('sacrum');
  if (!sacrum || !Number.isFinite(extraLeanRad)) throw new Error('Invalid visual lumbar pose');
  const sagittalAxis = new THREE.Vector3(0, 0, 1).transformDirection(sacrum);
  const moves = new Map(baselineRig.moves);
  const joints = new Map(baselineRig.joints);
  const corrections = new Map();

  for (const {parent, child, joint} of jointOrder) {
    const inherited = corrections.get(parent);
    const share = lumbarFlexionShare.get(child);
    if (!inherited && !share) continue;

    const anchor = baselineRig.joints.get(joint);
    const body = baselineRig.moves.get(child);
    if (!anchor || !body) throw new Error('Missing visual lumbar chain anchor: ' + joint);

    let correction = inherited;
    if (share) {
      const hinge = new THREE.Matrix4().makeRotationAxis(sagittalAxis, -extraLeanRad * share);
      hinge.setPosition(anchor.clone().sub(anchor.clone().applyMatrix4(hinge)));
      correction = inherited ? inherited.clone().multiply(hinge) : hinge;
    }
    corrections.set(child, correction);
    moves.set(child, body.clone().premultiply(correction));
    joints.set(joint, anchor.clone().applyMatrix4(correction));
  }

  const upperCorrection = corrections.get('sternum');
  if (!upperCorrection || [...lumbarFlexionShare.keys()].some(body => !corrections.has(body))) {
    throw new Error('Incomplete visual lumbar chain');
  }
  return {
    ...baselineRig,
    moves,
    joints,
    upper: baselineRig.upper.clone().premultiply(upperCorrection)
  };
}
