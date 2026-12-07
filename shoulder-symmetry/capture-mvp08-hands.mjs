import {createHash} from 'node:crypto';
import {readFile, readdir, writeFile} from 'node:fs/promises';
import {createRequire} from 'node:module';
import {dirname, join, resolve} from 'node:path';
import {fileURLToPath} from 'node:url';

const output = dirname(fileURLToPath(import.meta.url));
const artifacts = resolve(output, '../..');
const frameIndex = 168;
const variants = [
  {id: 'before', label: 'До · r5', folder: 'home-workouts-squat-mvp-r5'},
  {id: 'right', label: 'После · правая правка', folder: 'home-workouts-mvp-upper-candidate'},
  {id: 'mirrored', label: 'Зеркальная правка · обе стороны', folder: 'home-workouts-mvp08-mirrored'},
];
const views = [
  {id: 'front', label: 'Строго спереди', degrees: 0},
  {id: 'upper', label: 'Спереди и сверху · 28°', degrees: 28},
];
const digest = value => createHash('sha256').update(value).digest('hex');
const getAsset = (folder, filename) => readFile(join(folder, filename), 'utf8');
const loader = createRequire(import.meta.url);
const {chromium} = loader(process.env.CODEX_PRIMARY_RUNTIME_NODE_MODULES
  ? join(process.env.CODEX_PRIMARY_RUNTIME_NODE_MODULES, 'playwright') : 'playwright');

function unwrap(script, prefix, suffix) {
  const source = script.trim();
  if (!source.startsWith(prefix) || !source.endsWith(suffix)) throw Error('Unsupported viewer package');
  return source.slice(prefix.length, -suffix.length);
}

for (const [index, variant] of variants.entries()) {
  variant.path = resolve(process.argv[index + 2] ?? join(artifacts, variant.folder));
  const source = await getAsset(variant.path, 'replay-data.js');
  const replay = JSON.parse(unwrap(source, 'window.CT_REPLAY = ', ';'));
  const report = JSON.parse(await getAsset(variant.path, 'mvp-report.json'));
  const frame = replay.frames[frameIndex];
  if (report.bent.bottomIndex !== frameIndex || frame.t !== report.bent.bottomTime) {
    throw Error(`Frame ${frameIndex} is not the documented bottom pose in ${variant.path}`);
  }
  variant.sourceCommit = replay.sourceCommit;
  variant.replaySha256 = digest(source);
  variant.t = frame.t;
  variant.swivel = report.appendageMethod.rightArmSwivel ?? null;
  variant.meshes = replay.meshes.flatMap((mesh, i) => {
    const hand = mesh.group === 'hand';
    const forearm = mesh.group === 'arm' && /[LR]A2[RU]/.test(mesh.id);
    if (!hand && !forearm) return [];
    if (mesh.mirrorZ) throw Error(`Expected native left or right upper-limb geometry: ${mesh.id}`);
    const [, side, bone] = JSON.parse(mesh.id);
    const matrix = frame.matrices[i];
    if (matrix?.length !== 16 || !matrix.every(Number.isFinite)) throw Error(`Invalid matrix: ${mesh.id}`);
    return [{id: mesh.geometry, side, bone, hand, matrix}];
  });
  for (const side of ['left', 'right']) {
    if (variant.meshes.filter(mesh => mesh.side === side && mesh.hand).length !== 27 ||
        variant.meshes.filter(mesh => mesh.side === side && !mesh.hand).length !== 2) {
      throw Error(`Incomplete ${side} hand or forearm: ${variant.path}`);
    }
  }
}
if (variants[0].swivel || !variants[1].swivel || variants[1].swivel.mirrored || !variants[2].swivel?.mirrored) {
  throw Error('Expected baseline, right-only swivel, and mirrored bilateral swivel packages');
}
for (const [i, baseline] of variants[0].meshes.entries()) {
  const [, rightOnly, mirrored] = variants.map(variant => variant.meshes[i]);
  if ([rightOnly, mirrored].some(mesh => mesh.id !== baseline.id || mesh.side !== baseline.side)) {
    throw Error('Upper-limb mesh maps differ across variants');
  }
  const equal = (first, second) => first.matrix.every((value, j) => Math.abs(value - second.matrix[j]) < 1e-12);
  if (baseline.side === 'left' ? !equal(baseline, rightOnly) || equal(baseline, mirrored)
    : equal(baseline, rightOnly) || !equal(rightOnly, mirrored)) {
    throw Error(`Unexpected pose difference across variants: ${baseline.bone}`);
  }
}

