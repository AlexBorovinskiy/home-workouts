import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {once} from 'node:events';
import {createReadStream} from 'node:fs';
import {mkdir, readFile, readdir, stat, writeFile} from 'node:fs/promises';
import {createServer} from 'node:http';
import {createRequire} from 'node:module';
import {dirname, join, resolve} from 'node:path';
import {fileURLToPath} from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(process.argv[2] ?? join(here, '..', 'mirrored-girdle'));
const output = resolve(process.argv[3] ?? here);
const digest = data => createHash('sha256').update(data).digest('hex');
const originalScript = await readFile(join(root, 'viewer.js'), 'utf8');
const replayBytes = await readFile(join(root, 'replay-data.js'));
const replayScript = replayBytes.toString('utf8').trim();
const prefix = 'window.CT_REPLAY = ';
assert(replayScript.startsWith(prefix) && replayScript.endsWith(';'));
const replay = JSON.parse(replayScript.slice(prefix.length, -1));
assert.equal(replay.frames.length, 337);
assert.equal(replay.meshes.length, 160);
const chunks = (await readdir(root)).filter(name => /^ct-geometry-\d+\.js$/.test(name)).sort();
assert(chunks.length);

const bottom = replay.frames.findIndex(row => row.holdUntil !== undefined);
assert.equal(bottom, 168);
const halfwayTime = replay.frames[bottom].t / 2;
const midpoint = replay.frames.slice(0, bottom).reduce((nearest, row, i) =>
  Math.abs(row.t - halfwayTime) < Math.abs(replay.frames[nearest].t - halfwayTime) ? i : nearest, 0);
const samples = [
  {id: 'standing', label: 'Исходная стойка', index: 0},
  {id: 'mid-descent', label: 'Середина спуска', index: midpoint},
  {id: 'bottom', label: 'Нижняя точка', index: bottom},
];

// The sagittal reflection of each left arm mesh can be verified without rendering.
const left = replay.meshes.flatMap((mesh, i) => {
  if (!mesh.id.startsWith('[')) return [];
  const [group, side, body] = JSON.parse(mesh.id);
  if (group !== 'AAH' || side !== 'left') return [];
  assert(mesh.mirrorZ && body.startsWith('L'));
  const pairedBody = 'R' + body.slice(1);
  const partner = replay.meshes.findIndex(entry => entry.id.startsWith('[') && JSON.parse(entry.id)[2] === pairedBody);
  assert(partner >= 0);
  assert.equal(mesh.geometry, replay.meshes[partner].geometry);
  return [[i, partner]];
});
assert.equal(left.length, 30);
const signs = [1, 1, -1, 1];
let maxMirrorResidual = 0;
for (const row of replay.frames) {
  for (const [i, partner] of left) {
    for (let k = 0; k < 16; k++) {
      const expected = row.matrices[partner][k] * signs[k % 4] * signs[Math.floor(k / 4)];
      maxMirrorResidual = Math.max(maxMirrorResidual, Math.abs(row.matrices[i][k] - expected));
    }
  }
}
assert(maxMirrorResidual < 1e-10, `Arm reflection residual: ${maxMirrorResidual}`);

