import {
  BufferAttribute, BufferGeometry, Color, DirectionalLight, DoubleSide, GridHelper,
  HemisphereLight, Mesh, MeshStandardMaterial, OrbitControls, PerspectiveCamera, Scene,
  Vector3, WebGLRenderer,
} from '../opensim-lab/vendor/three-anatomy.mjs';

const palette = {TIBIA:0xbca8f7, FIBULA:0x8fd4f5, TALUS:0xf5ba65, CALCANEUS:0xa6deb3};
const sideLabels = {r:'Правая нога', l:'Левая нога'};
const contactLabels = {heel:'пятка', mt1:'первая плюсневая', mt5:'пятая плюсневая'};
const get = id => document.getElementById(id);
const degrees = value => new Intl.NumberFormat('ru-RU', {maximumFractionDigits:2}).format(value) + '°';

function createMesh(source) {
  const decoded = atob(source.positionsF32LE);
  const bytes = Uint8Array.from(decoded, char => char.charCodeAt(0));
  const geometry = new BufferGeometry();
  geometry.setAttribute('position', new BufferAttribute(new Float32Array(bytes.buffer), 3));
  geometry.computeVertexNormals();
  geometry.computeBoundingSphere();
  const material = new MeshStandardMaterial({color:palette[source.name] ?? 0xbca8f7, roughness:.74, side:DoubleSide});
  const mesh = new Mesh(geometry, material);
  mesh.name = source.id;
  mesh.matrixAutoUpdate = false;
  return mesh;
}

function mount(data) {
  const canvas = get('model');
  const stage = canvas.parentElement;
  const renderer = new WebGLRenderer({canvas, antialias:true, powerPreference:'low-power'});
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.6));
  const scene = new Scene();
  scene.background = new Color(0x0a1321);
  scene.add(new HemisphereLight(0xebf3ff, 0x495771, 2.15));
  const light = new DirectionalLight(0xffeddb, 2.25);
  light.position.set(1, 2, 1.4);
  scene.add(light);
  const floor = new GridHelper(.68, 16, 0x8292ae, 0x354968);
  scene.add(floor);
  const camera = new PerspectiveCamera(38, 1, .005, 5);
  const orbit = new OrbitControls(camera, canvas);
  orbit.minDistance = .20;
  orbit.maxDistance = 2.4;
  orbit.enablePan = false;
  const legs = new Map();
  const side = get('side'), seek = get('seek'), play = get('play');
  let frameIndex = 0, animation = 0, view = 'oblique';
  const row = () => data.sides[side.value];
  const draw = () => renderer.render(scene, camera);

  function resize() {
    const {clientWidth:width, clientHeight:height} = stage;
    if (!width || !height) return;
    renderer.setSize(width, height, false);
    camera.aspect = width / height;
    camera.updateProjectionMatrix();
    draw();
  }

  function preset(name) {
    view = name;
    const sign = side.value === 'r' ? 1 : -1;
    const direction = {front:[1,.025,0], side:[0,.035,sign], oblique:[.65,.18,sign], ankle:[.45,.16,sign]};
    const {centerM} = row().ankleAxis;
    orbit.target.fromArray(centerM).add(new Vector3(0, name === 'ankle' ? 0 : .18, 0));
    const distance = name === 'ankle' ? .38 : Math.max(.94, .72/camera.aspect);
    camera.position.copy(orbit.target).addScaledVector(new Vector3(...direction[name]).normalize(), distance);
    for (const button of document.querySelectorAll('[data-view]')) {
      button.setAttribute('aria-pressed', String(button.dataset.view === name));
    }
    orbit.update();
    draw();
  }

  function show(index) {
    frameIndex = index;
    const track = row();
    const frame = track.frames[index];
    legs.get(side.value).forEach((mesh, i) => {
      mesh.matrix.fromArray(frame.matrices[i]);
      mesh.matrixWorldNeedsUpdate = true;
    });
    seek.value = index;
    seek.setAttribute('aria-valuetext', `${index + 1} из ${track.frames.length}, ${degrees(frame.angleDeg)}`);
    get('angle').textContent = degrees(frame.angleDeg);
    get('frame').textContent = `Кадр ${index + 1} из ${track.frames.length}`;
    get('caption').textContent = sideLabels[side.value];
    draw();
  }

  function stop() {
    if (animation) cancelAnimationFrame(animation);
    animation = 0;
    play.textContent = 'Воспроизвести';
  }

  function reset() {
    stop();
    const track = row();
    if (!legs.has(side.value)) {
      const meshes = track.meshes.map(createMesh);
      legs.set(side.value, meshes);
      scene.add(...meshes);
    }
    for (const [id, meshes] of legs) {
      for (const mesh of meshes) mesh.visible = id === side.value;
    }
    floor.position.fromArray(track.ankleAxis.centerM);
    floor.position.y = data.floorYM;
    seek.max = track.frames.length - 1;
    get('contact').textContent = track.contact.map(id => contactLabels[id]).join(', ');
    get('range').textContent = track.range.map(degrees).join(' … ');
    preset(view === 'free' ? 'oblique' : view);
    show(0);
  }

  play.onclick = () => {
    if (animation) { stop(); return; }
    if (frameIndex === row().frames.length - 1) show(0);
    play.textContent = 'Пауза';
    const {frames} = row();
    const started = performance.now() - frames[frameIndex].t * 1000;
    function step(now) {
      const time = (now - started) / 1000;
      let index = frameIndex;
      while (index < frames.length - 1 && frames[index + 1].t <= time) index++;
      if (index !== frameIndex) show(index);
      if (index === frames.length - 1) { stop(); return; }
      animation = requestAnimationFrame(step);
    }
    animation = requestAnimationFrame(step);
  };
  side.onchange = reset;
  seek.oninput = () => { stop(); show(Number(seek.value)); };
  get('reset').onclick = () => { stop(); show(0); };
  for (const button of document.querySelectorAll('[data-view]')) button.onclick = () => preset(button.dataset.view);
  for (const button of document.querySelectorAll('[data-offset]')) button.onclick = () => {
    stop();
    const {frames} = row();
    show(frames.findIndex(frame => frame.angleDeg === frames[0].angleDeg + Number(button.dataset.offset)));
  };
  orbit.addEventListener('change', draw);
  orbit.addEventListener('start', () => {
    for (const button of document.querySelectorAll('[data-view]')) button.setAttribute('aria-pressed', 'false');
    view = 'free';
  });
  new ResizeObserver(resize).observe(stage);
  resize();
  reset();
  window.__ctLinkedAnkleReplay = {
    state: () => ({side:side.value, frameIndex, playing:Boolean(animation), view,
      camera:camera.position.toArray(), meshes:legs.get(side.value).map(mesh => mesh.name),
      matrices:legs.get(side.value).map(mesh => mesh.matrix.toArray())}),
  };
}

try { mount(JSON.parse(get('replay-data').textContent)); }
catch (error) {
  const status = get('error');
  status.hidden = false;
  status.textContent = 'Не удалось открыть КТ-модель. ' + error.message;
  console.error(error);
}
