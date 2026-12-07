import {captureVisualSquatUpperAnchors, createVisualSquatUpper} from './ct-visual-squat-upper.mjs';
import {solveVisualSquatGirdle} from './ct-visual-squat-girdle.mjs';
import {visualSquatMeshKey} from './ct-visual-squat-orbit.mjs';

const sides = ['R', 'L'];
const armLinks = ['upperarm', 'forearm', 'hand'];
const cervicalChain = ['cerv7', 'cerv6', 'cerv5', 'cerv4', 'cerv3', 'cerv2', 'cerv1', 'skull'];
const defaultCervicalWeights = [4.1, 12.3, 17.1, 19.4, 14.9, 9.5, 13.7, 6.3];

function uniqueBone(entries, group, body) {
  const found = entries.filter(row => row.group === group && row.body === body);
  if (found.length !== 1) throw Error(`Missing unique ${group} ${body} for r4 appendages`);
  return found[0];
}

function meshEntries(keys) {
  return keys.map((id, index) => {
    const [group, , body] = JSON.parse(id);
    return {id, group, body, index};
  });
}

function readMatrix(THREE, values) {
  if (values?.length !== 16 || !values.every(Number.isFinite)) throw Error('Invalid appendage pose matrix');
  return new THREE.Matrix4().fromArray(values);
}

function readPoint(THREE, values) {
  if (values?.length !== 3 || !values.every(Number.isFinite)) throw Error('Invalid appendage joint point');
  return new THREE.Vector3().fromArray(values);
}

/** Record the already fitted CT/AAH pivots in the archived standing frame. */
export function captureCtV5dR4AppendageReference(THREE, {track, joints, meshes, jointPoint, acPoint, girdleAxes}) {
  const entries = meshEntries(track.meshKeys);
  const byKey = new Map(meshes.filter(mesh => mesh.isMesh).map(mesh => [visualSquatMeshKey(mesh), mesh]));
  function bind(group, body) {
    const {id, index} = uniqueBone(entries, group, body);
    const mesh = byKey.get(id);
    if (!mesh) throw Error('Live appendage registration is missing ' + id);
    if (mesh.matrixAutoUpdate) mesh.updateMatrix();
    const archived = readMatrix(THREE, track.frames[0].matrices[index]);
    const reference = mesh.matrix.clone();
    return {toArchived: archived.multiply(reference.clone().invert()), reference};
  }

  const armBinds = Object.fromEntries(sides.map(side => [side, {
    clavicle: bind('CTShoulder', side + 'A_clavicle').toArchived,
    arm: bind('AAH', side + 'A1H').toArchived,
  }]));
  const sternumBind = bind('CTThorax', 'sternum').toArchived;
  const toArchive = joint => {
    const side = joint.joint[0];
    if (joint.joint.endsWith('_sternoclavicular')) return sternumBind;
    if (Object.hasOwn(armBinds, side) && joint.joint.startsWith(side + 'A')) return armBinds[side].arm;
    return bind('CTNeck', joint.parent).toArchived;
  };
  const standing = captureVisualSquatUpperAnchors(THREE, joints,
    joint => readPoint(THREE, jointPoint(joint)).applyMatrix4(toArchive(joint)).toArray());
  const byName = new Map(joints.map(joint => [joint.joint, joint]));
  const girdle = Object.fromEntries(sides.map(side => [side, {
    sc: readPoint(THREE, jointPoint(byName.get(side + 'A_sternoclavicular'))).applyMatrix4(sternumBind).toArray(),
    ac: readPoint(THREE, acPoint(side)).applyMatrix4(armBinds[side].clavicle).toArray(),
    sternumAxis: girdleAxes[side].sternum.toArray(),
    clavicleAxis: girdleAxes[side].clavicle.toArray(),
  }]));
  return {
    schema: 'ct-v5d-r4-appendage-reference-v1',
    rigReference: track.rigReference,
    arms: Object.fromEntries(sides.map(side => [side, standing.arms[side].map(point => point.toArray())])),
    cervical: Object.fromEntries(Object.entries(standing.cervical).map(([body, point]) => [body, point.toArray()])),
    girdle,
    neutralSkullMatrix: bind('CTSkull', 'skull').reference.toArray(),
  };
}

function quaternionOf(THREE, matrix) {
  return new THREE.Quaternion().setFromRotationMatrix(new THREE.Matrix4().extractRotation(matrix)).normalize();
}

