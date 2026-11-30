const landmarks = {
  LASI: {side: 'L', color: 0x68d9e7},
  RASI: {side: 'R', color: 0xffc168},
  LPSI: {side: 'L', color: 0xa5b5ff},
  RPSI: {side: 'R', color: 0xf18ccb}
};
const names = Object.keys(landmarks);
const views = {front: [1, 0, 0], back: [-1, 0, 0], oblique: [1, .3, .85]};
const axes = {x: 'anterior', y: 'superior', z: 'right'};
const isolatedViews = [
  {side: 'L', key: 'left-lateral', label: 'Левая, латерально', direction: [0, 0, -1]},
  {side: 'L', key: 'left-medial-oblique', label: 'Левая, медиально-косой', direction: [-.55, .2, 1]},
  {side: 'R', key: 'right-lateral', label: 'Правая, латерально', direction: [0, 0, 1]},
  {side: 'R', key: 'right-medial-oblique', label: 'Правая, медиально-косой', direction: [-.55, .2, -1]}
];

function registeredBone(THREE, {geometry, matrix, ...metadata}, material) {
  const bone = new THREE.Mesh(geometry, material);
  bone.userData = metadata;
  bone.matrixAutoUpdate = false;
  bone.matrix.copy(matrix);
  bone.updateMatrixWorld(true);
  return bone;
}

// Raycast both visible bones before filtering, so an occluding bone cannot
// be clicked through. Face indices refer to the registered STL mesh.
export function pickPelvisSurface(THREE, ray, bones, label) {
  const hit = ray.intersectObjects(bones, false)[0];
  if (!hit || hit.object.userData.side !== landmarks[label].side || !hit.face) return null;
  const {a, b, c} = hit.face;
  const position = hit.object.geometry.getAttribute('position');
  const vertices = [a, b, c].map(i => new THREE.Vector3().fromBufferAttribute(position, i));
  const local = hit.object.worldToLocal(hit.point.clone());
  const barycentric = THREE.Triangle.getBarycoord(local, ...vertices, new THREE.Vector3());
  if (!barycentric) return null;
  return {
    restPointM: hit.point.toArray(),
    meshId: hit.object.userData.meshId,
    triangleIndex: hit.faceIndex,
    vertexIndices: [a, b, c],
    barycentric: barycentric.toArray(),
    meshLocalPointM: local.toArray()
  };
}

export function frameIsolatedPelvisCamera(THREE, bone, direction, aspect) {
  const bounds = new THREE.Box3().setFromObject(bone);
  const target = bounds.getCenter(new THREE.Vector3());
  const radius = bounds.getBoundingSphere(new THREE.Sphere()).radius;
  const camera = new THREE.OrthographicCamera();
  camera.position.copy(target).addScaledVector(new THREE.Vector3(...direction).normalize(), 3 * radius);
  camera.lookAt(target);
  camera.updateMatrixWorld();

  const inCamera = new THREE.Matrix4().multiplyMatrices(camera.matrixWorldInverse, bone.matrixWorld);
  const projected = new THREE.Box3();
  const vertex = new THREE.Vector3();
  const positions = bone.geometry.attributes.position;
  for (let i = 0; i < positions.count; i++) {
    projected.expandByPoint(vertex.fromBufferAttribute(positions, i).applyMatrix4(inCamera));
  }
  const center = projected.getCenter(new THREE.Vector3());
  const extent = projected.getSize(new THREE.Vector3());
  const height = 1.14 * Math.max(extent.y, extent.x / aspect);
  camera.left = center.x - height * aspect / 2;
  camera.right = center.x + height * aspect / 2;
  camera.top = center.y + height / 2;
  camera.bottom = center.y - height / 2;
  camera.near = -projected.max.z - radius;
  camera.far = -projected.min.z + radius;
  camera.updateProjectionMatrix();
  return {camera, target};
}

