import * as T from 'three';
import {identify, openArchive} from './archive.mjs';
import {demoInput} from './demo.mjs';
import {importReplay} from './importer.mjs';
import {createComparison, createSourceComparison} from './sync.mjs';

const byId = id => document.getElementById(id);
const viewport = byId('viewport'), slider = byId('time'), picker = byId('archive');
const labels = {
  demo: ['Демо', 'Демо-робот', 'Синтетическое приседание'],
  c05: ['c05', 'Исходная c05', 'Записанные мировые позы'],
  seek2: ['Оригинал B', 'Оригинал B · seek2', 'Записанные мировые позы']
};
const fmt = new Intl.NumberFormat('ru-RU');
const seconds = t => t.toFixed(2).replace('.', ',');
const attr = (id, key, value) => byId(id).setAttribute(key, String(value));
const display = (id, value) => { byId(id).textContent = value; };
const views = document.querySelectorAll('[data-view]');
const cameraDirections = {oblique: [1.25, .41, 1.48], front: [1, 0, 0], side: [0, 0, 1], back: [-1, 0, 0]};
const camera = new T.OrthographicCamera(-1, 1, 1, -1, .01, 90);
let renderer, orbit, sceneData, grid, shadow, bounds, pose;
let original, comparison, standard, driven, paired = false, active = null;
let sourceTriangles = 0, comparisonTriangles = 0, transport = 0;
let sourceCamera, sameCamera = false, childDrawn = false, sacrumDrawn = false, pelvisDrawn = 0;
let view = 'oblique', playing = false, busy = true, speed = 1, startTime, startedAt, animation;
let depthMax = 1, failure = null;

function setBusy(value, message) {
  busy = value;
  byId('loading').hidden = !value;
  if (value) display('loadingText', message);
  for (const el of document.querySelectorAll('button, input, select')) {
    el.disabled = value || (!sceneData && el.id !== 'open' && el !== picker);
  }
  if (!busy && pose && sceneData) {
    byId('prev').disabled = !pose.time;
    byId('next').disabled = pose.time === sceneData.playback.end;
  }
  byId('dual').disabled = busy || !standard;
  byId('driven').disabled = busy || !driven;
  if (orbit) orbit.enabled = !busy;
}

function error(code, message) {
  failure = code;
  byId('error').hidden = false;
  display('errorText', message);
  byId('dismiss').hidden = !sceneData;
}

function drawAxes() {
  const q = camera.quaternion.clone().invert();
  const axes = [[1, 0, 0, '#ff986d', 'X'], [0, 1, 0, '#88dfc1', 'Y'], [0, 0, 1, '#8ec7fb', 'Z']];
  const elements = [];
  for (const [x, y, z, color, label] of axes) {
    const v = new T.Vector3(x, y, z).applyQuaternion(q);
    if (Math.hypot(v.x, v.y) < .08) continue;
    const line = document.createElementNS('http://www.w3.org/2000/svg', 'path');
    line.setAttribute('d', 'M0 0L' + v.x * 24 + ' ' + -v.y * 24);
    line.setAttribute('stroke', color);
    line.setAttribute('stroke-width', '2');
    const text = document.createElementNS('http://www.w3.org/2000/svg', 'text');
    text.setAttribute('x', v.x * 35);
    text.setAttribute('y', 4 - v.y * 35);
    text.setAttribute('text-anchor', 'middle');
    text.setAttribute('fill', color);
    text.setAttribute('font-size', '11');
    text.textContent = label;
    elements.push(line, text);
  }
  byId('axes').replaceChildren(...elements);
}

function panes() {
  const w = viewport.clientWidth, h = viewport.clientHeight;
  const stack = paired && w < 560;
  return {w, h, width: paired && !stack ? Math.floor(w / 2) : w,
    height: stack ? Math.floor(h / 2) : h, stack};
}

