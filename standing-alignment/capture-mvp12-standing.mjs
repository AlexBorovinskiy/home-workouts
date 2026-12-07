import {createHash} from 'node:crypto';
import {createReadStream} from 'node:fs';
import {readdir, readFile, writeFile} from 'node:fs/promises';
import {createServer} from 'node:http';
import {once} from 'node:events';
import {createRequire} from 'node:module';
import {dirname, join, resolve} from 'node:path';
import {fileURLToPath} from 'node:url';

const output = dirname(fileURLToPath(import.meta.url));
const artifacts = resolve(output, '../..');
const variants = [
  {id: 'control', label: 'Контроль', note: 'Исходная стойка', folder: 'home-workouts-mvp-upper-candidate'},
  {id: 'matched', label: 'Попадание в отвес', note: 'Диагностическая проба с контактами', contacts: 'T1–C7 · 0 → 38 пересечений треугольников', folder: 'home-workouts-mvp12-standing-matched'},
  {id: 'moderate', label: 'Мягкая корректировка', note: 'Сохранён исходный угол черепа', folder: 'home-workouts-mvp12-standing-moderate'},
];
const sha256 = value => createHash('sha256').update(value).digest('hex');
const source = join(output, 'mvp12-standing-landmarks.json');
const file = (folder, name) => readFile(join(folder, name));
let landmarks;
if (process.argv[5] || process.argv[6]) {
  const checks = await Promise.all(['matched', 'moderate'].map(async (name, index) => {
    const path = resolve(process.argv[5 + index] ?? `/tmp/mvp12-standing-${name}-check.json`);
    const data = await readFile(path);
    const {sourceCommit, standing, skullStandingSagittalChangeDeg} = JSON.parse(data);
    return {path, sha256: sha256(data), sourceCommit, standing, skullStandingSagittalChangeDeg};
  }));
  const markerKeys = ['hipMidMm', 'shoulderMidMm', 'skullSurfaceCenterMm', 'shoulderFromHipForwardMm', 'skullFromShoulderForwardMm'];
  if (markerKeys.some(key => JSON.stringify(checks[0].standing.before[key]) !== JSON.stringify(checks[1].standing.before[key])) ||
      checks.some(check => check.standing.time !== 0)) throw Error('The reports do not use the same starting pose');
  landmarks = {reports: {matched: checks[0], moderate: checks[1]}};
  await writeFile(source, JSON.stringify(landmarks, null, 2) + '\n');
} else {
  landmarks = JSON.parse(await readFile(source));
}
const {matched, moderate} = landmarks.reports;
const metrics = [matched.standing.before, matched.standing.after, moderate.standing.after];
const angles = [0, matched.skullStandingSagittalChangeDeg, moderate.skullStandingSagittalChangeDeg];
for (const [index, variant] of variants.entries()) {
  variant.path = resolve(process.argv[index + 2] ?? join(artifacts, variant.folder));
  const data = await file(variant.path, 'replay-data.js');
  const script = data.toString('utf8').trim();
  const prefix = 'window.CT_REPLAY = ';
  if (!script.startsWith(prefix) || !script.endsWith(';')) throw Error('Unsupported viewer package');
  const replay = JSON.parse(script.slice(prefix.length, -1));
  if (replay.frames[0].t !== 0 || !Number.isFinite(replay.floorY)) throw Error('Invalid starting pose');
  variant.sourceCommit = replay.sourceCommit;
  variant.replaySha256 = sha256(data);
  variant.meshes = replay.meshes;
  variant.matrices = replay.frames[0].matrices;
  variant.floorY = replay.floorY;
  variant.metrics = metrics[index];
  variant.angle = angles[index];
}
const baseline = variants[0];
const chunks = (await readdir(baseline.path)).filter(name => /^ct-geometry-\d+\.js$/.test(name)).sort();
if (!chunks.length) throw Error('Missing original geometry');
const geometryChunks = [];
for (const name of chunks) {
  const hashes = await Promise.all(variants.map(async variant => sha256(await file(variant.path, name))));
  if (new Set(hashes).size !== 1) throw Error(`Original viewer geometry differs: ${name}`);
  geometryChunks.push({name, sha256: hashes[0]});
}
if (variants.some(variant => JSON.stringify(variant.meshes) !== JSON.stringify(baseline.meshes) ||
    variant.floorY !== baseline.floorY || variant.matrices.length !== variant.meshes.length)) {
  throw Error('Mesh layout or floor changes between packages');
}
const load = createRequire(import.meta.url);
const {chromium} = load(process.env.CODEX_PRIMARY_RUNTIME_NODE_MODULES
  ? join(process.env.CODEX_PRIMARY_RUNTIME_NODE_MODULES, 'playwright') : 'playwright');
