import {bindVisualSquatTrack} from './ct-visual-squat-orbit.mjs';

const cameras = [
  ['front', 'Спереди', [1, .035, 0]],
  ['side', 'Сбоку', [0, .04, 1]],
  ['oblique', 'Три четверти', [1, .12, 1]],
  ['lumbar', 'Крестец и поясница', [-.65, .12, 1]],
];

export function renderCtBilateralAxialTrack({THREE, scene, camera, orbit, meshes, reportImage, track}) {
  const saved = meshes.map(mesh => ({
    mesh, visible: mesh.visible, position: mesh.position.clone(), rotation: mesh.quaternion.clone(),
    scale: mesh.scale.clone(), matrix: mesh.matrix.clone(),
  }));
  const restoreCamera = camera.position.clone();
  const restoreTarget = orbit.target.clone();
  const previousCapture = window.__visualSquatCapturing;
  const apply = bindVisualSquatTrack(track, track.rigReference, meshes);
  const pictures = [];
  const views = [];
  let grid;
  window.__visualSquatCapturing = true;
  try {
    apply(0);
    scene.updateMatrixWorld(true);
    const all = new THREE.Box3();
    const lumbar = new THREE.Box3();
    for (const mesh of meshes.filter(mesh => mesh.visible && mesh.isMesh)) {
      all.expandByObject(mesh);
      if (mesh.userData.group === 'CTNeck' && /^(sacrum|lumbar[1-5])$/.test(mesh.userData.body)) {
        lumbar.expandByObject(mesh);
      }
    }
    if (all.isEmpty() || lumbar.isEmpty()) throw Error('Missing registered spine or full-body CT geometry');
    const center = all.getCenter(new THREE.Vector3());
    const lumbarCenter = lumbar.getCenter(new THREE.Vector3());
    const floor = center.clone().setY(track.floorY);
    grid = new THREE.GridHelper(1.7, 24, 0x8292ae, 0x354968);
    grid.position.copy(floor);
    scene.add(grid);

    for (let index = 0; index < track.frames.length; index++) {
      apply(index);
      const frame = track.frames[index];
      const prefix = 'axial-' + String(index).padStart(3, '0');
      for (const [view, label, direction] of cameras) {
        const close = view === 'lumbar';
        const target = close ? lumbarCenter : center;
        const distance = close ? Math.max(.69, .47 / camera.aspect) : Math.max(3, 2 / camera.aspect);
        orbit.target.copy(target);
        camera.position.copy(target).addScaledVector(new THREE.Vector3(...direction).normalize(), distance);
        camera.lookAt(target);
        camera.updateMatrixWorld();
        const file = prefix + '-' + view + '.jpg';
        const angle = frame.ankleAdvanceDeg.toFixed(2).replace('.', ',');
        const flexion = track.lumbarFlexion
          ? ' · поясница +' + frame.lumbarFlexDeg.toFixed(2).replace('.', ',') + '° · пробный вариант'
          : ' · фиксированная опора';
        pictures.push(reportImage(file, label + ' · голени +' + angle + '°' + flexion));
        views.push({file, view, label, index, ankleAdvanceDeg: frame.ankleAdvanceDeg,
          ...track.lumbarFlexion && {lumbarFlexDeg: frame.lumbarFlexDeg}});

      }
    }
  } finally {
    if (grid) {
      scene.remove(grid);
      grid.geometry.dispose();
      grid.material.dispose();
    }
    for (const row of saved) {
      row.mesh.visible = row.visible;
      row.mesh.position.copy(row.position);
      row.mesh.quaternion.copy(row.rotation);
      row.mesh.scale.copy(row.scale);
      row.mesh.matrix.copy(row.matrix);
      row.mesh.matrixWorldNeedsUpdate = true;
    }
    orbit.target.copy(restoreTarget);
    camera.position.copy(restoreCamera);
    orbit.update();
    if (previousCapture === undefined) delete window.__visualSquatCapturing;
    else window.__visualSquatCapturing = previousCapture;
  }
  return {pictures, views};
}
