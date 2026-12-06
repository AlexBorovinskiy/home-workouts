const sides = ['R', 'L'];
const links = ['upperarm', 'forearm', 'hand'];
const cervicalChain = ['cerv7', 'cerv6', 'cerv5', 'cerv4', 'cerv3', 'cerv2', 'cerv1', 'skull'];

export function captureVisualSquatUpperAnchors(THREE, joints, jointPoint) {
  const byName = new Map(joints.map(joint => [joint.joint, joint]));
  const cervicalJoints = new Map(joints.map(joint => [joint.child, joint.joint]));
  function point(name) {
    const joint = byName.get(name);
    if (!joint) throw new Error('Missing visual squat joint ' + name);
    const xyz = jointPoint(joint);
    if (!Array.isArray(xyz) || xyz.length !== 3 || !xyz.every(Number.isFinite)) {
      throw new Error('Invalid visual squat joint ' + name);
    }
    return new THREE.Vector3().fromArray(xyz);
  }

  return {
    cervical: Object.fromEntries(cervicalChain.map(body => [body, point(cervicalJoints.get(body))])),
    arms: Object.fromEntries(sides.map(side => [
      side,
      [
        point(side + 'A_shoulder2'),
        point(side + 'A1H_' + side + 'A2U'),
        point(side + 'A2R_' + side + 'A3L'),
        point(side + 'A4M2_' + side + 'A5P2').lerp(
          point(side + 'A4M5_' + side + 'A5P5'), .5),
      ],
    ])),
  };
}

function directions(points) {
  return points.slice(1).map((end, i) => {
    const delta = end.clone().sub(points[i]);
    if (delta.lengthSq() < 1e-12) throw new Error('Degenerate visual squat arm link');
    return delta.normalize();
  });
}

function rotationAbout(THREE, rotation, pivot) {
  const matrix = new THREE.Matrix4().makeRotationFromQuaternion(rotation);
  return matrix.setPosition(pivot.clone().sub(pivot.clone().applyMatrix4(matrix)));
}

function rotationOf(THREE, matrix) {
  return new THREE.Quaternion().setFromRotationMatrix(
    new THREE.Matrix4().extractRotation(matrix)).normalize();
}

// Viewer-only approximation. The CT pelvis, torso and shoulder girdle stay in
// their assembled pose. Existing registered anchors supply the chain lengths.
export function createVisualSquatUpper(THREE, standingAnchors, headTargetRotation,
  standingHeadRotation = headTargetRotation, cervicalWeights = cervicalChain.map(() => 1)) {
  const forward = new THREE.Vector3(1, 0, 0);
  if (cervicalWeights.length !== cervicalChain.length ||
      !cervicalWeights.every(weight => Number.isFinite(weight) && weight > 0)) {
    throw new Error('Invalid cervical weights');
  }
  const totalWeight = cervicalWeights.reduce((sum, weight) => sum + weight, 0);
  const targetHead = rotationOf(THREE, headTargetRotation);
  const standingHead = rotationOf(THREE, standingHeadRotation);
  const standing = Object.fromEntries(sides.map(side => [
    side,
    directions(standingAnchors.arms[side]).map(direction => ({
      direction,
      swing: new THREE.Quaternion().setFromUnitVectors(direction, forward),
    })),
  ]));

  return ({anchors, headRotation, progress}) => {
    if (!(progress >= 0 && progress <= 1)) throw new Error('Invalid visual squat progress');
    const transforms = {arms: {}};
    const diagnostics = {arms: {}};
    for (const side of sides) {
      const current = anchors.arms[side];
      const posed = [current[0].clone()];
      let previous = new THREE.Matrix4();
      const sideTransforms = {};
      for (const [i, link] of links.entries()) {
        const pivot = posed[i];
        const from = current[i + 1].clone().applyMatrix4(previous).sub(pivot).normalize();
        const {direction, swing} = standing[side][i];
        const desired = direction.clone().applyQuaternion(
          new THREE.Quaternion().slerp(swing, progress));
        const turn = new THREE.Quaternion().setFromUnitVectors(from, desired);
        previous = rotationAbout(THREE, turn, pivot).multiply(previous);
        sideTransforms[link] = previous;
        posed.push(current[i + 1].clone().applyMatrix4(previous));
      }
      transforms.arms[side] = sideTransforms;
      diagnostics.arms[side] = {
        anchorErrorMm: Math.max(...links.map((link, i) =>
          current[i].clone().applyMatrix4(sideTransforms[link]).distanceTo(posed[i]))) * 1000,
        lengthErrorMm: Math.max(...links.map((_, i) => Math.abs(
          current[i].distanceTo(current[i + 1]) - posed[i].distanceTo(posed[i + 1])))) * 1000,
        forwardCosines: directions(posed).map(direction => direction.dot(forward)),
      };
    }

    const baseHead = rotationOf(THREE, headRotation);
    const desiredHead = standingHead.clone().slerp(targetHead, progress);
    const headCorrection = desiredHead.clone().multiply(baseHead.clone().invert());
    // Spread the world-space correction through pivots from C7/T1 to C1/skull.
    // Fractional rotations about one axis compose into the full correction.
    transforms.cervical = {};
    let accumulated = new THREE.Matrix4();
    let cervicalAnchorError = 0, maxCervicalAddedRotation = 0;
    for (const [i, body] of cervicalChain.entries()) {
      const increment = new THREE.Quaternion().slerp(headCorrection, cervicalWeights[i] / totalWeight);
      const current = anchors.cervical[body];
      const pivot = current.clone().applyMatrix4(accumulated);
      accumulated = rotationAbout(THREE, increment, pivot).multiply(accumulated);
      transforms.cervical[body] = accumulated;
      cervicalAnchorError = Math.max(cervicalAnchorError,
        current.clone().applyMatrix4(accumulated).distanceTo(pivot));
      maxCervicalAddedRotation = Math.max(maxCervicalAddedRotation, increment.angleTo(new THREE.Quaternion()));
    }
    transforms.head = transforms.cervical.skull;
    diagnostics.cervicalAnchorErrorMm = cervicalAnchorError * 1000;
    diagnostics.maxCervicalAddedRotationDeg = maxCervicalAddedRotation * 180 / Math.PI;
    diagnostics.headOrientationErrorDeg = rotationOf(THREE, transforms.head)
      .multiply(baseHead).angleTo(desiredHead) * 180 / Math.PI;
    return {transforms, diagnostics};
  };
}

export function applyVisualSquatUpper(meshes, transforms) {
  for (const mesh of meshes) {
    if (!mesh.isMesh && !mesh.isLineSegments) continue;
    const {group, body} = mesh.userData;
    if (!body) continue;

    const arm = /^([RL])A([1-9])/.exec(body);
    let matrix;
    if (['CTSkull', 'MASI'].includes(group) && /^(skull|jaw)$/.test(body)) {
      matrix = transforms.head;
    } else if (['CTNeck', 'MASI'].includes(group) && /^cerv[1-7]$/.test(body)) {
      matrix = transforms.cervical[body];
    } else if (arm && (group === 'AAH' || group === 'CTShoulder' && arm[2] === '1')) {
      const link = arm[2] === '1' ? 'upperarm' : arm[2] === '2' ? 'forearm' : 'hand';
      matrix = transforms.arms[arm[1]][link];
    }
    if (!matrix) continue;

    if (mesh.matrixAutoUpdate) mesh.updateMatrix();
    mesh.matrix.premultiply(matrix);
    mesh.matrix.decompose(mesh.position, mesh.quaternion, mesh.scale);
    mesh.matrixWorldNeedsUpdate = true;
  }
}
