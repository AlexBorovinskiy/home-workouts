'use strict';

(() => {
  const byId = id => document.getElementById(id);
  try {
    mount(window.THREE, window.CT_REPLAY);
  } catch (error) {
    const alert = byId('error');
    alert.hidden = false;
    alert.textContent = 'Не удалось открыть КТ-модель. ' + error.message;
    console.error(error);
  }

  function mount(THREE, data) {
    const {geometry, meshes, frames, floorY, sourceCommit} = data ?? {};
    const nativeLeft = data?.variant === 'native-left';
    if (!THREE || data?.schema !== 'claude-v5d-ct-replay-v1' || !Number.isFinite(floorY) ||
        !geometry?.length || !meshes?.length || frames?.length < 3 || !Array.isArray(frames)) {
      throw Error('Для просмотра нужны все файлы из архива.');
    }
    if (new Set(geometry.map(row => row.id)).size !== geometry.length ||
        new Set(meshes.map(row => row.id)).size !== meshes.length) {
      throw Error('Идентификаторы КТ-сеток повторяются.');
    }
    frames.forEach(({t, matrices, pelvisDropMm, kneeFlexDeg, trunkDeg}, index) => {
      if (![t, pelvisDropMm, kneeFlexDeg, trunkDeg].every(Number.isFinite) ||
          (index > 0 && t <= frames[index - 1].t) || matrices?.length !== meshes.length ||
          matrices.some(row => row?.length !== 16 || !row.every(Number.isFinite))) {
        throw Error('Некорректные данные кадра ' + (index + 1) + '.');
      }
    });
    if (nativeLeft) {
      if (!frames.every(frame => ['hipCenterMm', 'kneeCenterMm', 'heelShiftMm']
        .every(metric => Number.isFinite(frame.nativeLeft?.[metric])))) throw Error('Нет замеров левой ноги.');
      document.title = byId('title').textContent = 'Приседание v5d · левая нога донора';
      byId('model-summary').textContent = 'Пробный перенос симметричной траектории на левую КТ-геометрию. '
        + 'Расхождения суставных центров и метки пятки показаны для каждого кадра.';
      byId('left-transfer').hidden = false;
    }

    const viewport = byId('viewport');
    const scene = new THREE.Scene();
    scene.background = new THREE.Color(0x0d1626);
    const renderer = new THREE.WebGLRenderer({antialias: true});
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.setClearColor(scene.background);
    renderer.domElement.setAttribute('aria-label', 'Трёхмерная КТ-модель приседания');
    viewport.prepend(renderer.domElement);
    const camera = new THREE.PerspectiveCamera(36, 1, .01, 30);
    const orbit = new THREE.OrbitControls(camera, renderer.domElement);
    orbit.enablePan = false;
    orbit.minDistance = .45;
    orbit.maxDistance = 9;
    const render = () => renderer.render(scene, camera);
    scene.add(new THREE.HemisphereLight(0xe8edff, 0x7d668a, 2.0));
    const daylight = new THREE.DirectionalLight(0xf0f0ff, 2.45);
    daylight.position.set(1.7, 2.8, 2.1);
    scene.add(daylight);
    const fill = new THREE.DirectionalLight(0xb2c6ff, .95);
    fill.position.set(-1.5, 1.6, -1.5);
    scene.add(fill);

    const colors = {pelvis: 0xb2bbf5, femur: 0xd2b7f4, lower: 0xbfadf2, foot: 0x9dbcfa};
    const materials = Object.fromEntries(Object.entries(colors).map(([group, color]) => [group,
      new THREE.MeshStandardMaterial({color, roughness: .8, metalness: 0, side: THREE.DoubleSide})]));
    const sources = new Map(geometry.map(row => [row.id, row]));
    const originals = new Map();
    const buffers = new Map();

    function getBuffer(id, mirrorZ) {
      const key = JSON.stringify([id, Boolean(mirrorZ)]);
      if (buffers.has(key)) return buffers.get(key);
      const source = sources.get(id);
      if (!source) throw Error('Отсутствует КТ-сетка ' + id + '.');
      if (!originals.has(id)) {
        const binary = atob(source.positionsF32LE);
        if (binary.length !== source.positionCount * 12 || source.positionCount < 3 || source.positionCount % 3) {
          throw Error('Некорректный размер КТ-сетки ' + id + '.');
        }
        const bytes = new Uint8Array(binary.length);
        for (let i = 0; i < bytes.length; i++) bytes[i] = binary.charCodeAt(i);
        const array = new Float32Array(bytes.buffer);
        if (!array.every(Number.isFinite)) throw Error('Некорректные координаты КТ-сетки ' + id + '.');
        originals.set(id, array);
      }
      const original = originals.get(id);
      // Reflection flips orientation, so reverse the winding of each reflected triangle.
      const positions = mirrorZ ? new Float32Array(original.length) : original;
      if (mirrorZ) {
        for (let offset = 0; offset < positions.length; offset += 9) {
          for (let corner = 0; corner < 3; corner++) {
            const from = offset + ((3 - corner) % 3) * 3;
            const to = offset + corner * 3;
            positions[to] = original[from];
            positions[to + 1] = original[from + 1];
            positions[to + 2] = -original[from + 2];
          }
        }
      }
      const buffer = new THREE.BufferGeometry();
      buffer.setAttribute('position', new THREE.BufferAttribute(positions, 3));
      buffer.computeVertexNormals();
      buffer.computeBoundingBox();
      buffers.set(key, buffer);
      return buffer;
    }

    const objects = meshes.map(({id, geometry, mirrorZ, group}) => {
      const object = new THREE.Mesh(getBuffer(geometry, mirrorZ), materials[group] ?? materials.lower);
      object.name = id;
      object.matrixAutoUpdate = false;
      scene.add(object);
      return object;
    });
    const point = value => Array.isArray(value) && value.length === 3 && value.every(Number.isFinite);
    const guideKeys = ['hipR', 'hipL', 'shoulderR', 'shoulderL'];
    const hasGuide = frames.every(frame => guideKeys.every(key => point(frame[key])));
    const guide = byId('guide');
    const connectorIndices = [['hipR', 'shoulderR'], ['hipL', 'shoulderL'], ['shoulderR', 'shoulderL']];
    const guidePosition = new THREE.BufferAttribute(new Float32Array(connectorIndices.length * 6), 3);
    const guideGeometry = new THREE.BufferGeometry().setAttribute('position', guidePosition);
    const guideLines = new THREE.LineSegments(guideGeometry,
      new THREE.LineBasicMaterial({color: 0x91c6fa, transparent: true, opacity: .8}));
    guideLines.frustumCulled = false;
    guideLines.visible = hasGuide;
    scene.add(guideLines);
    byId('guide-row').hidden = byId('guide-note').hidden = !hasGuide;

    const bounds = new THREE.Box3();
    const box = new THREE.Box3(), matrix = new THREE.Matrix4(), card = new THREE.Vector3();
    for (const frame of frames) {
      objects.forEach((mesh, i) => bounds.union(box.copy(mesh.geometry.boundingBox)
        .applyMatrix4(matrix.fromArray(frame.matrices[i]))));
      if (hasGuide) for (const key of guideKeys) bounds.expandByPoint(card.fromArray(frame[key]));
    }
    const center = bounds.getCenter(new THREE.Vector3());
    const sphere = bounds.getBoundingSphere(new THREE.Sphere());
    const floor = new THREE.GridHelper(2.4, 24, 0x627591, 0x3e4c67);
    floor.position.set(center.x, floorY, center.z);
    floor.material.transparent = true;
    floor.material.opacity = .68;
    scene.add(floor);

    const viewButtons = [...document.querySelectorAll('[data-view]')];
    const cameraSide = nativeLeft ? -1 : 1;
    const cameraDirections = {front: [1, .075, 0], side: [0, .055, cameraSide], oblique: [1, .13, 1.35 * cameraSide]};
    let activeView = 'oblique';
    function setView(view) {
      activeView = view;
      const spread = Math.tan(camera.fov * Math.PI / 360) * Math.min(camera.aspect, 1);
      const distance = Math.min(orbit.maxDistance, sphere.radius * 1.12 / spread);
      orbit.target.copy(center);
      camera.position.fromArray(cameraDirections[view]).normalize().multiplyScalar(distance).add(center);
      orbit.update();
      viewButtons.forEach(button => button.setAttribute('aria-pressed', String(button.dataset.view === view)));
      render();
    }
    function resize() {
      const width = Math.max(1, viewport.clientWidth), height = Math.max(1, viewport.clientHeight);
      renderer.setSize(width, height, false);
      camera.aspect = width / height;
      camera.updateProjectionMatrix();
      if (activeView) setView(activeView);
      else render();
    }
    orbit.addEventListener('change', render);
    orbit.addEventListener('start', () => {
      activeView = null;
      viewButtons.forEach(button => button.setAttribute('aria-pressed', 'false'));
    });
    viewButtons.forEach(button => {
      button.disabled = false;
      button.addEventListener('click', () => setView(button.dataset.view));
    });

    const slider = byId('frame'), play = byId('play');
    const standing = byId('standing'), bottom = byId('bottom');
    const bottomIndex = frames.reduce((best, row, i) => row.pelvisDropMm > frames[best].pelvisDropMm ? i : best, 0);
    const phaseLabels = ['Исходная стойка', 'Спуск', 'Нижняя точка', 'Подъём', 'Возврат в стойку'];
    const degrees = new Intl.NumberFormat('ru-RU', {minimumFractionDigits: 1, maximumFractionDigits: 1});
    let index = 0, started = null, animation = 0;
    function show(i) {
      index = i;
      const frame = frames[i];
      const label = i === 0 ? 0 : i === bottomIndex ? 2 : i === frames.length - 1 ? 4 : i < bottomIndex ? 1 : 3;
      objects.forEach((mesh, j) => {
        mesh.matrix.fromArray(frame.matrices[j]);
        mesh.matrixWorldNeedsUpdate = true;
      });
      if (hasGuide) {
        connectorIndices.flat().forEach((key, j) => guidePosition.setXYZ(j, ...frame[key]));
        guidePosition.needsUpdate = true;
      }
      slider.value = String(i);
      slider.setAttribute('aria-valuetext', `${i + 1} из ${frames.length} · ${phaseLabels[label]}`);
      byId('phase').textContent = phaseLabels[label];
      byId('counter').textContent = `${i + 1} / ${frames.length}`;
      byId('depth').textContent = degrees.format(frame.pelvisDropMm) + ' мм';
      byId('knee').textContent = degrees.format(frame.kneeFlexDeg) + '°';
      byId('trunk').textContent = degrees.format(frame.trunkDeg) + '°';
      if (nativeLeft) {
        byId('left-hip').textContent = degrees.format(frame.nativeLeft.hipCenterMm) + ' мм';
        byId('left-knee').textContent = degrees.format(frame.nativeLeft.kneeCenterMm) + ' мм';
        byId('left-heel').textContent = degrees.format(frame.nativeLeft.heelShiftMm) + ' мм';
      }
      render();
    }
    function pause() {
      if (animation) cancelAnimationFrame(animation);
      animation = 0;
      started = null;
      play.textContent = 'Воспроизвести';
    }
    function tick(now) {
      const t = started + now / 1000;
      let next = index;
      while (next + 1 < frames.length && frames[next + 1].t <= t) next++;
      if (index !== next) show(next);
      if (index < frames.length - 1) animation = requestAnimationFrame(tick);
      else pause();
    }
    slider.max = String(frames.length - 1);
    for (const control of [slider, play, standing, bottom]) control.disabled = false;
    const seek = i => { pause(); show(i); };
    slider.addEventListener('input', () => seek(Number(slider.value)));
    standing.addEventListener('click', () => seek(0));
    bottom.addEventListener('click', () => seek(bottomIndex));
    play.addEventListener('click', () => {
      if (started !== null) return pause();
      if (index === frames.length - 1) show(0);
      started = frames[index].t - performance.now() / 1000;
      play.textContent = 'Пауза';
      animation = requestAnimationFrame(tick);
    });
    guide.addEventListener('change', () => {
      guideLines.visible = hasGuide && guide.checked;
      render();
    });
    if (typeof sourceCommit === 'string') byId('source').textContent = ' · Исходный коммит ' + sourceCommit.slice(0, 12);
    resize();
    show(0);
    new ResizeObserver(resize).observe(viewport);
    window.getCtReplayState = () => ({index, bottomIndex, frameCount: frames.length,
      playing: started !== null, camera: camera.position.toArray(), activeView,
      meshCount: objects.length, mirrorCount: meshes.filter(row => row.mirrorZ).length,
      drawCalls: renderer.info.render.calls, triangles: renderer.info.render.triangles,
      guideVisible: guideLines.visible,
      matrices: objects.map(mesh => mesh.matrixWorld.toArray()),
    });
  }
})();