function matchingMatrix(actual, saved) {
  return Array.isArray(saved) && saved.length === 16 &&
    actual.every((value, i) => Number.isFinite(saved[i]) && Math.abs(value - saved[i]) <= 1e-10);
}

export function raycastIsolatedPelvisPixel(THREE, reference, view, pixel, label) {
  const placement = landmarks[label];
  if (!placement || placement.side !== view.side) return null;
  const boneSource = reference.bones.find(bone => bone.side === view.side && bone.meshId === view.meshId);
  const {viewportPx: {left, top, width, height}, camera: saved} = view;
  const {x, y} = pixel;
  if (!Number.isInteger(x) || !Number.isInteger(y) || x < left || x >= left + width || y < top || y >= top + height) return null;
  if (!boneSource || boneSource.source.sha256 !== view.source?.sha256 ||
      !matchingMatrix(boneSource.matrix.elements, view.meshLocalToRestColumnMajor)) {
    throw Error('Pelvis pixel view does not match the registered mesh');
  }
  const stlToMesh = boneSource.source.stlMillimetresToMeshLocalColumnMajor;
  if (stlToMesh && !matchingMatrix(stlToMesh, view.source.stlMillimetresToMeshLocalColumnMajor)) {
    throw Error('Pelvis pixel view does not match the registered STL transform');
  }
  const camera = new THREE.OrthographicCamera();
  camera.near = saved.nearM;
  camera.far = saved.farM;
  camera.matrixWorld.fromArray(saved.cameraToRestColumnMajor);
  camera.projectionMatrix.fromArray(saved.projectionColumnMajor);
  camera.projectionMatrixInverse.copy(camera.projectionMatrix).invert();
  const ray = new THREE.Raycaster();
  const ndc = new THREE.Vector2(2 * (x + .5 - left) / width - 1, 1 - 2 * (y + .5 - top) / height);
  ray.setFromCamera(ndc, camera);
  const material = new THREE.MeshBasicMaterial({side: THREE.DoubleSide});
  try {
    return pickPelvisSurface(THREE, ray, [registeredBone(THREE, boneSource, material)], label);
  } finally {
    material.dispose();
  }
}

function drawOrientation(THREE, ctx, camera, x, y) {
  const symbols = [['+X', '#ffad93', [1, 0, 0]], ['+Y', '#a4e7b5', [0, 1, 0]], ['+Z', '#a4d8ff', [0, 0, 1]]];
  ctx.font = '13px system-ui';
  ctx.lineWidth = 2;
  for (const [name, color, axis] of symbols) {
    const direction = new THREE.Vector3(...axis).transformDirection(camera.matrixWorldInverse);
    const length = Math.hypot(direction.x, direction.y);
    ctx.strokeStyle = color;
    ctx.fillStyle = color;
    if (length < .1) {
      ctx.fillText((direction.z > 0 ? '⊙ ' : '⊗ ') + name, x + 39, y + 5);
      continue;
    }
    const dx = 20 * direction.x;
    const dy = -20 * direction.y;
    const tipX = x + dx, tipY = y + dy;
    const ux = direction.x / length, uy = -direction.y / length;
    ctx.beginPath();
    ctx.moveTo(x, y);
    ctx.lineTo(tipX, tipY);
    ctx.moveTo(tipX - 5 * ux + 3 * uy, tipY - 5 * uy - 3 * ux);
    ctx.lineTo(tipX, tipY);
    ctx.lineTo(tipX - 5 * ux - 3 * uy, tipY - 5 * uy + 3 * ux);
    ctx.stroke();
    ctx.fillText(name, tipX + (dx < -3 ? -22 : 4), tipY + (dy < -3 ? 0 : 10));
  }
}