const html = `<!doctype html><meta charset="utf-8"><html lang="ru"><title>MVP-12 · Стойка</title>
<style>
* {box-sizing:border-box} body {margin:0;background:#10171e;color:#edf0f3;font:16px system-ui,sans-serif}
main {padding:20px;width:max-content} h1 {font-size:27px;margin:0 0 4px} p {margin:0}
.subtitle {color:#b6c3ce;margin-bottom:12px} #columns {display:flex;gap:12px}
article {width:378px;background:#1a222b;border-radius:7px;overflow:hidden}
header, footer {padding:10px 12px} h2 {font-size:19px;margin:0 0 2px}
header p, footer p {font-size:14px;color:#d0d6df} article[data-id="matched"] header p {color:#f5c283}
figure {position:relative;margin:0;height:510px} canvas,svg {display:block;position:absolute;inset:0}
footer {line-height:1.55}.legend {font-size:14px;color:#bac4ce;margin-top:12px}
.contacts {color:#f5c283} .skull {color:#ffc579} .shoulders {color:#77c7f1} .hips {color:#91dea8}
</style><main><h1>MVP-12 · Стойка на КТ-риге</h1>
<p class="subtitle">Кадр 0 · строго сбоку · одинаковая ортографическая камера и масштаб</p>
<div id="columns"></div><p class="legend"><span class="hips">● Центр таза</span> · <span class="shoulders">● Центр плеч</span> · <span class="skull">● Центр поверхности черепа</span> · пунктир — вертикаль через центр таза</p></main>
<script src="/three-offline.js"></script><script>window.CT_REPLAY = {geometry: []};</script>
${chunks.map(name => `<script src="/${name}"></script>`).join('\n')}`;
const assets = new Set(['three-offline.js', ...chunks]);
const server = createServer((request, response) => {
  const name = request.url.slice(1);
  if (!name) {
    response.writeHead(200, {'Content-Type': 'text/html;charset=utf-8'}).end(html);
  } else if (assets.has(name)) {
    response.writeHead(200, {'Content-Type': 'application/javascript'});
    createReadStream(join(baseline.path, name)).pipe(response);
  } else {
    response.writeHead(404).end();
  }
});
server.listen(0, '127.0.0.1');
await once(server, 'listening');
let browser;
try {
  browser = await chromium.launch({executablePath: process.env.CHROMIUM_PATH ?? '/usr/bin/chromium', args: [
    '--no-sandbox', '--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader',
  ]});
  const page = await browser.newPage({viewport: {width: 1220, height: 800}});
  await page.goto(`http://127.0.0.1:${server.address().port}/`, {timeout: 60000});
  const camera = await page.evaluate(variants => {
    const THREE = window.THREE;
    const sources = new Map(window.CT_REPLAY.geometry.map(mesh => [mesh.id, mesh]));
    const decode = value => Uint8Array.fromBase64(value).buffer;
    const original = new Map();
    const buffers = new Map();
    for (const mesh of variants[0].meshes) {
      const key = `${mesh.geometry}|${mesh.mirrorZ}`;
      if (buffers.has(key)) continue;
      const source = sources.get(mesh.geometry);
      if (!original.has(mesh.geometry)) original.set(mesh.geometry, new Float32Array(decode(source.positionsF32LE)));
      const points = original.get(mesh.geometry);
      if (points.length !== source.positionCount * 3) throw Error(`Invalid positions: ${source.id}`);
      const vertices = mesh.mirrorZ ? new Float32Array(points.length) : points;
      if (mesh.mirrorZ) {
        if (source.indicesLE) throw Error(`Unexpected indexed reflection: ${source.id}`);
        for (let i = 0; i < points.length; i += 9) {
          for (let corner = 0; corner < 3; corner++) {
            const from = i + ((3 - corner) % 3) * 3;
            const to = i + corner * 3;
            vertices[to] = points[from];
            vertices[to + 1] = points[from + 1];
            vertices[to + 2] = -points[from + 2];
          }
        }
      }
      const geometry = new THREE.BufferGeometry().setAttribute('position', new THREE.BufferAttribute(vertices, 3));
      if (source.indicesLE) {
        const IndexArray = source.indexBits === 16 ? Uint16Array : Uint32Array;
        geometry.setIndex(new THREE.BufferAttribute(new IndexArray(decode(source.indicesLE)), 1));
      }
      geometry.computeVertexNormals();
      geometry.computeBoundingBox();
      buffers.set(key, geometry);
    }
    const width = 378, height = 510;
    const materials = new Map(Object.entries({pelvis: 0xc3b9df, thorax: 0xb9acd5, spine: 0xc9bbdf, skull: 0xd4c4e6,
      lower: 0xc9c3d6, femur: 0xc9c3d6, shoulder: 0xb1b5d3, arm: 0xaabbd5, foot: 0xaabbd5, hand: 0xaabbd5})
      .map(([group, color]) => [group, new THREE.MeshStandardMaterial({color, roughness: .8, side: THREE.DoubleSide})]));
    const objects = variants[0].meshes.map(mesh => {
      const object = new THREE.Mesh(buffers.get(`${mesh.geometry}|${mesh.mirrorZ}`), materials.get(mesh.group) ?? materials.get('lower'));
      object.matrixAutoUpdate = false;
      return object;
    });
    const bbox = new THREE.Box3();
    const model = new THREE.Matrix4();
    for (const variant of variants) {
      for (const [index, object] of objects.entries()) {
        bbox.union(object.geometry.boundingBox.clone().applyMatrix4(model.fromArray(variant.matrices[index])));
      }
    }
    const center = bbox.getCenter(new THREE.Vector3());
    const halfHeight = (bbox.max.y - bbox.min.y) * .55;
    const halfWidth = halfHeight * width / height;
    const camera = new THREE.OrthographicCamera(-halfWidth, halfWidth, halfHeight, -halfHeight, .01, 7);
    camera.position.copy(center).add(new THREE.Vector3(0, 0, 3));
    camera.lookAt(center);
    camera.updateMatrixWorld();
    const scene = new THREE.Scene();
    scene.background = new THREE.Color(0x26323d);
    const key = new THREE.DirectionalLight(0xffffff, 1.45);
    key.position.set(1, 1.4, 2);
    scene.add(new THREE.HemisphereLight(0xffffff, 0x7d7d7d, 1.65), key, ...objects);
    const renderer = new THREE.WebGLRenderer({antialias: true, preserveDrawingBuffer: true});
    renderer.setSize(width, height);
    const xml = 'http://www.w3.org/2000/svg';
    const format = (value, digits) => value.toLocaleString('ru-RU', {minimumFractionDigits: digits, maximumFractionDigits: digits});
    const point = array => {
      const projected = new THREE.Vector3().fromArray(array).multiplyScalar(.001).project(camera);
      return [(projected.x / 2 + .5) * width, (.5 - projected.y / 2) * height];
    };
    for (const variant of variants) {
      objects.forEach((object, index) => {
        object.matrix.fromArray(variant.matrices[index]);
        object.matrixWorldNeedsUpdate = true;
      });
      renderer.render(scene, camera);
      const article = document.createElement('article');
      article.dataset.id = variant.id;
      const {hipMidMm, shoulderMidMm, skullSurfaceCenterMm, shoulderFromHipForwardMm, skullFromShoulderForwardMm} = variant.metrics;
      article.innerHTML = `<header><h2>${variant.label}</h2><p>${variant.note}</p></header>` +
        `<figure></figure><footer><p>Плечи впереди таза · ${format(shoulderFromHipForwardMm, 1)} мм</p>` +
        `<p>Череп впереди плеч · ${format(skullFromShoulderForwardMm, 1)} мм</p>` +
        `<p>Изменение наклона черепа · ${format(variant.angle, 2)}°</p>` +
        (variant.contacts ? `<p class="contacts">${variant.contacts}</p>` : '') + '</footer>';
      const figure = article.querySelector('figure');
      const canvas = document.createElement('canvas');
      canvas.width = width;
      canvas.height = height;
      canvas.getContext('2d').drawImage(renderer.domElement, 0, 0);
      figure.append(canvas);
      const svg = document.createElementNS(xml, 'svg');
      const add = (name, attrs) => {
        const element = document.createElementNS(xml, name);
        for (const [key, value] of Object.entries(attrs)) element.setAttribute(key, value);
        svg.append(element);
      };
      svg.setAttribute('viewBox', `0 0 ${width} ${height}`);
      const [hipX] = point(hipMidMm);
      const [, floorY] = point([0, variant.floorY * 1000, 0]);
      add('line', {x1: 30, x2: width - 30, y1: floorY, y2: floorY, stroke: '#627786'});
      add('line', {x1: hipX, x2: hipX, y1: 12, y2: floorY, stroke: '#d8e4ed', 'stroke-dasharray': '5 5', opacity: .8});
      for (const [landmark, color] of [[hipMidMm, '#91dea8'], [shoulderMidMm, '#77c7f1'], [skullSurfaceCenterMm, '#ffc579']]) {
        const [cx, cy] = point(landmark);
        add('circle', {cx, cy, r: 5.2, fill: color, stroke: '#171f28', 'stroke-width': 1.5});
      }
      figure.append(svg);
      document.querySelector('#columns').append(article);
    }
    renderer.dispose();
    return {position: camera.position.toArray(), center: center.toArray(), projection: 'orthographic', verticalMeters: 2 * halfHeight,
      horizontalMeters: 2 * halfWidth, renderedMeshCount: objects.length};
  }, variants);
  const image = join(output, 'mvp12-standing-comparison.png');
  await page.locator('main').screenshot({path: image});
  await writeFile(join(output, 'mvp12-standing-render.json'), JSON.stringify({
    frameIndex: 0, originalGeometry: true, geometryChunks, camera, imageSha256: sha256(await readFile(image)),
    variants: variants.map(({id, path, sourceCommit, replaySha256}) => ({id, path, sourceCommit, replaySha256})),
  }, null, 2) + '\n');
} finally {
  await browser?.close();
  server.close();
}