function draw() {
  if (!sceneData || busy || !pose) return;
  const {w,h,width,height,stack} = panes();
  renderer.setScissorTest(false);
  renderer.setViewport(0,0,w,h);
  renderer.clear();
  sourceCamera = null;
  sameCamera = childDrawn = sacrumDrawn = false;
  pelvisDrawn = 0;
  function pane(x,y,scene) {
    renderer.setScissorTest(true);
    renderer.setViewport(x,y,width,height);
    renderer.setScissor(x,y,width,height);
    if (shadow) renderer.render(shadow, camera);
    renderer.render(scene, camera);
    return renderer.info.render.triangles;
  }
  sourceTriangles = pane(0,stack ? h - height : 0,sceneData.scene);
  comparisonTriangles = 0;
  if (paired) {
    try {
      comparison.verify(pose);
      comparisonTriangles = pane(w - width,0,comparison.scene);
      if (!sameCamera || (!active.knee?.method && childDrawn)) throw new Error('render-desync');
      comparison.verify(pose);
    } catch {
      rejectComparison();
    }
  }
  renderer.setScissorTest(false);
}

function resize() {
  if (!bounds) return;
  const {w,h,width,height,stack} = panes();
  if (!w || !h) return;
  byId('stage').classList.toggle('stack', stack);
  const aspect = width / height;
  const size = bounds.getSize(new T.Vector3());
  const half = Math.max(size.y * (paired ? (stack ? .76 : .68) : w < 560 ? .69 : .60),
    (paired ? .56 : .65) * Math.hypot(size.x, size.z) / aspect);
  const offset = (stack ? -.06 : paired ? .035 : w < 560 ? .107 : 0) * half;
  Object.assign(camera, {left: -aspect * half, right: aspect * half, top: half + offset, bottom: -half + offset});
  camera.updateProjectionMatrix();
  renderer.setSize(w, h, false);
  draw();
}

function setView(name) {
  view = name;
  for (const b of views) b.setAttribute('aria-pressed', String(b.dataset.view === name));
  if (name === 'custom') return;
  const center = bounds.getCenter(new T.Vector3());
  const direction = new T.Vector3(...cameraDirections[name]).normalize();
  camera.position.copy(center).addScaledVector(direction, 6);
  camera.zoom = 1;
  camera.updateProjectionMatrix();
  orbit.target.copy(center);
  orbit.update();
  drawAxes();
  draw();
}

// Cosmetic floor shading is confined to a separate synthetic backdrop.
function demoShade() {
  const scene = new T.Scene();
  const canvas = document.createElement('canvas');
  canvas.width = canvas.height = 128;
  const ctx = canvas.getContext('2d'), wash = ctx.createRadialGradient(64,64,0,64,64,64);
  wash.addColorStop(0, '#061923c0');
  wash.addColorStop(.6, '#06192359');
  wash.addColorStop(1, '#06192300');
  ctx.fillStyle = wash;
  ctx.fillRect(0,0,128,128);
  const mat = new T.MeshBasicMaterial({map: new T.CanvasTexture(canvas), transparent: true, depthWrite: false});
  const g = new T.PlaneGeometry(1,1);
  for (const [x,z,w,d] of [[0,0,1.65,1.21],[.07,.15,.61,.33],[.07,-.15,.61,.33]]) {
    const patch = new T.Mesh(g, mat);
    patch.position.set(x, -.001, z);
    patch.rotation.x = -Math.PI/2;
    patch.scale.set(w,d,1);
    scene.add(patch);
  }
  scene.dispose = () => { g.dispose(); mat.map.dispose(); mat.dispose(); };
  return scene;
}

function frameBounds(data) {
  const full = new T.Box3(), box = new T.Box3(), matrix = new T.Matrix4();
  for (const frame of data.frames) {
    for (let i = 0; i < data.objects.length; i++) {
      box.copy(data.objects[i].geometry.boundingBox).applyMatrix4(matrix.fromArray(frame.matrices[i]));
      full.union(box);
    }
  }
  return full;
}

