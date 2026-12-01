const sides = ['L', 'R'];

function bodyOrientation(THREE, frame, index) {
  const rows = frame.rotations?.[index];
  if (rows?.length !== 3 || !rows.every(row => row.length === 3 && row.every(Number.isFinite))) {
    throw new Error('Missing native shoulder body orientation');
  }
  const [x, y, z] = rows;
  const matrix = new THREE.Matrix4().set(
    ...x, 0, ...y, 0, ...z, 0, 0, 0, 0, 1,
  );
  return new THREE.Quaternion().setFromRotationMatrix(matrix).normalize();
}

function relativeAxis(THREE, neutral, raised, parent, child) {
  const local = frame => bodyOrientation(THREE, frame, parent).invert()
    .multiply(bodyOrientation(THREE, frame, child));
  const delta = local(raised).multiply(local(neutral).invert()).normalize();
  const axis = new THREE.Vector3(delta.x, delta.y, delta.z);
  if (axis.lengthSq() < 1e-12) throw new Error('Missing native shoulder rotation axis');
  return axis.multiplyScalar(delta.w < 0 ? -1 : 1).normalize();
}

// The native AAH arm-raise sequence supplies directions in the anatomical
// parent frames. The visual correction takes its amplitudes separately.
export function deriveVisualSquatGirdleAxes(THREE, {bodyNames, sequences}) {
  const frames = sequences.find(sequence => sequence.id === 'arms')?.frames;
  if (!frames || frames.length < 2) throw new Error('Missing native arm-raise sequence');
  const neutral = frames[0], raised = frames.at(-1);
  const byName = new Map(bodyNames.map((name, index) => [name, index]));
  const sternum = byName.get('sternum');
  return Object.fromEntries(sides.map(side => {
    const clavicle = byName.get(side + 'A_clavicle');
    const scapula = byName.get(side + 'A_scapula');
    return [side, {
      sternum: relativeAxis(THREE, neutral, raised, sternum, clavicle),
      clavicle: relativeAxis(THREE, neutral, raised, clavicle, scapula),
    }];
  }));
}

function rotationAbout(THREE, rotation, pivot) {
  const delta = new THREE.Matrix4().makeRotationFromQuaternion(rotation);
  return delta.setPosition(pivot.clone().sub(pivot.clone().applyMatrix4(delta)));
}

// World-frame mesh deltas. SC is fixed, AC follows the clavicle and the GH
// pivot follows the scapula. Arm solving starts at that transported GH point.
export function solveVisualSquatGirdle(THREE, {axes, anchors, progress, clavicleDeg, scapulaDeg}) {
  if (!(progress >= 0 && progress <= 1) || ![clavicleDeg, scapulaDeg].every(Number.isFinite)) {
    throw new Error('Invalid visual squat shoulder correction');
  }
  const radians = Math.PI / 180;
  const scAngle = clavicleDeg * progress;
  const acAngle = scapulaDeg * progress;
  return Object.fromEntries(sides.map(side => {
    const {sc, ac, gh, sternumRotation, clavicleRotation} = anchors[side];
    const scAxis = axes[side].sternum.clone().applyQuaternion(sternumRotation);
    const scRotation = new THREE.Quaternion().setFromAxisAngle(scAxis, scAngle * radians);
    const clavicle = rotationAbout(THREE, scRotation, sc);
    const movedAC = ac.clone().applyMatrix4(clavicle);
    const acAxis = axes[side].clavicle.clone().applyQuaternion(clavicleRotation).applyQuaternion(scRotation);
    const acRotation = new THREE.Quaternion().setFromAxisAngle(acAxis, acAngle * radians);
    const scapula = rotationAbout(THREE, acRotation, movedAC).multiply(clavicle);
    const thoraxRotation = acRotation.clone().multiply(scRotation);
    return [side, {
      clavicle,
      scapula,
      sc: sc.clone(),
      ac: movedAC,
      gh: gh.clone().applyMatrix4(scapula),
      diagnostics: {
        clavicleRotationDeg: Math.abs(scAngle),
        scapulaRelativeClavicleDeg: Math.abs(acAngle),
        scapulaRelativeThoraxDeg: thoraxRotation.angleTo(new THREE.Quaternion()) / radians,
      },
    }];
  }));
}
