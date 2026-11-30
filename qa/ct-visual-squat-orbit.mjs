export function visualSquatMeshKey(mesh) {
  const {group, module, body, side, file} = mesh.userData;
  const representation = mesh.isInstancedMesh ? 'instances' : mesh.isLineSegments ? 'lines' : 'mesh';
  return JSON.stringify([group, module, body, side, file, representation]);
}

function keyedMeshes(meshes) {
  const result = new Map();
  for (const mesh of meshes) {
    const key = visualSquatMeshKey(mesh);
    if (result.has(key)) throw new Error('Повторяющийся идентификатор сетки ' + key);
    result.set(key, mesh);
  }
  return result;
}

export function captureVisualSquatMeshTransforms(meshes) {
  const byKey = keyedMeshes(meshes.filter(mesh => mesh.visible && (mesh.isMesh || mesh.isLineSegments)));
  const meshKeys = [...byKey.keys()].sort();
  const matrices = meshKeys.map(key => {
    const mesh = byKey.get(key);
    if (mesh.matrixAutoUpdate) mesh.updateMatrix();
    return mesh.matrix.toArray();
  });
  return {meshKeys, matrices};
}

export function bindVisualSquatTrack(track, rigReference, meshes) {
  if (track?.version !== 1 || !rigReference || track.rigReference !== rigReference ||
      !Array.isArray(track.meshKeys) || !track.meshKeys.length ||
      new Set(track.meshKeys).size !== track.meshKeys.length ||
      !Array.isArray(track.frames) || track.frames.length < 2) {
    throw new Error('Требуется полный файл поз для загруженного КТ-рига.');
  }
  const expected = new Set(track.meshKeys);
  const renderables = meshes.filter(mesh => mesh.isMesh || mesh.isLineSegments);
  const byKey = keyedMeshes(renderables.filter(mesh => expected.has(visualSquatMeshKey(mesh))));
  if (byKey.size !== expected.size) throw new Error('Загрузите все исходные КТ-сетки и архив FHS.');
  let previous = -Infinity;
  for (const {t, matrices} of track.frames) {
    if (!Number.isFinite(t) || t <= previous || !Array.isArray(matrices) ||
        matrices.length !== byKey.size || matrices.some(matrix =>
          !Array.isArray(matrix) || matrix.length !== 16 || !matrix.every(Number.isFinite))) {
      throw new Error('Неверная матрица позы или метка времени.');
    }
    previous = t;
  }
  const objects = track.meshKeys.map(key => byKey.get(key));
  return index => {
    const {matrices} = track.frames[index];
    for (const mesh of renderables) mesh.visible = false;
    objects.forEach((mesh, i) => {
      mesh.visible = true;
      mesh.matrix.fromArray(matrices[i]).decompose(mesh.position, mesh.quaternion, mesh.scale);
      mesh.matrixWorldNeedsUpdate = true;
    });
  };
}

export function mountVisualSquatPreview({host, getRigReference, getMeshes, onLoad, onClose}) {
  const panel = document.createElement('section');
  panel.id = 'visual-squat-controls';
  panel.className = 'controls';
  panel.innerHTML = `
    <label>Позы приседания <input data-file type="file" accept=".json,application/json"></label>
    <button data-play type="button" disabled>Воспроизвести</button>
    <input data-time type="range" min="0" max="0" value="0" aria-label="Кадр приседания" disabled>
    <button data-close type="button" disabled>Закрыть</button>
    <output data-status>Процедурная аппроксимация. Модель можно вращать и приближать.</output>`;
  host.before(panel);
  const control = name => panel.querySelector('[data-' + name + ']');
  const file = control('file'), play = control('play'), time = control('time');
  const close = control('close'), status = control('status');
  let frames, draw, index = 0, started = null;
  function show(next) {
    index = next;
    draw(index);
    time.value = index;
    status.textContent = 'Визуальная аппроксимация · ' + frames[index].t.toFixed(2) + ' с';
  }
  function pause() {
    started = null;
    play.textContent = 'Воспроизвести';
  }
  function load(track) {
    const bind = bindVisualSquatTrack(track, getRigReference(), getMeshes());
    frames = track.frames;
    draw = bind;
    pause();
    time.max = frames.length - 1;
    play.disabled = time.disabled = close.disabled = false;
    show(0);
    onLoad(track);
  }
  file.onchange = async () => {
    if (!file.files[0]) return;
    try {load(JSON.parse(await file.files[0].text()));}
    catch (error) {status.textContent = error.message;}
    file.value = '';
  };
  play.onclick = () => {
    if (started !== null) {pause();return;}
    if (index === frames.length - 1) show(0);
    started = performance.now() - (frames[index].t - frames[0].t) * 1000;
    play.textContent = 'Пауза';
  };
  time.oninput = () => {pause();show(Number(time.value));};
  close.onclick = () => {
    pause();
    draw = null;
    play.disabled = time.disabled = close.disabled = true;
    status.textContent = 'Процедурная аппроксимация. Выберите файл поз.';
    onClose();
  };
  return {
    get active() {return Boolean(draw);},
    load,
    getState() {return {active:Boolean(draw),index,frameCount:frames?.length??0};},
    tick(now) {
      if (started === null) return;
      const t = frames[0].t + (now - started) / 1000;
      while (index + 1 < frames.length && frames[index + 1].t <= t) index += 1;
      if (index !== Number(time.value)) show(index);
      if (index === frames.length - 1) pause();
    }
  };
}