function lightScene() {
  sceneData.scene.onBeforeRender = (_renderer, _scene, renderedCamera) => { sourceCamera = renderedCamera; };
  const fill = new T.HemisphereLight(0xfffef6, 0x7f9da5, 1.55);
  const key = new T.DirectionalLight(0xfff4e4, 2.1), rim = new T.DirectionalLight(0xb8e6fa, 2.65);
  key.position.set(3, 6, 2);
  rim.position.set(-3, 2, -3);
  const center = bounds.getCenter(new T.Vector3());
  grid = new T.GridHelper(8, 32, 0x84bdba, 0x829fa8);
  grid.position.set(center.x, sceneData.floorY, center.z);
  grid.material.transparent = true;
  grid.material.opacity = .2;
  grid.material.depthWrite = false;
  grid.visible = byId('grid').getAttribute('aria-pressed') === 'true';
  sceneData.scene.add(fill, key, rim, grid);
  if (standard) comparisonLights(standard);
  if (driven) comparisonLights(driven);
  if (sceneData.kind === 'demo') shadow = demoShade();
}

function comparisonLights(pair) {
  pair.scene.onBeforeRender = (_renderer, _scene, renderedCamera) => {
    sameCamera = renderedCamera === sourceCamera;
  };
  if (pair.output) pair.output.onBeforeRender = () => { childDrawn = true; };
  if (pair.sacrumOutput) pair.sacrumOutput.onBeforeRender = () => { sacrumDrawn = true; };
  pair.pelvisOutputs.forEach((mesh, i) => {
    mesh.onBeforeRender = () => { pelvisDrawn |= 1 << i; };
  });
  for (const obj of sceneData.scene.children) {
    if (obj.isLight || obj === grid) pair.scene.add(obj.clone());
  }
}

const graphX = t => 5 + 290 * t / sceneData.playback.end;
const graphY = d => 10 + 74 * (d / depthMax);

function setupTimeline() {
  const {frames, playback} = sceneData;
  depthMax = frames[playback.bottom].pelvisDropMm;
  const points = [];
  for (const f of frames) {
    points.push([graphX(f.t), graphY(f.pelvisDropMm)]);
    if (f.holdUntil !== undefined) {
      points.push([graphX(f.holdUntil), graphY(f.pelvisDropMm)]);
      attr('graphHold', 'x', graphX(f.t));
      attr('graphHold', 'width', graphX(f.holdUntil) - graphX(f.t));
      byId('hold').style.left = 100 * f.t / playback.end + '%';
      byId('hold').style.width = 100 * (f.holdUntil - f.t) / playback.end + '%';
    }
  }
  const line = 'M' + points.map(p => p.join(' ')).join('L');
  attr('trace', 'd', line);
  attr('area', 'd', line + 'L295 10L5 10Z');
  slider.max = playback.end;
  display('duration', seconds(playback.end) + ' с');
  display('graphEnd', playback.end.toLocaleString('ru-RU') + ' с');
  display('total', ' / ' + frames.length);
}

function describeMode() {
  const profile = paired && comparison === driven, demo = sceneData.kind === 'demo';
  byId('stage').classList.toggle('paired', paired);
  attr('solo', 'aria-pressed', !paired);
  attr('dual', 'aria-pressed', paired && !profile);
  attr('driven', 'aria-pressed', profile);
  byId('dual').disabled = busy || !standard;
  byId('driven').disabled = busy || !driven;
  display('dual', demo ? 'Голень' : standard?.output ? 'Таз + колено' : 'Таз от 107');
  display('driven', demo ? 'Корпус' : 'Профиль');
  byId('openProfile').hidden = demo;
  display('openProfile', driven ? 'Заменить профиль' : 'Открыть профиль');
  display('profileStatus', demo ? 'Демо · программные команды' :
    (sceneData.kind === 'seek2' ? 'B · 571 ключ' : 'c05 · 337 ключей') +
    (driven ? ' · профиль проверен' : ' · нет профиля'));
  display('cadence', profile ? 'Непрерывно' : 'По ключам');
  byId('labels').hidden = byId('pairInfo').hidden = !paired;
  byId('sourceNote').hidden = paired;
  const weld = Boolean(comparison?.pelvisOutputs.length), knee = Boolean(comparison?.output);
  byId('attach').hidden = sceneData.kind !== 'seek2' || profile || !standard || Boolean(standard?.output);
  byId('pelvisInfo').hidden = !weld;
  byId('kneeInfo').hidden = !knee;
  byId('sacrumInfo').classList.toggle('child', profile);
  byId('sacrumDeltaRow').hidden = !profile;
  display('anchorLabel', demo ? 'Шасси · 0' : 'Крестец 107');
  display('anchorRole', profile ? (demo ? 'Расчёт' : 'Расчёт из профиля') : 'Внешняя запись');
  display('bodyLabel', demo ? 'Корпус · одно тело' : 'Таз · одно тело');
  display('anchorDeltaLabel', demo ? 'Расхождение шасси' : 'Расхождение крестца');
  display('leftLabel', demo ? '1 · пояс' : '127 · слева');
  display('rightPart', demo ? '2 · кожух' : '128 · справа');
  display('weldNote', demo ? 'Синтетическая связь двух тел. Данные человека не используются.' :
    profile ? (sceneData.kind === 'seek2' ? 'Диагностика по выборке.' : 'Диагностика c05.') +
      ' Корень и связь таза с бедром не зарегистрированы. Эталон P0 — оригинал B при 1×.' :
    'Диагностическое крепление без клинической проверки. Корень не задан.');
  display('sourceNote', !demo ? 'Все 160 · исходная запись. P0 — оригинал B при 1×.'
    : 'Все звенья · исходная запись');
  byId('gap').hidden = true;
  // A missing knee must not obscure the continuously available pelvis.
  byId(weld ? 'kneeInfo' : 'stage').append(byId('gap'));
  display('partName', sceneData.kind === 'demo' ? 'Щиток голени' : 'Голень справа · 0');
}

