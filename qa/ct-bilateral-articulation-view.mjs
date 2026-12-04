import {visualSquatMeshKey} from './ct-visual-squat-orbit.mjs';

const sides = ['r', 'l'];
const views = {
  front: {label: 'Спереди', direction: [1, .05, 0]},
  side: {label: 'Сбоку', direction: [0, .04, 1]},
  oblique: {label: 'Три четверти', direction: [1, .16, 1]},
  hips: {label: 'Тазобедренные суставы', direction: [1, .12, 1], region: 'hips'},
  knees: {label: 'Колени и надколенники', direction: [1, .10, 1], region: 'knees'},
};

function identifyMeshes(meshes, candidate) {
  const available = new Map();
  for (const mesh of meshes.filter(mesh => mesh.isMesh)) {
    const key = visualSquatMeshKey(mesh);
    const matches = available.get(key) ?? [];
    matches.push(mesh);
    available.set(key, matches);
  }
  const slots = [];
  for (const side of sides) {
    for (const [index, key] of candidate.meshKeys[side].entries()) {
      const match = available.get(key);
      if (match?.length !== 1) throw Error('Missing or ambiguous bilateral CT mesh ' + key);
      const region = /^(tibia|fibula|patella)_[rl]$/.test(match[0].userData.body) ? 'knees' : null;
      slots.push({mesh: match[0], matrix: sample => sample.sides[side].matrices[index], region});
    }
    const pelvis = meshes.filter(mesh => mesh.isMesh && mesh.userData.group === 'CTPelvis' &&
      mesh.userData.file === (side === 'r' ? 'HIP_RIGHT.stl' : 'HIP_LEFT.stl'));
    if (pelvis.length !== 1) throw Error('Missing or ambiguous CT hemipelvis ' + side);
    slots.push({mesh: pelvis[0], matrix: sample => sample.pelvisMatrices[side], region: 'hips'});
  }
  return slots;
}

