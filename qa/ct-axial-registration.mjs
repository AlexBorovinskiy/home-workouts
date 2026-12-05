import {auditCtBilateralAxialSurfaces, findAxialMeshes} from './ct-bilateral-axial-surface.mjs';

const stageLabels = {
  donor: 'Донорские поверхности',
  registered: 'Регистрация КТ',
  standing: 'Расчётная стойка',
};
const cameras = [
  ['sagittal', 'Сбоку', [0, .04, 1]],
  ['posterior', 'Сзади', [-1, .035, 0]],
  ['oblique', 'Три четверти', [-.7, .12, 1]],
  ['l2l1', 'L2–L1', [-.45, .05, 1], ['lumbar2', 'lumbar1']],
  ['l5s1', 'L5–S1', [-.45, .05, 1], ['sacrum', 'lumbar5']],
];
const cleanPairs = pairs => pairs.map(({maxRelativeMatrixErrorFromStanding, ...pair}) => pair);

export async function compareCtAxialRegistration({
  THREE, meshes, donorToWorld, reference, registeredWorld, standing, published,
  loadDonor, buildTree, testPair, locateDepth, scene, camera, orbit, reportImage,
}) {
  if (standing.rigReference !== reference || published.rigReference !== reference) {
    throw Error('Mismatched standing/registered CT reference');
  }
  const axial = findAxialMeshes(meshes);
  const keys = [...axial.values()].map(({key}) => key);
  const archive = standing.frames[0];
  if (archive?.t !== 0 || archive.matrices.length !== standing.meshKeys.length ||
      new Set(standing.meshKeys).size !== standing.meshKeys.length) throw Error('Invalid pinned standing CT frame');
  const indices = new Map(standing.meshKeys.map((key, index) => [key, index]));
  const standingMatrices = keys.map(key => {
    const index = indices.get(key);
    if (index === undefined) throw Error('Missing archived axial mesh ' + key);
    return archive.matrices[index];
  });
  const raw = new Map();
  try {
    for (const [name, {mesh}] of axial) {
      const loaded = await loadDonor(mesh);
      raw.set(name, loaded);
      loaded.mesh.userData = {...mesh.userData};
    }
    const rawMeshes = [...raw.values()].map(({mesh}) => mesh);
    const registeredMeshes = [...axial.values()].map(({mesh}) => mesh);
    const common = {version: 1, rigReference: reference, meshKeys: keys};
    const donorMatrices = keys.map(() => donorToWorld.toArray());
    const registeredMatrices = registeredMeshes.map(mesh => registeredWorld(mesh).toArray());
    const rigid = { ...common, frames: [
      {t: 0, matrices: registeredMatrices},
      {t: 1, matrices: standingMatrices},
    ]};
    const donor = {...common, frames: [{t: 0, matrices: donorMatrices}]};
    const segments = {donor: new Map(), registered: new Map(), standing: new Map()};
    const helpers = {THREE, buildTree, testPair, locateDepth};
    const rawReport = await auditCtBilateralAxialSurfaces({...helpers, meshes: rawMeshes, tracks: {rigid: donor},
      captureSegments: (t, pair, points) => segments.donor.set(pair, points)});
    const rigReport = await auditCtBilateralAxialSurfaces({...helpers, meshes: registeredMeshes, tracks: {rigid},
      captureSegments: (t, pair, points) => segments[t === 0 ? 'registered' : 'standing'].set(pair, points)});
    const stages = {
      donor: {pairs: cleanPairs(rawReport.baseline), registrations: rawReport.registrations},
      registered: {pairs: cleanPairs(rigReport.tracks.rigid[0].pairs), registrations: rigReport.registrations},
      standing: {pairs: cleanPairs(rigReport.tracks.rigid[1].pairs), registrations: rigReport.registrations},
    };
    for (const [name, row] of Object.entries(rigReport.registrations)) {
      const expected = published.registrations[name];
      if (row.positionsSha256 !== expected?.positionsSha256 || row.positionCount !== expected.positionCount ||
          row.key !== expected.key) throw Error('Registered source differs from the checked axial replay ' + name);
    }
    if (JSON.stringify(stages.standing.pairs) !== JSON.stringify(cleanPairs(published.baseline))) {
      throw Error('Published standing surface metrics did not replay');
    }
    const registration = {};
    let vertexCount = 0;
    for (const [index, [name, {mesh}]] of [...axial].entries()) {
      const donorMesh = raw.get(name);
      const positions = donorMesh.mesh.geometry.getAttribute('position');
      const placed = mesh.geometry.getAttribute('position');
      if (positions.count !== placed.count) throw Error('Original triangle inventory changed for ' + name);
      const world = new THREE.Matrix4().fromArray(registeredMatrices[index]);
      const donorPoint = new THREE.Vector3(), registeredPoint = new THREE.Vector3();
      let maximumResidualMm = 0;
      for (let vertex = 0; vertex < positions.count; vertex++) {
        donorPoint.fromBufferAttribute(positions, vertex).applyMatrix4(donorToWorld);
        registeredPoint.fromBufferAttribute(placed, vertex).applyMatrix4(world);
        maximumResidualMm = Math.max(maximumResidualMm, donorPoint.distanceTo(registeredPoint) * 1000);
      }
      vertexCount += positions.count;
      registration[name] = {...donorMesh.source, maximumResidualMm};
    }
    const stageTransition = (from, to) => stages[to].pairs.map((current, i) => {
      const previous = stages[from].pairs[i];
      if (current.pair !== previous.pair) throw Error('Different axial pair ordering');
      return {pair: current.pair, beforeHit: previous.hit, afterHit: current.hit,
        beforeTriangleHits: previous.triangleHits ?? 0, afterTriangleHits: current.triangleHits ?? 0};
    });
    const data = Object.fromEntries(Object.keys(stageLabels).map(stage => {
      const objects = stage === 'donor' ? rawMeshes : registeredMeshes;
      const matrices = stage === 'donor' ? donorMatrices : stage === 'registered' ? registeredMatrices : standingMatrices;
      return [stage, [...axial.keys()].map((name, i) => ({name, mesh: objects[i], matrix: matrices[i]}))];
    }));
    const {pictures, views} = renderRegistration({THREE, scene, camera, orbit, meshes,
      data, segments, reportImage});
    return {
      report: {schema: 'ct-axial-registration-v1', rigReference: reference, overlays: 'triangle-intersection-segments',
        stageLabels, donorToWorld: donorToWorld.toArray(), vertexCount, registration, stages, views,
        transitions: {donorToRegistered: stageTransition('donor', 'registered'),
          registeredToStanding: stageTransition('registered', 'standing')}},
      pictures,
    };
  } finally {
    for (const {mesh} of raw.values()) mesh.geometry.dispose();
  }
}

