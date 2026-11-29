const landmarks = {
  LASI: {side: 'L', color: 0x68d9e7},
  RASI: {side: 'R', color: 0xffc168},
  LPSI: {side: 'L', color: 0xa5b5ff},
  RPSI: {side: 'R', color: 0xf18ccb}
};
const names = Object.keys(landmarks);
const views = {front: [1, 0, 0], back: [-1, 0, 0], oblique: [1, .3, .85]};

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
  let active;

  element('[data-start]').onclick = () => {
    if (active) return;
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

      const bones = reference.bones.map(({geometry, matrix, ...metadata}) => {
        const bone = new THREE.Mesh(geometry, new THREE.MeshStandardMaterial({
          color: metadata.side === 'L' ? 0xc3cfe1 : 0xe1cbbc, side: THREE.DoubleSide, roughness: .8
        }));
        bone.userData = metadata;
        bone.matrixAutoUpdate = false;
        bone.matrix.copy(matrix);
        scene.add(bone);
        return bone;
      });
      scene.updateMatrixWorld(true);
      const bounds = new THREE.Box3();
      bones.forEach(bone => bounds.expandByObject(bone));
      const center = bounds.getCenter(new THREE.Vector3());
      const radius = bounds.getBoundingSphere(new THREE.Sphere()).radius;
      const camera = new THREE.PerspectiveCamera(34, 1, .001, 8);
      const orbit = new OrbitControls(camera, renderer.domElement);
      orbit.target.copy(center);
      orbit.minDistance = radius * 1.25;
      orbit.maxDistance = radius * 12;
      const markers = new Map();
      const picks = new Map();
      const ray = new THREE.Raycaster();
      const pointOnCanvas = new THREE.Vector2();
      let start;

      const render = () => renderer.render(scene, camera);
      function setView(name) {
        orbit.target.copy(center);
        const halfV = THREE.MathUtils.degToRad(camera.fov / 2);
        const halfH = Math.atan(Math.tan(halfV) * camera.aspect);
        const distance = 1.10 * radius / Math.sin(Math.min(halfV, halfH));
        camera.position.copy(center).addScaledVector(new THREE.Vector3(...views[name]).normalize(), distance);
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
        const pick = pickPelvisSurface(THREE, ray, bones, label);
        if (!pick) {
          status.textContent = 'Для ' + label + ' выберите видимую поверхность ' + (landmarks[label].side === 'L' ? 'левой' : 'правой') + ' КТ-тазовой кости.';
          return;
        }
        picks.set(label, {...pick, cameraPositionM: camera.position.toArray(), cameraTargetM: orbit.target.toArray()});
        const marker = markers.get(label);
        marker.position.fromArray(pick.restPointM);
        marker.visible = true;
        status.textContent = label + ' отмечен на ' + pick.meshId;
        if (picks.size < names.length) select.value = names.find(name => !picks.has(name));
        showPlacements();
      });
      element('[data-clear]').onclick = () => {
        picks.delete(select.value);
        markers.get(select.value).visible = false;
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
              axes: {x: 'anterior', y: 'superior', z: 'right'}, space: 'CT rig registered resting world coordinates'},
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
      active = true;
      element('[data-start]').disabled = true;
      status.textContent = 'Открыт опорный кадр ' + reference.sequenceId + '.';
      showPlacements();
    } catch (error) {
      renderer?.dispose();
      status.textContent = error.message;
    }
  };
}