function isolatedPelvisCapture(THREE, renderer, reference) {
  const width = 900, height = 900, captionHeight = 64;
  renderer.setPixelRatio(1);
  renderer.setSize(width, height, false);
  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0x111c2b);
  scene.add(new THREE.HemisphereLight(0xf2f6ff, 0x6d7480, 2.5));
  const light = new THREE.DirectionalLight(0xfff4eb, 1.8);
  scene.add(light, light.target);
  const material = new THREE.MeshStandardMaterial({color: 0xd9d6d1, side: THREE.DoubleSide, roughness: .8});
  const manifest = {
    version: 1,
    reference: {sequenceId: reference.sequenceId, frameIndex: reference.frameIndex},
    units: 'm',
    axes: {...axes},
    space: 'CT rig registered resting world coordinates',
    matrixOrder: 'column-major',
    pixelConvention: {
      indexing: 'zero-based integer indices from the top-left of the PNG, sampled at pixel center',
      ndcX: '2 * (x + 0.5 - viewportPx.left) / viewportPx.width - 1',
      ndcY: '1 - 2 * (y + 0.5 - viewportPx.top) / viewportPx.height',
      intersection: 'First double-sided triangle of the named isolated mesh along the orthographic ray. Caption pixels are excluded.'
    },
    views: []
  };
  const canvas = document.createElement('canvas');
  canvas.width = width;
  canvas.height = height + captionHeight;
  const ctx = canvas.getContext('2d');
  try {
    const images = isolatedViews.map(({side, key, direction}) => {
      const input = reference.bones.find(bone => bone.side === side);
      const bone = registeredBone(THREE, input, material);
      scene.add(bone);
      const {camera, target} = frameIsolatedPelvisCamera(THREE, bone, direction, width / height);
      light.position.copy(camera.position).add(new THREE.Vector3(.3, .4, 0));
      light.target.position.copy(target);
      renderer.render(scene, camera);
      ctx.drawImage(renderer.domElement, 0, 0);
      ctx.fillStyle = '#111c2b';
      ctx.fillRect(0, height, width, captionHeight);
      ctx.fillStyle = '#e5edf7';
      ctx.font = '20px system-ui';
      ctx.fillText(input.meshId + '  ·  ' + key, 18, height + 26);
      ctx.font = '15px system-ui';
      ctx.fillText('+X anterior  ·  +Y superior  ·  +Z anatomical right', 18, height + 50);
      drawOrientation(THREE, ctx, camera, width - 105, height + 34);
      const file = 'ct-pelvis-' + key + '.png';
      manifest.views.push({
        file, side, view: key, meshId: input.meshId, source: structuredClone(input.source),
        meshLocalToRestColumnMajor: bone.matrixWorld.toArray(),
        imagePx: {width: canvas.width, height: canvas.height},
        viewportPx: {left: 0, top: 0, width, height},
        camera: {
          type: 'orthographic', nearM: camera.near, farM: camera.far,
          positionM: camera.position.toArray(), targetM: target.toArray(),
          cameraToRestColumnMajor: camera.matrixWorld.toArray(),
          restToCameraColumnMajor: camera.matrixWorldInverse.toArray(),
          projectionColumnMajor: camera.projectionMatrix.toArray()
        }
      });
      scene.remove(bone);
      return {file, dataUrl: canvas.toDataURL('image/png')};
    });
    return {manifest, images};
  } finally {
    material.dispose();
  }
}