function renderRegistration({THREE, scene, camera, orbit, meshes, data, segments, reportImage}) {
  const box = new THREE.Box3();
  const bounds = Object.fromEntries(cameras.map(([view]) => [view, new THREE.Box3()]));
  const pose = new THREE.Matrix4();
  for (const rows of Object.values(data)) {
    for (const {mesh, matrix, name} of rows) {
      if (!mesh.geometry.boundingBox) mesh.geometry.computeBoundingBox();
      box.copy(mesh.geometry.boundingBox).applyMatrix4(pose.fromArray(matrix));
      for (const [view, , , names] of cameras) {
        if (!names || names.includes(name)) bounds[view].union(box);
      }
    }
  }
  const saved = new Map(Object.values(data).flat().map(({mesh}) => [mesh, {
    auto: mesh.matrixAutoUpdate, matrix: mesh.matrix.clone(), visible: mesh.visible,
  }]));
  const visibility = meshes.map(mesh => mesh.visible);
  const oldCamera = camera.position.clone(), oldTarget = orbit.target.clone();
  const oldCapture = window.__visualSquatCapturing;
  const linesMaterial = new THREE.LineBasicMaterial({color: 0xffb255, depthTest: false});
  const pictures = [], views = [];
  window.__visualSquatCapturing = true;
  try {
    for (const mesh of meshes) mesh.visible = false;
    for (const {mesh} of data.donor) scene.add(mesh);
    for (const [stage, rows] of Object.entries(data)) {
      for (const {mesh, matrix} of rows) {
        mesh.matrixAutoUpdate = false;
        mesh.matrix.fromArray(matrix);
        mesh.matrixWorldNeedsUpdate = true;
      }
      const overlays = [...segments[stage]].map(([pair, points]) => [pair,
        new THREE.LineSegments(new THREE.BufferGeometry().setFromPoints(points), linesMaterial)]);
      try {
        for (const [, overlay] of overlays) { overlay.renderOrder = 20; scene.add(overlay); }
        for (const [view, label, direction, names] of cameras) {
          for (const {mesh, name} of rows) mesh.visible = !names || names.includes(name);
          for (const [pair, overlay] of overlays) {
            overlay.visible = !names || pair === names.join('–') || pair === names.slice().reverse().join('–');
          }
          const sphere = bounds[view].getBoundingSphere(new THREE.Sphere());
          const spread = Math.tan(camera.fov * Math.PI / 360) * Math.min(camera.aspect, 1);
          orbit.target.copy(sphere.center);
          camera.position.copy(sphere.center).addScaledVector(new THREE.Vector3(...direction).normalize(),
            sphere.radius * 1.18 / spread);
          camera.lookAt(sphere.center);
          camera.updateMatrixWorld();
          const name = 'registration-' + stage + '-' + view + '.jpg';
          pictures.push(reportImage(name, stageLabels[stage] + ' · ' + label));
          views.push({stage, view, label, file: name});
        }
      } finally {
        for (const [, overlay] of overlays) { scene.remove(overlay); overlay.geometry.dispose(); }
        for (const {mesh} of rows) mesh.visible = false;
      }
    }
  } finally {
    for (const {mesh} of data.donor) scene.remove(mesh);
    for (const [mesh, state] of saved) {
      mesh.matrix.copy(state.matrix);
      mesh.matrixAutoUpdate = state.auto;
      mesh.matrixWorldNeedsUpdate = true;
      mesh.visible = state.visible;
    }
    meshes.forEach((mesh, i) => { mesh.visible = visibility[i]; });
    linesMaterial.dispose();
    camera.position.copy(oldCamera);
    orbit.target.copy(oldTarget);
    orbit.update();
    if (oldCapture === undefined) delete window.__visualSquatCapturing;
    else window.__visualSquatCapturing = oldCapture;
  }
  return {pictures, views};
}