const selected = new Set(variants[0].meshes.map(mesh => mesh.id));
const assets = [];
const geometry = [];
const chunks = (await readdir(variants[0].path)).filter(name => /^ct-geometry-\d+\.js$/.test(name)).sort();
if (!chunks.length) throw Error('No geometry chunks');
for (const name of chunks) {
  const files = await Promise.all(variants.map(variant => getAsset(variant.path, name)));
  const hashes = files.map(digest);
  if (new Set(hashes).size !== 1) throw Error(`Original viewer geometry differs across variants: ${name}`);
  assets.push({filename: name, sha256: hashes[0]});
  const chunk = JSON.parse('[' + unwrap(files[0], 'window.CT_REPLAY.geometry.push(', ');') + ']');
  for (const mesh of chunk) {
    if (!selected.has(mesh.id)) continue;
    const positions = Buffer.from(mesh.positionsF32LE, 'base64');
    if (positions.length !== 12 * mesh.positionCount || digest(positions) !== mesh.positionsSha256) {
      throw Error(`Bad geometry block: ${mesh.id}`);
    }
    geometry.push(mesh);
  }
}
if (geometry.length !== selected.size || new Set(geometry.map(mesh => mesh.id)).size !== selected.size) {
  throw Error('Missing or duplicated hand geometry');
}