/** Add a visual arm raise and gaze to the nominal poses without changing the source clock. */
export function applyCtV5dR4Appendages({
  THREE, track, reference, clavicleDeg = 5, scapulaDeg = 12, gazeDownDeg = 10, rightArmSwivel = null,
  cervicalWeights = defaultCervicalWeights,
}) {
  if (reference?.schema !== 'ct-v5d-r4-appendage-reference-v1' || reference.rigReference !== track.rigReference) {
    throw Error('Appendage anchors must match the archived CT registration');
  }
  const entries = meshEntries(track.meshKeys);
  const skull = uniqueBone(entries, 'CTSkull', 'skull').index;
  const sternum = uniqueBone(entries, 'CTThorax', 'sternum').index;
  const clavicle = Object.fromEntries(sides.map(side => [side,
    uniqueBone(entries, 'CTShoulder', side + 'A_clavicle').index]));
  const poseMatrix = (frame, index) => readMatrix(THREE, frame.matrices[index]);
  if (rightArmSwivel && (
    ![rightArmSwivel.startDeg, rightArmSwivel.fullDeg, rightArmSwivel.angleDeg].every(Number.isFinite) ||
    rightArmSwivel.fullDeg <= rightArmSwivel.startDeg ||
    track.frames.some(frame => !Number.isFinite(frame.shoulderFlexDeg) || !Number.isFinite(frame.trunkDeg))
  )) throw Error('Invalid right arm swivel calibration or missing arm and trunk angles');
  const standing = track.frames[0];
  const upperMove = frame => readMatrix(THREE, frame.upperMove);
  const peakDepth = Math.max(...track.frames.map(frame => frame.pelvisDropMm));
  if (!(peakDepth > 0) || !Number.isFinite(peakDepth)) throw Error('Missing squat depth for appendage timing');

  const baseAnchors = {
    arms: Object.fromEntries(sides.map(side => [side, reference.arms[side].map(values => readPoint(THREE, values))])),
    cervical: Object.fromEntries(cervicalChain.map(body => [body, readPoint(THREE, reference.cervical[body])])),
  };
  const anchorsFor = move => ({
    arms: Object.fromEntries(sides.map(side => [side,
      baseAnchors.arms[side].map(point => point.clone().applyMatrix4(move))])),
    cervical: Object.fromEntries(cervicalChain.map(body => [body,
      baseAnchors.cervical[body].clone().applyMatrix4(move)])),
  });
  const storedGirdle = Object.fromEntries(sides.map(side => [side, {
    sc: readPoint(THREE, reference.girdle[side].sc),
    ac: readPoint(THREE, reference.girdle[side].ac),
  }]));
  const axes = Object.fromEntries(sides.map(side => [side, {
    sternum: readPoint(THREE, reference.girdle[side].sternumAxis).normalize(),
    clavicle: readPoint(THREE, reference.girdle[side].clavicleAxis).normalize(),
  }]));
  const headTarget = new THREE.Matrix4().makeRotationZ(-gazeDownDeg * Math.PI / 180)
    .multiply(upperMove(standing)).multiply(readMatrix(THREE, reference.neutralSkullMatrix));
  const solveUpper = createVisualSquatUpper(THREE, anchorsFor(upperMove(standing)),
    headTarget, poseMatrix(standing, skull), cervicalWeights);

  const frames = track.frames.map(frame => {
    const depth = THREE.MathUtils.clamp(frame.pelvisDropMm / peakDepth, 0, 1);
    const progress = Number.isFinite(frame.shoulderFlexDeg) ? THREE.MathUtils.clamp(frame.shoulderFlexDeg / 90, 0, 1) :
      depth * depth * (3 - 2 * depth);
    if (progress === 0) return frame;
    const move = upperMove(frame);
    const anchors = anchorsFor(move);
    const sternumRotation = quaternionOf(THREE, poseMatrix(frame, sternum));
    const girdleAnchors = Object.fromEntries(sides.map(side => [side, {
      sc: storedGirdle[side].sc.clone().applyMatrix4(move),
      ac: storedGirdle[side].ac.clone().applyMatrix4(move),
      gh: anchors.arms[side][0],
      sternumRotation,
      clavicleRotation: quaternionOf(THREE, poseMatrix(frame, clavicle[side])),
    }]));
    const girdle = solveVisualSquatGirdle(THREE, {axes, anchors: girdleAnchors, progress, clavicleDeg, scapulaDeg});
    for (const side of sides) {
      for (const point of anchors.arms[side]) point.applyMatrix4(girdle[side].scapula);
    }
    const {transforms, diagnostics} = solveUpper({anchors, progress, headRotation: poseMatrix(frame, skull)});
    if (rightArmSwivel) {
      // Rotate the rigid chain about the fitted GH-to-hand line so the hand target
      // and the relative transforms within the arm stay fixed.
      const {startDeg, fullDeg, angleDeg, mirrored} = rightArmSwivel;
      const relativeFlexDeg = frame.shoulderFlexDeg - frame.trunkDeg;
      const weight = THREE.MathUtils.smoothstep(relativeFlexDeg, startDeg, fullDeg);
      for (const side of mirrored ? sides : ['R']) {
        const armSwivelDeg = (side === 'R' ? angleDeg : -angleDeg) * weight;
        const armDiagnostics = diagnostics.arms[side];
        armDiagnostics.swivelDeg = armSwivelDeg;
        if (armSwivelDeg === 0) continue;
        const points = anchors.arms[side];
        const arm = transforms.arms[side];
        const shoulder = points[0];
        const hand = points[3].clone().applyMatrix4(arm.hand);
        const axis = hand.sub(shoulder);
        if (axis.lengthSq() < 1e-12) throw Error(`Degenerate ${side} arm swivel axis`);
        const swivel = new THREE.Matrix4().makeRotationAxis(axis.normalize(), THREE.MathUtils.degToRad(armSwivelDeg));
        swivel.setPosition(shoulder.clone().sub(shoulder.clone().applyMatrix4(swivel)));
        for (const link of armLinks) arm[link].premultiply(swivel);
        const posed = [shoulder, ...armLinks.map((link, index) => points[index + 1].clone().applyMatrix4(arm[link]))];
        armDiagnostics.forwardCosines = posed.slice(1).map((end, index) =>
          end.clone().sub(posed[index]).normalize().x);
      }
    }
    const matrices = entries.map(({group, body, index}) => {
      let correction;
      if (group === 'CTSkull') correction = transforms.head;
      else if (group === 'CTNeck') correction = transforms.cervical[body];
      else if (group === 'CTShoulder' && body.endsWith('_clavicle')) correction = girdle[body[0]].clavicle;
      else if (group === 'CTShoulder' && body.endsWith('_scapula')) correction = girdle[body[0]].scapula;
      else if (group === 'AAH') {
        const arm = /^([RL])A([1-9])/.exec(body);
        if (!arm) throw Error('Unrecognised AAH arm segment ' + body);
        const [, side, segment] = arm;
        const link = armLinks[Math.min(Number(segment), 3) - 1];
        correction = transforms.arms[side][link].clone().multiply(girdle[side].scapula);
      }
      return correction ? poseMatrix(frame, index).premultiply(correction).toArray() : frame.matrices[index];
    });
    const jointClosureMm = {};
    for (const side of sides) {
      const {sc, ac, gh} = girdleAnchors[side];
      const {clavicle, scapula} = girdle[side];
      const {upperarm, forearm, hand} = transforms.arms[side];
      const [, elbow, wrist] = anchors.arms[side];
      jointClosureMm[side] = {
        sternoclavicular: sc.clone().applyMatrix4(clavicle).distanceTo(sc) * 1000,
        acromioclavicular: ac.clone().applyMatrix4(clavicle).distanceTo(ac.clone().applyMatrix4(scapula)) * 1000,
        shoulder: gh.clone().applyMatrix4(upperarm).distanceTo(gh) * 1000,
        elbow: elbow.clone().applyMatrix4(upperarm).distanceTo(elbow.clone().applyMatrix4(forearm)) * 1000,
        wrist: wrist.clone().applyMatrix4(forearm).distanceTo(wrist.clone().applyMatrix4(hand)) * 1000,
      };
    }
    return {...frame, matrices, appendages: {...diagnostics, progress, jointClosureMm}};
  });

  return {...track, frames, appendages: {
    clavicleDeg, scapulaDeg, gazeDownDeg,
    ...(rightArmSwivel && {rightArmSwivel}),
    ...(cervicalWeights !== defaultCervicalWeights && {cervicalWeights}),
    method: 'Depth-synchronised visual arm raise with fixed fitted pivots and cervical gaze correction',
    source: 'Archived standing CT/AAH attachment coordinates and native arm-raise axes',
  }};
}