function describeDelta(id, result) {
  const value = result?.translationMm;
  display(id, value == null ? '—' : (value === 0 ? '0' : value.toExponential(2).replace('.', ',')) + ' мм');
  attr(id, 'title', value == null ? '' : 'Максимальная разница коэффициента ' + result.maxAbs.toExponential(3));
}

function describeSample() {
  const {engineCount, sourceCount, pelvis, knee} = active, total = sceneData.objects.length;
  byId('gap').hidden = !knee || Boolean(knee.method);
  display('coverage', engineCount + ' из ' + total);
  display('rightLabel', engineCount ? (active.sacrum ? 'Расчёт · ' : 'Частичный ENGINE · ') +
    engineCount + '/' + total : 'ENGINE отключён');
  display('context', sourceCount + ' из ' + total + ' · исходная запись');
  if (active.sacrum) describeDelta('sacrumDelta', active.sacrum.error);
  if (pelvis) {
    display('pelvisStatus', {key:'Ключ',hold:'Удержание',interpolated:'Между ключами'}[pelvis.sampling]);
    describeDelta('leftDelta', pelvis.errors[0]);
    describeDelta('rightDelta', pelvis.errors[1]);
  }
  if (knee) {
    display('childRole', knee.method ? 'Только ключи' : 'Нет расчёта');
    describeDelta('delta', knee);
  }
  byId('pairInfo').classList.toggle('unavailable', !engineCount);
  byId('kneeInfo').classList.toggle('unavailable', Boolean(knee && !knee.method));
}

function rejectComparison() {
  pause();
  comparison?.dispose();
  if (comparison === driven) driven = null;
  else standard = null;
  comparison = active = null;
  paired = false;
  describeMode();
  error('comparison', 'Расчёт остановлен. Проверьте время и привязку. Показана только исходная запись.');
  resize();
}

function seek(time, elapsed = time) {
  const {playback, frames} = sceneData;
  const requested = Math.min(playback.end, Math.max(0, time));
  transport = Math.min(playback.end, Math.max(0, elapsed));
  pose = playback.seek(requested);
  if (paired) {
    try {
      active = comparison.sample(pose, requested);
      describeSample();
    } catch {
      rejectComparison();
    }
  }
  slider.value = pose.time;
  const phase = pose.time === 0 ? 'Стойка' : pose.time === playback.end ? 'Возврат' :
    pose.held ? 'Удержание' : pose.index < playback.bottom ? 'Спуск' : 'Подъём';
  display('phase', phase);
  display('elapsed', seconds(pose.time));
  slider.setAttribute('aria-valuetext', seconds(pose.time) + ' с · ' + phase);
  byId('progress').style.width = (100 * pose.time / playback.end) + '%';
  display('drop', Math.round(pose.depth));
  display('key', pose.index + 1);
  byId('prev').disabled = !pose.time;
  byId('next').disabled = pose.index === frames.length - 1;
  attr('cursor', 'cx', graphX(pose.time));
  attr('cursor', 'cy', graphY(pose.depth));
  attr('hair', 'd', 'M' + graphX(pose.time) + ' 2v90');
  draw();
}