export function renderCtBilateralReview({THREE, scene, camera, orbit, meshes, reportImage, candidate, samples}) {
  const selected = identifyMeshes(meshes, candidate);
  const audited = new Map(samples.map(sample => [sample.ankleAdvanceDeg, sample]));
  if (audited.size !== samples.length || audited.size !== candidate.samples.length ||
      candidate.samples.some(sample => !audited.has(sample.ankleAdvanceDeg))) {
    throw Error('Bilateral review requires one audit result per candidate sample');
  }
  const frames = candidate.samples.filter(sample => sample.closed);
  if (frames[0]?.ankleAdvanceDeg !== 0 || !Number.isFinite(candidate.planeYM)) {
    throw Error('Missing the registered standing pose or floor for bilateral review');
  }
  const savedMeshes = selected.map(({mesh}) => ({
    mesh, position: mesh.position.clone(), rotation: mesh.quaternion.clone(),
    scale: mesh.scale.clone(), rawMatrix: mesh.matrix.clone(), autoUpdate: mesh.matrixAutoUpdate,
  }));
  const visibility = meshes.map(mesh => mesh.visible);
  const savedPosition = camera.position.clone();
  const savedTarget = orbit.target.clone();
  const savedCapture = window.__visualSquatCapturing;
  const meshKeys = selected.map(({mesh}) => visualSquatMeshKey(mesh));
  const bounds = Object.fromEntries(['all', 'hips', 'knees'].map(name => [name, new THREE.Box3()]));
  const sampleBounds = new THREE.Box3();
  const matrix = new THREE.Matrix4();

  // Frame every pose with the same camera. The floor reference cannot follow the joints.
  for (const sample of frames) {
    for (const {mesh, matrix: transform, region} of selected) {
      if (!mesh.geometry.boundingBox) mesh.geometry.computeBoundingBox();
      sampleBounds.copy(mesh.geometry.boundingBox).applyMatrix4(matrix.fromArray(transform(sample)));
      bounds.all.union(sampleBounds);
      if (region) bounds[region].union(sampleBounds);
    }
  }
  // Focus the knee views on the proximal shank. Its mesh continues to the floor.
  const reference = frames[0];
  const kneeY = sides.map(side => reference.sides[side].tendonAnchorsM.patella[1]);
  bounds.knees.min.y = Math.min(...kneeY) - .105;
  bounds.knees.max.y = Math.max(...kneeY) + .105;
  const ground = bounds.all.getCenter(new THREE.Vector3()).setY(candidate.planeYM);
  const grid = new THREE.GridHelper(1.1, 22, 0x8292ae, 0x354968);
  grid.position.copy(ground);
  const pictures = [];
  const gallery = [];

  window.__visualSquatCapturing = true;
  scene.add(grid);
  try {
    for (const mesh of meshes) mesh.visible = false;
    for (const sample of frames) {
      const accepted = audited.get(sample.ankleAdvanceDeg).accepted === true;
      for (const {mesh, matrix: transform} of selected) {
        mesh.visible = true;
        mesh.matrixAutoUpdate = false;
        mesh.matrix.fromArray(transform(sample));
        mesh.matrixWorldNeedsUpdate = true;
      }
      for (const [view, {label, direction, region}] of Object.entries(views)) {
        const extent = bounds[region ?? 'all'];
        const sphere = extent.getBoundingSphere(new THREE.Sphere());
        const tangent = Math.tan(camera.fov * Math.PI / 360) * Math.min(camera.aspect, 1);
        const distance = sphere.radius * (region ? 1.17 : 1.22) / tangent;
        orbit.target.copy(sphere.center);
        camera.position.copy(sphere.center).addScaledVector(new THREE.Vector3(...direction).normalize(), distance);
        camera.lookAt(sphere.center);
        camera.updateMatrixWorld();

        const suffix = String(Math.round(sample.ankleAdvanceDeg * 100)).padStart(3, '0');
        const name = `bilateral-${suffix}-${view}.jpg`;
        const note = accepted ? 'проверки пройдены' : 'диагностический отказ';
        const angle = sample.ankleAdvanceDeg.toFixed(2).replace('.', ',');
        pictures.push(reportImage(name, `${label} · голени +${angle}° · ${note}`));
        gallery.push({file: name, view, label, ankleAdvanceDeg: sample.ankleAdvanceDeg, accepted});
      }
    }
  } finally {
    scene.remove(grid);
    grid.geometry.dispose();
    grid.material.dispose();
    for (const saved of savedMeshes) {
      const {mesh} = saved;
      mesh.position.copy(saved.position);
      mesh.quaternion.copy(saved.rotation);
      mesh.scale.copy(saved.scale);
      mesh.matrix.copy(saved.rawMatrix);
      mesh.matrixAutoUpdate = saved.autoUpdate;
      mesh.matrixWorldNeedsUpdate = true;
    }
    meshes.forEach((mesh, index) => { mesh.visible = visibility[index]; });
    orbit.target.copy(savedTarget);
    camera.position.copy(savedPosition);
    orbit.update();
    if (savedCapture === undefined) delete window.__visualSquatCapturing;
    else window.__visualSquatCapturing = savedCapture;
  }

  const firstRejected = candidate.samples.findIndex(sample =>
    !sample.closed || audited.get(sample.ankleAdvanceDeg).accepted !== true);
  const usable = firstRejected < 0 ? frames : candidate.samples.slice(0, firstRejected);
  const roundTrip = [...usable, ...usable.slice(0, -1).reverse()];
  const track = roundTrip.length > 1 ? {
    version: 1, rigReference: candidate.rigReference, meshKeys, floorY: candidate.planeYM,
    frames: roundTrip.map((sample, index) => ({
      t: index * .15,
      ankleAdvanceDeg: sample.ankleAdvanceDeg,
      matrices: selected.map(({matrix: transform}) => transform(sample)),
    })),
  } : null;
  return {pictures, gallery, track};
}