// This hook only freezes the observation camera. The shipped viewer renders its own meshes and poses.
const token = '    window.getCtReplayState = ';
assert(originalScript.includes(token));
const hook = `    window.configureMvp08bCamera = indices => {
      activeView = null;
      const shotBounds = new THREE.Box3();
      for (const i of indices) shotBounds.union(poseBounds[i]);
      const sphere = shotBounds.getBoundingSphere(new THREE.Sphere());
      const spread = Math.tan(camera.fov * Math.PI / 360) * Math.min(camera.aspect, 1);
      const distance = Math.min(orbit.maxDistance, sphere.radius * 1.12 / spread);
      const direction = new THREE.Vector3(1, .22, .58).normalize();
      orbit.target.copy(sphere.center);
      camera.position.copy(direction).multiplyScalar(distance).add(sphere.center);
      orbit.update();
      render();
    };
    window.mirrorHandCenters = () => ['RA4M3', 'LA4M3'].map(body => {
      const i = meshes.findIndex(mesh => mesh.id[0] === '[' && JSON.parse(mesh.id)[2] === body);
      const object = objects[i];
      return object.geometry.boundingBox.getCenter(new THREE.Vector3())
        .applyMatrix4(object.matrixWorld).project(camera).toArray();
    });
`;
const servedViewer = originalScript.replace(token, hook + token);
const allowed = new Set(['index.html', 'three-offline.js', 'replay-data.js', ...chunks]);
const server = createServer(async (request, response) => {
  const name = new URL(request.url, 'http://127.0.0.1').pathname.slice(1);
  if (name === 'viewer.js') {
    response.writeHead(200, {'Content-Type': 'application/javascript'}).end(servedViewer);
    return;
  }
  if (!allowed.has(name)) {
    response.writeHead(404).end();
    return;
  }
  try {
    const file = join(root, name);
    const size = (await stat(file)).size;
    const type = name.endsWith('.html') ? 'text/html; charset=utf-8' : 'application/javascript';
    response.writeHead(200, {'Content-Type': type, 'Content-Length': size});
    createReadStream(file).on('error', () => response.destroy()).pipe(response);
  } catch {
    response.writeHead(404).end();
  }
});
server.listen(0, '127.0.0.1');
await once(server, 'listening');
const load = createRequire(import.meta.url);
const runtimeModules = process.env.CODEX_PRIMARY_RUNTIME_NODE_MODULES;
const {chromium} = load(runtimeModules ? join(runtimeModules, 'playwright') : 'playwright');
let browser;
try {
  await mkdir(output, {recursive: true});
  browser = await chromium.launch({executablePath: process.env.CHROMIUM_PATH ?? (runtimeModules ? '/usr/bin/chromium' : undefined),
    args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--no-sandbox']});
  const page = await browser.newPage({viewport: {width: 1220, height: 1000}, deviceScaleFactor: 1});
  const failures = [];
  page.on('pageerror', error => failures.push(error.message));
  const address = `http://127.0.0.1:${server.address().port}/`;
  await page.route('**/*', route => {
    if (route.request().url().startsWith(address)) return route.continue();
    failures.push(route.request().url());
    return route.abort();
  });
  await page.goto(address + 'index.html', {waitUntil: 'load', timeout: 120000});
  if (await page.locator('#error').isVisible()) throw Error(await page.locator('#error').textContent());
  await page.waitForFunction(() => window.getCtReplayState?.().meshCount === 160, null, {timeout: 60000});
  await page.addStyleTag({content: '#viewport {width:700px;height:690px} #viewport #phase {font-weight:600}'});
  await page.evaluate(indices => window.configureMvp08bCamera(indices), samples.map(row => row.index));
  const captures = [];
  for (const {id, label, index} of samples) {
    const state = await page.evaluate(({index, label}) => {
      const slider = document.querySelector('#frame');
      slider.value = String(index);
      slider.dispatchEvent(new Event('input'));
      const pose = getCtReplayState();
      document.querySelector('#phase').textContent = label;
      const {playbackTime, depthMm, frameCount, meshCount, mirrorCount, triangles, camera} = pose;
      return {index: pose.index, playbackTime, depthMm, frameCount, meshCount, mirrorCount, triangles, camera,
        handCentersNdc: window.mirrorHandCenters()};
    }, {index, label});
    assert.equal(state.index, index);
    assert.equal(state.playbackTime, replay.frames[index].t);
    assert(state.triangles > 1_800_000);
    assert(state.handCentersNdc.every(center => Math.abs(center[0]) < .9 && Math.abs(center[1]) < .9));
    if (captures.length) assert.deepEqual(state.camera, captures[0].camera);
    const image = `mvp08b-${id}.png`;
    const screenshot = await page.locator('#viewport').screenshot({path: join(output, image)});
    captures.push({image, label, ...state, sha256: digest(screenshot)});
  }
  assert.deepEqual(failures, []);
  const report = {replaySha256: digest(replayBytes), sourceCommit: replay.sourceCommit,
    armPairs: left.length, maxMirrorResidual, geometryChunks: chunks.length, cameraView: 'fixed front-oblique',
    captures};
  await writeFile(join(output, 'mvp08b-captures.json'), JSON.stringify(report, null, 2) + '\n');

  const photos = await Promise.all(captures.map(async capture => {
    const image = (await readFile(join(output, capture.image))).toString('base64');
    const seconds = capture.playbackTime.toLocaleString('ru-RU', {minimumFractionDigits: 2, maximumFractionDigits: 2});
    const depth = capture.depthMm.toLocaleString('ru-RU', {maximumFractionDigits: 1});
    return `<figure><img alt="${capture.label}" src="data:image/png;base64,${image}"><figcaption>${seconds} с · глубина ${depth} мм</figcaption></figure>`;
  }));
  const montage = await browser.newPage({viewport: {width: 1480, height: 580}, deviceScaleFactor: 1});
  await montage.setContent(`<!doctype html><meta charset="utf-8"><html lang="ru"><style>
    *{box-sizing:border-box}body{margin:0;background:#0d1626;color:#edf2f8;font:17px system-ui}
    main{padding:18px;width:1480px}h1{font-size:26px;margin:0 0 12px}.row{display:flex;gap:12px}
    figure{width:472px;margin:0;border:1px solid #293953;border-radius:8px;overflow:hidden}
    img{display:block;width:100%}figcaption{padding:8px 14px;color:#cad7ec}
    </style><main><h1>MVP-08b · Зеркальные руки в приседе</h1><div class="row">${photos.join('')}</div></main>`,
    {waitUntil: 'load'});
  await montage.locator('main').screenshot({path: join(output, 'mvp08b-three-poses.png')});
  console.log(JSON.stringify(report, null, 2));
} finally {
  if (browser) await browser.close();
  await new Promise(resolveClose => server.close(resolveClose));
}