function pause() {
  playing = false;
  cancelAnimationFrame(animation);
  attr('playIcon', 'href', '#i-play');
  attr('play', 'aria-label', 'Воспроизвести');
}

function tick() {
  if (!playing) return;
  transport = Math.min(sceneData.playback.end, startTime + (performance.now() - startedAt) * .001 * speed);
  const time = paired && !comparison.continuous ? comparison.keyTime(transport) : transport;
  if (time > pose.time) seek(time, transport);
  if (pose.time >= sceneData.playback.end) pause();
  else if (playing) animation = requestAnimationFrame(tick);
}

function togglePlay() {
  if (playing) return pause();
  if (pose.time === sceneData.playback.end) seek(0);
  startTime = transport;
  startedAt = performance.now();
  playing = true;
  attr('playIcon', 'href', '#i-pause');
  attr('play', 'aria-label', 'Пауза');
  // A paused scrub can be ahead of its last key. Restore the pose immediately
  // without rewinding the transport or waiting for the next animation frame.
  if (paired && !comparison.continuous) {
    const key = comparison.keyTime(transport);
    if (key !== pose.time) seek(key, transport);
  }
  if (playing) animation = requestAnimationFrame(tick);
}

function jump(time) {
  pause();
  seek(time);
}

function step(direction) {
  const frames = sceneData.frames;
  const n = direction > 0 ? pose.index + 1 : pose.index - Number(pose.time === frames[pose.index].t);
  jump(frames[Math.max(0, Math.min(frames.length - 1, n))].t);
}

function release() {
  standard?.dispose();
  driven?.dispose();
  original = standard = driven = comparison = active = pose = null;
  paired = false;
  shadow?.dispose();
  shadow = null;
  grid?.dispose();
  sceneData?.dispose();
  sceneData = null;
}

async function loadScene(file) {
  pause();
  failure = null;
  byId('error').hidden = true;
  setBusy(true, file ? 'Проверяем архив и объекты…' : 'Создаём демо…');
  try {
    const kind = file && identify(file.size);
    const input = file
      ? await openArchive(new Uint8Array(await file.arrayBuffer()), kind)
      : await demoInput(T);
    const data = await importReplay(T, input);
    const newBounds = frameBounds(data);
    let pair = null, robot = null;
    try {
      pair = await createComparison(input, data);
      if (data.kind === 'demo') robot = await createSourceComparison(input, data);
    } catch (err) {
      if (data.kind === 'demo') {
        pair?.dispose();
        data.dispose();
        throw err;
      }
      error('weld-input', 'Привязка таза не прошла проверку. Доступна только исходная запись.');
    }
    release();
    original = input;
    sceneData = data;
    comparison = standard = pair;
    driven = robot;
    paired = data.kind === 'demo';
    describeMode();
    bounds = newBounds;
    lightScene();
    const [mode, title, subtitle] = labels[data.kind];
    display('mode', mode + ' · не приёмка');
    display('title', title);
    display('subtitle', subtitle);
    byId('toDemo').hidden = data.kind === 'demo';
    const {count, indexed, reflected, triangles} = data.initial;
    for (const [key, value] of Object.entries({meshes: count, indexed, mirrors: reflected, triangles})) {
      display(key, fmt.format(value));
    }
    display('receipt', 'Хеши и счётчики исходной записи');
    setupTimeline();
    // Apply a real key before rendering. The demo opens part way into its synthetic descent.
    setView('oblique');
    resize();
    setBusy(false);
    seek(data.kind === 'demo' ? data.frames[10].t : 0);
  } catch (err) {
    setBusy(false);
    const safeCode = /^[a-z0-9-]{1,48}$/.test(err.message) ? err.message : 'input';
    error(safeCode, 'Не удалось открыть запись (' + safeCode + '). ' +
      (sceneData ? 'На экране предыдущая сцена.' : 'Проверьте входные данные.'));
  } finally {
    picker.value = '';
  }
}