function fileDownload(blob, name) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function mountPelvisLandmarkPicker({THREE, OrbitControls, host, JSZip, getReference}) {
  const panel = document.createElement('details');
  panel.id = 'ct-pelvis-landmark-picker';
  panel.style.padding = '12px';
  panel.innerHTML = `
    <summary>Разметка маркеров КТ-таза</summary>
    <p>Выберите маркер и щёлкните по соответствующей кости. Перетаскивание вращает вид.
      Экспорт включает координаты в метрах и три ракурса для проверки.</p>
    <button type="button" data-start>Открыть опорные сетки</button>
    <div data-tools hidden>
      <label>Маркер <select aria-label="Маркер таза">${names.map(name => '<option>' + name + '</option>').join('')}</select></label>
      <button type="button" data-clear>Снять отметку</button>
      <button type="button" data-view="front">Спереди</button>
      <button type="button" data-view="back">Сзади</button>
      <button type="button" data-view="oblique">3/4</button>
      <div>${isolatedViews.map(({key, label}) => '<button type="button" data-view="' + key + '">' + label + '</button>').join('')}</div>
      <br><label>Метод и обоснование разметки <input type="text" size="45" data-method></label>
      <button type="button" data-export disabled>Скачать ZIP</button>
      <div data-canvas style="width:100%;height:clamp(280px,48vh,520px)"></div>
      <ul data-placements></ul>
    </div>
    <p data-status role="status"></p>`;
  host.after(panel);
  const element = selector => panel.querySelector(selector);
  const status = element('[data-status]');
  const viewport = element('[data-canvas]');
  const select = element('select');
  const method = element('[data-method]');
  const exportButton = element('[data-export]');
  let activeRenderer, restoreFrame;

  element('[data-start]').onclick = () => {
    if (activeRenderer) return;
    let renderer;
    try {
      const reference = getReference();
      renderer = new THREE.WebGLRenderer({antialias: true});
      renderer.setClearColor(0x111c2b);
      renderer.setPixelRatio(Math.min(2, window.devicePixelRatio));
      const scene = new THREE.Scene();
      scene.add(new THREE.HemisphereLight(0xf2f6ff, 0x6d7480, 2.5));
      const light = new THREE.DirectionalLight(0xfff4eb, 1.8);
      light.position.set(.8, .9, .7);
      scene.add(light);

      const bones = reference.bones.map(input => {
        const bone = registeredBone(THREE, input, new THREE.MeshStandardMaterial({
          color: input.side === 'L' ? 0xc3cfe1 : 0xe1cbbc, side: THREE.DoubleSide, roughness: .8
        }));
        scene.add(bone);
        return bone;
      });
      scene.updateMatrixWorld(true);
      const bySide = new Map(bones.map(bone => [bone.userData.side, new THREE.Box3().setFromObject(bone)]));
      const combinedBounds = new THREE.Box3();
      for (const bounds of bySide.values()) combinedBounds.union(bounds);
      const camera = new THREE.PerspectiveCamera(34, 1, .001, 8);
      const orbit = new OrbitControls(camera, renderer.domElement);
      const markers = new Map();
      const picks = new Map();
      const ray = new THREE.Raycaster();
      const pointOnCanvas = new THREE.Vector2();
      let start, currentView, isolatedSide;

      const render = () => renderer.render(scene, camera);
      function showMarkers() {
        for (const [label, marker] of markers) {
          marker.visible = picks.has(label) && (!isolatedSide || landmarks[label].side === isolatedSide);
        }
      }
      function setView(name) {
        const isolated = isolatedViews.find(view => view.key === name);
        isolatedSide = isolated?.side;
        currentView = name;
        for (const bone of bones) bone.visible = !isolatedSide || bone.userData.side === isolatedSide;
        showMarkers();
        const bounds = isolatedSide ? bySide.get(isolatedSide) : combinedBounds;
        const center = bounds.getCenter(new THREE.Vector3());
        const radius = bounds.getBoundingSphere(new THREE.Sphere()).radius;
        orbit.target.copy(center);
        orbit.minDistance = radius * 1.25;
        orbit.maxDistance = radius * 12;
        const halfV = THREE.MathUtils.degToRad(camera.fov / 2);
        const halfH = Math.atan(Math.tan(halfV) * camera.aspect);
        const distance = 1.10 * radius / Math.sin(Math.min(halfV, halfH));
        const direction = isolated?.direction ?? views[name];
        camera.position.copy(center).addScaledVector(new THREE.Vector3(...direction).normalize(), distance);
        orbit.update();
        render();
      }

      function showPlacements() {
        element('[data-placements]').replaceChildren(...names.map(label => {
          const li = document.createElement('li');
          const pick = picks.get(label);
          li.textContent = pick ? label + ': ' + pick.restPointM.map(x => x.toFixed(5)).join(', ') + ' м' : label + ': ожидает отметки';
          return li;
        }));
        exportButton.disabled = picks.size !== names.length || !method.value.trim();
        showMarkers();
        render();
      }

      for (const label of names) {
        const marker = new THREE.Mesh(new THREE.SphereGeometry(.003, 14, 10),
          new THREE.MeshBasicMaterial({color: landmarks[label].color}));
        marker.visible = false;
        scene.add(marker);
        markers.set(label, marker);
      }
      renderer.domElement.style.touchAction = 'none';
      renderer.domElement.addEventListener('pointerdown', e => {
        start = e.isPrimary && e.button === 0 ? [e.clientX, e.clientY] : null;
      });
      renderer.domElement.addEventListener('pointercancel', () => { start = null; });
      renderer.domElement.addEventListener('pointerup', e => {
        const click = start && e.isPrimary && Math.hypot(e.clientX - start[0], e.clientY - start[1]) < 4;
        start = null;
        if (!click) return;
        const rect = renderer.domElement.getBoundingClientRect();
        pointOnCanvas.set((e.clientX - rect.left) * 2 / rect.width - 1, 1 - (e.clientY - rect.top) * 2 / rect.height);
        ray.setFromCamera(pointOnCanvas, camera);
        const label = select.value;
        const pick = pickPelvisSurface(THREE, ray, bones.filter(bone => bone.visible), label);
        if (!pick) {
          status.textContent = 'Для ' + label + ' выберите видимую поверхность ' + (landmarks[label].side === 'L' ? 'левой' : 'правой') + ' КТ-тазовой кости.';
          return;
        }
        picks.set(label, {...pick, cameraPositionM: camera.position.toArray(), cameraTargetM: orbit.target.toArray()});
        const marker = markers.get(label);
        marker.position.fromArray(pick.restPointM);
        status.textContent = label + ' отмечен на ' + pick.meshId;
        if (picks.size < names.length) select.value = names.find(name => !picks.has(name));
        showPlacements();
      });
      element('[data-clear]').onclick = () => {
        picks.delete(select.value);
        status.textContent = select.value + ' снят.';
        showPlacements();
      };
      for (const button of panel.querySelectorAll('[data-view]')) button.onclick = () => setView(button.dataset.view);
      method.oninput = showPlacements;
      orbit.addEventListener('change', render);

      function evidenceImage() {
        render();
        const canvas = document.createElement('canvas');
        const {width, height} = renderer.domElement;
        canvas.width = width;
        canvas.height = height + 40;
        const ctx = canvas.getContext('2d');
        ctx.drawImage(renderer.domElement, 0, 0);
        ctx.fillStyle = '#111c2b';
        ctx.fillRect(0, height, width, 40);
        ctx.font = '16px system-ui';
        const labelWidth = (width - 24) / names.length;
        for (const [index, label] of names.entries()) {
          const hex = '#' + landmarks[label].color.toString(16).padStart(6, '0');
          ctx.fillStyle = hex;
          ctx.fillText(label, 14 + index * labelWidth, height + 25);
          const projected = markers.get(label).position.clone().project(camera);
          pointOnCanvas.set(projected.x, projected.y);
          ray.setFromCamera(pointOnCanvas, camera);
          const surface = ray.intersectObjects(bones, false)[0];
          if (!surface || surface.point.distanceTo(markers.get(label).position) > .002) continue;
          const x = (projected.x + 1) * width / 2;
          const y = (1 - projected.y) * height / 2;
          ctx.strokeStyle = hex;
          ctx.lineWidth = 2;
          ctx.beginPath();
          ctx.arc(x, y, 6, 0, 2 * Math.PI);
          ctx.stroke();
          ctx.lineWidth = 3;
          ctx.strokeStyle = '#111c2b';
          ctx.strokeText(label, x + 9, y - 8);
          ctx.fillText(label, x + 9, y - 8);
        }
        return canvas;
      }

      exportButton.onclick = async () => {
        exportButton.disabled = true;
        const previousView = currentView;
        const cameraPosition = camera.position.clone();
        const target = orbit.target.clone();
        try {
          const zip = new JSZip();
          const evidence = {};
          const rendered = [];
          for (const name of Object.keys(views)) {
            setView(name);
            const file = 'pelvis-' + name + '.png';
            evidence[name] = {file, cameraPositionM: camera.position.toArray(), cameraTargetM: orbit.target.toArray()};
            rendered.push({file, canvas: evidenceImage()});
          }
          const payload = {
            units: 'm',
            reference: {sequenceId: reference.sequenceId, frameIndex: reference.frameIndex,
              axes, space: 'CT rig registered resting world coordinates'},
            virtualPelvisMarkers: {
              landmarkDefinition: method.value.trim(),
              restPoints: Object.fromEntries(names.map(name => [name, picks.get(name).restPointM]))
            },
            meshes: reference.bones.map(({side, meshId, source, matrix}) =>
              ({side, meshId, source, meshLocalToRestColumnMajor: matrix.toArray()})),
            placements: Object.fromEntries(names.map(name => [name, picks.get(name)])),
            evidence
          };
          zip.file('ct-pelvis-landmarks.json', JSON.stringify(payload, null, 2) + '\n');
          for (const {file, canvas} of rendered) {
            const blob = await new Promise((resolve, reject) => canvas.toBlob(image =>
              image ? resolve(image) : reject(Error('Не удалось сохранить ' + file)), 'image/png'));
            zip.file(file, await blob.arrayBuffer());
          }
          fileDownload(await zip.generateAsync({type: 'blob'}), 'ct-pelvis-landmarks.zip');
          status.textContent = 'Координаты и изображения сохранены в ZIP.';
        } catch (error) {
          status.textContent = error.message;
        } finally {
          setView(previousView);
          orbit.target.copy(target);
          camera.position.copy(cameraPosition);
          orbit.update();
          showPlacements();
        }
      };

      viewport.append(renderer.domElement);
      element('[data-tools]').hidden = false;
      const resize = () => {
        const {clientWidth: width, clientHeight: height} = viewport;
        if (!width || !height) return;
        renderer.setSize(width, height);
        camera.aspect = width / height;
        camera.updateProjectionMatrix();
        render();
      };
      new ResizeObserver(resize).observe(viewport);
      resize();
      setView('oblique');
      element('[data-start]').disabled = true;
      status.textContent = 'Открыт опорный кадр ' + reference.sequenceId + '.';
      showPlacements();
      activeRenderer = renderer;
      restoreFrame = render;
    } catch (error) {
      renderer?.dispose();
      status.textContent = error.message;
    }
  };

  return {
    captureIsolatedPelvisViews() {
      const reference = getReference();
      if (!activeRenderer) {
        const renderer = new THREE.WebGLRenderer({antialias: true});
        try {
          return isolatedPelvisCapture(THREE, renderer, reference);
        } finally {
          renderer.dispose();
        }
      }
      const size = activeRenderer.getSize(new THREE.Vector2());
      const pixelRatio = activeRenderer.getPixelRatio();
      try {
        return isolatedPelvisCapture(THREE, activeRenderer, reference);
      } finally {
        activeRenderer.setPixelRatio(pixelRatio);
        activeRenderer.setSize(size.x, size.y, false);
        restoreFrame();
      }
    },
    raycastIsolatedPelvisPixel(view, pixel, label) {
      return raycastIsolatedPelvisPixel(THREE, getReference(), view, pixel, label);
    }
  };
}