const browser = await chromium.launch({
  executablePath: process.env.CHROMIUM_PATH ?? '/usr/bin/chromium',
  args: ['--no-sandbox', '--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'],
});
try {
  const page = await browser.newPage({viewport: {width: 1960, height: 860}, deviceScaleFactor: 1});
  await page.setContent(`<!doctype html><meta charset="utf-8"><html lang="ru"><title>MVP-08 — Кисти</title>
    <style>
      * { box-sizing: border-box }
      body { margin: 0; background: #121920; color: #e8ebee; font: 20px system-ui, sans-serif }
      main { padding: 28px 28px 24px; width: max-content }
      h1 { margin: 0 0 5px; font-size: 32px; font-weight: 650 }
      .subtitle { margin: 0 0 20px; color: #b7c2ce; font-size: 17px }
      h2 { margin: 12px 0 7px; color: #cbd4df; font-size: 19px; font-weight: 550 }
      .panels { display: grid; grid-template-columns: repeat(3, 620px); gap: 12px }
      .column { padding: 0 0 9px; font-size: 22px; font-weight: 600 }
      figure { position: relative; margin: 0; max-width: 620px }
      figure img { display: block; width: 620px; height: 226px; border-radius: 6px }
      .side, .thumb { position: absolute; transform: translateX(-50%); white-space: nowrap; }
      .side { top: 11px; font-size: 18px; font-weight: 640; color: #e0e9f2 }
      .thumb { font-size: 14px; color: #eadfc8; background: #1c252edb; padding: 2px 6px; border-radius: 4px }
      svg { position: absolute; inset: 0; pointer-events: none }
      .caption { margin: 16px 0 0; font-size: 15px; color: #a7b5c3 }
    </style><main><h1>MVP-08 · Обе кисти в нижней точке приседа</h1>
    <p class="subtitle">Кадр 168 · 2,000168 с · исходные сетки рига КТ/AAH · одинаковая камера в каждой строке</p>
    <div class="panels" id="columns"></div><div id="rows"></div>
    <p class="caption">R — анатомическая правая, L — анатомическая левая. На верхнем ракурсе отмечены дистальные фаланги больших пальцев.</p>
    </main>`);
  const threeBundle = await getAsset(variants[0].path, 'three-offline.js');
  await page.addScriptTag({content: threeBundle});
  const renderData = await page.evaluate(({variants, views, geometry}) => {
    const THREE = window.THREE;
    const width = 620, height = 226;
    const scene = new THREE.Scene();
    scene.background = new THREE.Color(0x26313b);
    const renderer = new THREE.WebGLRenderer({antialias: true, preserveDrawingBuffer: true});
    renderer.setPixelRatio(1);
    renderer.setSize(width, height);
    const soft = new THREE.HemisphereLight(0xffffff, 0x8c8c8c, 1.65);
    const key = new THREE.DirectionalLight(0xffffff, 1.2);
    key.position.set(1, 1.7, 0.6);
    const fill = new THREE.DirectionalLight(0xffffff, 0.9);
    fill.position.set(1, 0.9, -1.2);
    scene.add(soft, key, fill);
    const boneMaterial = new THREE.MeshStandardMaterial({color: 0xd9d7d2, roughness: 0.85, side: THREE.DoubleSide});
    const proximalMaterial = new THREE.MeshStandardMaterial({color: 0x959b9e, roughness: 0.85, side: THREE.DoubleSide});
    const decode = base64 => Uint8Array.from(atob(base64), char => char.charCodeAt(0)).buffer;
    const buffers = new Map(geometry.map(mesh => {
      const buffer = new THREE.BufferGeometry();
      buffer.setAttribute('position', new THREE.BufferAttribute(new Float32Array(decode(mesh.positionsF32LE)), 3));
      if (mesh.indicesLE) {
        const IndexArray = mesh.indexBits === 16 ? Uint16Array : Uint32Array;
        buffer.setIndex(new THREE.BufferAttribute(new IndexArray(decode(mesh.indicesLE)), 1));
      }
      buffer.computeVertexNormals();
      buffer.computeBoundingBox();
      return [mesh.id, buffer];
    }));
    const poses = variants.map(variant => ({...variant, objects: variant.meshes.map(mesh => {
      const object = new THREE.Mesh(buffers.get(mesh.id), mesh.hand ? boneMaterial : proximalMaterial);
      object.matrixAutoUpdate = false;
      object.matrix.fromArray(mesh.matrix);
      return {...mesh, object};
    })}));
    const svgNS = 'http://www.w3.org/2000/svg';
    function addElement(parent, tag, className, content) {
      const node = document.createElement(tag);
      if (className) node.className = className;
      if (content) node.textContent = content;
      parent.append(node);
      return node;
    }
    for (const {label} of variants) addElement(document.querySelector('#columns'), 'div', 'column', label);
    function worldBounds(meshes) {
      const bbox = new THREE.Box3();
      for (const {object, hand} of meshes) {
        if (hand) bbox.union(object.geometry.boundingBox.clone().applyMatrix4(object.matrix));
      }
      return bbox;
    }
    const allBounds = worldBounds(poses.flatMap(pose => pose.objects));
    const cameras = [];
    const hands = Object.fromEntries(poses.map(pose => {
      const angles = Object.fromEntries(['right', 'left'].map(side => {
        const boneCenter = suffix => {
          const {object} = pose.objects.find(mesh => mesh.side === side && mesh.bone.endsWith(suffix));
          return object.geometry.boundingBox.getCenter(new THREE.Vector3()).applyMatrix4(object.matrix);
        };
        const thumb = boneCenter('A6D1').sub(boneCenter('A5P1'));
        return [side, THREE.MathUtils.radToDeg(Math.atan2(-thumb.y, Math.abs(thumb.z)))];
      }));
      return [pose.id, angles];
    }));
    for (const view of views) {
      const radians = THREE.MathUtils.degToRad(view.degrees);
      const forward = new THREE.Vector3(Math.cos(radians), Math.sin(radians), 0);
      const up = new THREE.Vector3(-Math.sin(radians), Math.cos(radians), 0);
      const center = allBounds.getCenter(new THREE.Vector3());
      const minUp = new THREE.Vector3(allBounds.max.x, allBounds.min.y, 0).dot(up);
      const maxUp = new THREE.Vector3(allBounds.min.x, allBounds.max.y, 0).dot(up);
      center.addScaledVector(up, (minUp + maxUp) / 2 - center.dot(up));
      const halfWidth = Math.max((allBounds.max.z - allBounds.min.z) * 0.61, (maxUp - minUp) * 0.72 * width / height);
      const halfHeight = halfWidth * height / width;
      const camera = new THREE.OrthographicCamera(-halfWidth, halfWidth, halfHeight, -halfHeight, 0.01, 4);
      camera.position.copy(center).addScaledVector(forward, 1.5);
      camera.lookAt(center);
      camera.updateMatrixWorld();
      const row = addElement(document.querySelector('#rows'), 'section');
      row.id = view.id;
      addElement(row, 'h2', '', view.label);
      const panels = addElement(row, 'div', 'panels');
      function project(point) {
        const projected = point.clone().project(camera);
        return {x: (projected.x / 2 + 0.5) * width, y: (0.5 - projected.y / 2) * height};
      }
      for (const pose of poses) {
        const objects = pose.objects.map(mesh => mesh.object);
        scene.add(...objects);
        renderer.render(scene, camera);
        const figure = addElement(panels, 'figure');
        figure.id = `${view.id}-${pose.id}`;
        const image = addElement(figure, 'img');
        image.alt = `${pose.label}, ${view.label.toLowerCase()}`;
        image.src = renderer.domElement.toDataURL();
        for (const side of ['right', 'left']) {
          const meshes = pose.objects.filter(mesh => mesh.side === side);
          const handCenter = project(worldBounds(meshes).getCenter(new THREE.Vector3()));
          const label = addElement(figure, 'span', 'side', side === 'right' ? 'R' : 'L');
          const sideOffset = view.id === 'upper' ? (side === 'right' ? -49 : 49) : 0;
          label.style.left = `${handCenter.x + sideOffset}px`;
          if (view.id !== 'upper') continue;
          const thumb = meshes.find(mesh => /A6D1$/.test(mesh.bone)).object;
          const pin = project(thumb.geometry.boundingBox.getCenter(new THREE.Vector3()).applyMatrix4(thumb.matrix));
          const svg = document.createElementNS(svgNS, 'svg');
          svg.setAttribute('width', width);
          svg.setAttribute('height', height);
          const thumbLabel = addElement(figure, 'span', 'thumb', 'Большой палец');
          const textX = pin.x + (side === 'right' ? 45 : -45);
          const textY = Math.min(pin.y + 38, height - 23);
          thumbLabel.style.left = `${textX}px`;
          thumbLabel.style.top = `${textY}px`;
          const line = document.createElementNS(svgNS, 'line');
          for (const [key, value] of Object.entries({x1: pin.x, y1: pin.y, x2: textX, y2: textY + 1, stroke: '#e9d8b7'})) {
            line.setAttribute(key, value);
          }
          const dot = document.createElementNS(svgNS, 'circle');
          for (const [key, value] of Object.entries({cx: pin.x, cy: pin.y, r: 3, fill: '#e9d8b7'})) dot.setAttribute(key, value);
          svg.append(line, dot);
          figure.insertBefore(svg, thumbLabel);
        }
        scene.remove(...objects);
      }
      cameras.push({view: view.id, elevationDeg: view.degrees, target: center.toArray(), position: camera.position.toArray(),
        projection: 'orthographic', widthMeters: halfWidth * 2, heightMeters: halfHeight * 2});
    }
    renderer.dispose();
    return {cameras, thumbPitchInFrontProjectionDeg: hands};
  }, {variants, views, geometry});
  await page.locator('figure img').evaluateAll(images => Promise.all(images.map(image => image.decode())));
  await page.locator('main').screenshot({path: join(output, 'mvp08-hands-comparison.png')});
  for (const view of views) {
    for (const variant of variants) {
      const id = `${view.id}-${variant.id}`;
      await page.locator(`#${id}`).screenshot({path: join(output, `${id}.png`)});
    }
  }
  await writeFile(join(output, 'mvp08-hands-sources.json'), JSON.stringify({
    frameIndex, originalGeometry: true, geometryChunks: assets, threeBundleSha256: digest(threeBundle),
    ...renderData,
    thumbPitchDefinition: 'Angle below horizontal in the pure frontal projection, using the line joining the centers of the proximal and distal thumb phalanx mesh bounding boxes. This is a pose observation, not a joint angle.',
    geometry: geometry.map(({id, positionCount, positionsSha256}) => ({id, positionCount, positionsSha256})),
    variants: variants.map(({id, path, sourceCommit, replaySha256, t, swivel}) => ({
      id, path, sourceCommit, replaySha256, t, swivel,
    })),
  }, null, 2) + '\n');
} finally {
  await browser.close();
}