function chooseMode(value) {
  if (busy || paired === value || (value && !comparison)) return;
  pause();
  paired = value;
  comparison?.clear();
  active = null;
  describeMode();
  seek(value && comparison.continuous ? transport : pose.time, transport);
  resize();
}

function selectComparison(next) {
  if (busy || !next || (paired && comparison === next)) return;
  pause();
  comparison?.clear();
  comparison = next;
  paired = false;
  chooseMode(true);
}

async function openProfile(file) {
  pause();
  // A failed replacement must not leave a stale profile or activate the
  // recording-driven comparison. Only explicit user selection restarts it.
  chooseMode(false);
  if (comparison === driven) comparison = standard;
  driven?.dispose();
  driven = null;
  setBusy(true, 'Проверяем профиль, часы и привязки…');
  try {
    if (!file.size || file.size > 100000 || sceneData.kind === 'demo') throw new Error('profile');
    driven = await createSourceComparison(original, sceneData, new Uint8Array(await file.arrayBuffer()));
    comparisonLights(driven);
    failure = null;
    byId('error').hidden = true;
    setBusy(false);
    selectComparison(driven);
  } catch {
    driven?.dispose();
    driven = null;
    setBusy(false);
    describeMode();
    error('profile-input', 'Профиль не подходит к записи или изменён. Расчёт отключён. Показана только запись.');
  } finally {
    byId('profile').value = '';
  }
}

async function attachDonors(event) {
  event.preventDefault();
  const chosen = ['track', 'knee', 'lower'].map(key => [key, byId(key).files[0]]);
  byId('donors').close();
  setBusy(true, 'Проверяем регистрацию правого колена…');
  try {
    if (sceneData.kind !== 'seek2' || !standard || standard.output) throw new Error('source');
    const files = {};
    for (const [key, file] of chosen) {
      if (!file || !file.size || file.size > 16 * 1024 * 1024) throw new Error('size');
      files[key] = new Uint8Array(await file.arrayBuffer());
    }
    const combined = await createComparison(original, sceneData, files);
    standard.dispose();
    comparison = standard = combined;
    paired = false;
    comparisonLights(combined);
    failure = null;
    byId('error').hidden = true;
    setBusy(false);
    chooseMode(true);
  } catch {
    setBusy(false);
    error('donor-input', 'Входы 19 → 0 не прошли проверку. Расчёт колена не подключён.');
  }
}

async function saveSnapshot() {
  pause();
  setBusy(true, 'Читаем объекты сцены…');
  try {
    const result = await sceneData.capture();
    const bytes = new Blob([JSON.stringify(result.records)], {type:'application/json'});
    const link = document.createElement('a');
    link.download = 'mesh-' + sceneData.kind + '-' + result.sha256.slice(0,12) + '.json';
    link.href = URL.createObjectURL(bytes);
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 10000);
    display('receipt', 'SHA-256 · ' + result.sha256.slice(0,16) + '…');
  } catch {
    error('snapshot', 'Объекты или время изменились. Снимок не сохранён.');
  } finally {
    setBusy(false);
  }
}

function connectControls() {
  byId('dual').onclick = () => selectComparison(standard);
  byId('driven').onclick = () => selectComparison(driven);
  byId('openProfile').onclick = () => { pause(); byId('profile').click(); };
  byId('profile').onchange = e => { if (e.target.files.length) openProfile(e.target.files[0]); };
  byId('solo').onclick = () => chooseMode(false);
  byId('snap').onclick = () => jump(sceneData.frames[pose.index].t);
  byId('attach').onclick = () => { pause(); byId('donors').showModal(); };
  byId('cancelDonors').onclick = () => byId('donors').close();
  byId('donors').onclose = () => byId('donorForm').reset();
  byId('donorForm').onsubmit = attachDonors;
  byId('dismiss').onclick = () => { failure = null; byId('error').hidden = true; };
  byId('open').onclick = () => picker.click();
  picker.onchange = () => { if (picker.files.length) loadScene(picker.files[0]); };
  byId('toDemo').onclick = () => loadScene(null);
  byId('snapshot').onclick = saveSnapshot;
  slider.oninput = () => jump(Number(slider.value));
  byId('graph').onclick = event => {
    if (busy || !sceneData) return;
    const r = byId('graph').getBoundingClientRect();
    jump((((event.clientX - r.left) / r.width) * 300 - 5) / 290 * sceneData.playback.end);
  };
  byId('play').onclick = togglePlay;
  byId('start').onclick = () => jump(0);
  byId('prev').onclick = () => step(-1);
  byId('next').onclick = () => step(1);
  byId('bottom').onclick = () => jump(sceneData.frames[sceneData.playback.bottom].t);
  byId('speed').onchange = e => {
    speed = Number(e.target.value);
    startTime = transport;
    startedAt = performance.now();
  };
  for (const button of views) button.onclick = () => setView(button.dataset.view);
  byId('center').onclick = () => setView(view === 'custom' ? 'oblique' : view);
  byId('grid').onclick = () => {
    grid.visible = !grid.visible;
    for (const pair of [standard, driven]) {
      if (pair) pair.scene.children.find(m => m.type === 'GridHelper').visible = grid.visible;
    }
    attr('grid', 'aria-pressed', grid.visible);
    draw();
  };
  document.addEventListener('keydown', event => {
    if (busy || !sceneData || byId('donors').open || event.metaKey || event.ctrlKey || event.altKey ||
      event.target.matches('select, input') || (event.target.matches('button') && event.code === 'Space')) return;
    const action = {Space: togglePlay, Home: () => jump(0), End: () => jump(sceneData.playback.end),
      ArrowLeft: () => step(-1), ArrowRight: () => step(1)}[event.code];
    if (action) {
      event.preventDefault();
      action();
    }
  });
  document.addEventListener('visibilitychange', () => { if (document.hidden) pause(); });
}

// An aggregate-only probe for a local browser test. No buffers, names or world rows leave the scene.
window.getReplayState = () => ({
  busy, failure, kind: sceneData?.kind, playing, speed, view,
  time: pose?.time, index: pose?.index, held: pose?.held, u: pose?.u, keys: sceneData?.frames.length,
  end: sceneData?.playback.end, bottom: sceneData?.playback.bottom,
  meshes: sceneData?.initial.count, digest: sceneData?.initial.sha256, clock: sceneData?.clockHash,
  sourceSha256: sceneData?.sourceHash ?? null,
  sourceMode: !sceneData ? null : sceneData.kind === 'demo' ? 'synthetic' : 'recorded-world',
  renderedTriangles: sourceTriangles, grid: grid?.visible, registeredFK: false,
  comparisonReady: Boolean(comparison), paired, comparison: active,
  comparisonTriangles, cameraZoom: camera.zoom, sameCamera, childDrawn, pelvisDrawn, sacrumDrawn,
  profileReady:Boolean(driven), transport, continuous:!paired || comparison.continuous,
  kneeReady: Boolean(comparison?.output), pelvisReady: Boolean(comparison?.pelvisOutputs.length)
});

try {
  renderer = new T.WebGLRenderer({alpha: true, antialias: true});
  renderer.autoClear = false;
  renderer.setPixelRatio(Math.min(devicePixelRatio, 1.75));
  viewport.appendChild(renderer.domElement);
  orbit = new T.OrbitControls(camera, renderer.domElement);
  orbit.enablePan = false;
  orbit.minZoom = .5;
  orbit.maxZoom = 6;
  orbit.addEventListener('start', () => setView('custom'));
  orbit.addEventListener('change', () => { drawAxes(); draw(); });
  new ResizeObserver(resize).observe(viewport);
  new ResizeObserver(([entry]) => {
    const {width, height} = entry.contentRect;
    if (width && height) {
      attr('cursor', 'rx', 1500 / width);
      attr('cursor', 'ry', 480 / height);
    }
  }).observe(byId('graph'));
  connectControls();
  await loadScene(null);
} catch {
  setBusy(false);
  byId('open').disabled = true;
  error('renderer', 'Для просмотра нужен WebGL 2 в современном браузере.');
}
