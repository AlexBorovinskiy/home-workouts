import assert from 'node:assert/strict';
import {mkdir} from 'node:fs/promises';
import {createRequire} from 'node:module';
import {join, resolve} from 'node:path';
import {pathToFileURL} from 'node:url';

const [folder, captures] = process.argv.slice(2);
assert(folder, 'Pass the extracted offline replay folder');
if (captures) await mkdir(captures, {recursive: true});
const runtimeModules = process.env.CODEX_PRIMARY_RUNTIME_NODE_MODULES;
const {chromium} = runtimeModules
  ? createRequire(import.meta.url)(join(runtimeModules, 'playwright'))
  : await import('playwright');
const executablePath = process.env.CT_REPLAY_CHROMIUM_PATH ?? (runtimeModules ? '/usr/bin/chromium' : undefined);
const browser = await chromium.launch({executablePath, args: ['--use-gl=angle', '--use-angle=swiftshader',
  '--enable-unsafe-swiftshader', '--no-sandbox']});
const fileUrl = pathToFileURL(resolve(folder, 'index.html')).href;
const loopback = 'http://127.0.0.1:8009/';
const localFiles = new Map([
  ['index.html', 'text/html; charset=utf-8'],
  ['viewer.js', 'text/javascript'],
  ['three-offline.js', 'text/javascript'],
  ['replay-data.js', 'text/javascript'],
].map(([file, contentType]) => [loopback + file, {path: join(folder, file), contentType}]));
const errors = [], external = [];
let transport = 'file';

async function open(viewport) {
  const page = await browser.newPage({viewport});
  page.on('pageerror', error => errors.push(error.message));
  await page.route(/^https?:\/\//i, route => {
    const url = route.request().url();
    if (transport === 'intercepted-loopback' && localFiles.has(url)) return route.fulfill(localFiles.get(url));
    external.push(url);
    return route.abort();
  });
  if (transport === 'file') {
    try { await page.goto(fileUrl, {waitUntil: 'load'}); }
    catch (error) {
      if (!error.message.includes('ERR_BLOCKED_BY_ADMINISTRATOR')) throw error;
      transport = 'intercepted-loopback';
      await page.close();
      return open(viewport);
    }
  }
  if (transport === 'intercepted-loopback') await page.goto(loopback + 'index.html', {waitUntil: 'load'});
  if (await page.locator('#error').isVisible()) throw Error(await page.locator('#error').textContent());
  await page.waitForFunction(() => window.getCtReplayState, null, {timeout: 20000});
  return page;
}

const state = page => page.evaluate(() => getCtReplayState());
const phase = page => page.locator('#phase').textContent();
const fits = page => page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth);
const view = (page, id) => page.locator(`[data-view="${id}"]`);
const capture = async (page, name) => {
  if (captures) await page.screenshot({path: join(captures, name + '.jpg'), type: 'jpeg', quality: 90, fullPage: true});
};

try {
  const page = await open({width: 1220, height: 900});
  assert(await fits(page), 'Desktop viewport overflows');
  const input = await page.evaluate(() => {
    const data = CT_REPLAY;
    const f0 = data.frames[0];
    const end = data.frames.at(-1);
    return {duration: end.t - f0.t, meshCount: data.meshes.length,
      mirrorCount: data.meshes.filter(row => row.mirrorZ).length,
      geometryCount: data.geometry.length,
      phases: [...new Set(data.frames.map(frame => frame.phase))],
      bottomDepth: Math.max(...data.frames.map(frame => frame.pelvisDropMm)),
      closes: JSON.stringify(f0.matrices) === JSON.stringify(end.matrices),
    };
  });
  const first = await state(page);
  assert.equal(first.index, 0);
  assert.equal(await phase(page), 'Исходная стойка');
  assert.equal(first.meshCount, input.meshCount);
  assert.equal(first.mirrorCount, input.mirrorCount);
  assert(first.mirrorCount > 0 && first.triangles > 0 && first.drawCalls > 1, 'CT meshes are missing from the rendered scene');
  assert(input.closes, 'The track must return to the exact standing matrices');

  await view(page, 'front').click();
  const front = await state(page);
  assert.equal(front.activeView, 'front');
  assert.equal(await view(page, 'front').getAttribute('aria-pressed'), 'true');
  await capture(page, 'v5d-standing-front');
  await view(page, 'side').click();
  const side = await state(page);
  assert.notDeepEqual(side.camera, front.camera);
  assert.equal(side.activeView, 'side');
  assert.equal(await view(page, 'side').getAttribute('aria-pressed'), 'true');
  await capture(page, 'v5d-standing-side');

  await page.locator('#bottom').click();
  const bottom = await state(page);
  assert.equal(bottom.index, first.bottomIndex);
  assert.equal(await phase(page), 'Нижняя точка');
  assert.notDeepEqual(bottom.matrices, first.matrices);
  assert.match(await page.locator('#depth').textContent(), new RegExp('^' + Math.floor(input.bottomDepth)));
  const timing = await page.evaluate(() => {
    const data = CT_REPLAY;
    if (data.modelRevision !== 3) return null;
    const {bottomIndex} = getCtReplayState();
    const keyframe = data.frames[bottomIndex];
    const patella = data.meshes.map((mesh, index) => ({mesh, index})).filter(({mesh}) => mesh.geometry === 'patella');
    const button = document.getElementById('play');
    const standing = document.getElementById('standing');
    const originalRaf = window.requestAnimationFrame;
    let callback;
    const origin = 10000;
    Object.defineProperty(performance, 'now', {configurable: true, value: () => origin});
    window.requestAnimationFrame = next => { callback = next; return 100; };
    try {
      standing.click();
      button.click();
      const sample = t => {
        callback(origin + t * 1000);
        const {index, depthMm, matrices} = getCtReplayState();
        return {t, index, depthMm, exactBottom: JSON.stringify(matrices) === JSON.stringify(keyframe.matrices),
          patellaMatricesExact: patella.every(({index}) => JSON.stringify(matrices[index]) === JSON.stringify(keyframe.matrices[index]))};
      };
      return {patellaMeshes: patella.length, hold: [sample(2.25), sample(keyframe.holdUntil)], rise: sample(2.51)};
    } finally {
      if (getCtReplayState().playing) button.click();
      window.requestAnimationFrame = originalRaf;
      delete performance.now;
      document.getElementById('bottom').click();
    }
  });
  if (timing) {
    assert.equal(timing.patellaMeshes, 2);
    assert(await page.locator('#patella-row').isVisible());
    assert(timing.hold.every(sample => sample.index === bottom.index && sample.exactBottom && sample.patellaMatricesExact));
    assert.equal(timing.hold[1].t, 2.5);
    assert(Math.abs(timing.rise.depthMm - 445.4232451882473) < 1e-8);
    assert(!timing.rise.exactBottom, 'The pelvis and lower body did not begin ascent after the hold');
  }
  await capture(page, 'v5d-bottom-side');
  await view(page, 'oblique').click();
  await capture(page, 'v5d-bottom-oblique');
  const viewBeforeDrag = (await state(page)).camera;
  const canvas = await page.locator('#viewport canvas').boundingBox();
  const x = canvas.x + canvas.width / 2, y = canvas.y + canvas.height / 2;
  await page.mouse.move(x, y);
  await page.mouse.down();
  await page.mouse.move(x + 75, y + 28, {steps: 6});
  await page.mouse.up();
  const drag = await state(page);
  assert.notDeepEqual(drag.camera, viewBeforeDrag, 'Pointer drag did not orbit the camera');
  assert.equal(drag.activeView, null);
  if (await page.locator('#guide').isVisible()) {
    assert(drag.guideVisible, 'The trunk guide should start visible');
    await page.locator('#guide').uncheck();
    assert.equal((await state(page)).guideVisible, false);
    await page.locator('#guide').check();
    assert.equal((await state(page)).guideVisible, true);
  }

  const expectedIndex = first.frameCount - 1;
  await page.locator('#frame').evaluate((slider, value) => {
    slider.value = String(value - 1);
    slider.dispatchEvent(new Event('input'));
  }, expectedIndex);
  assert.equal((await state(page)).index, expectedIndex - 1);
  assert.equal(await phase(page), 'Подъём');
  await page.locator('#standing').click();
  await view(page, 'front').click();
  await page.locator('#play').click();
  assert((await state(page)).playing);
  await page.locator('#play').click();
  assert.equal((await state(page)).playing, false);
  await page.locator('#standing').click();
  await page.locator('#play').click();
  await page.waitForFunction(last => {
    const value = getCtReplayState();
    return value.index === last && !value.playing;
  }, expectedIndex, {timeout: Math.max(10000, Math.ceil(input.duration * 1000) + 6000)});
  assert.equal(await phase(page), 'Возврат в стойку');
  assert.deepEqual((await state(page)).matrices, first.matrices);
  await capture(page, 'v5d-return-front');
  await page.close();

  const mobile = await open({width: 390, height: 844});
  assert(await fits(mobile), 'Mobile viewport overflows');
  await mobile.locator('#bottom').click();
  await view(mobile, 'side').click();
  assert.equal(await phase(mobile), 'Нижняя точка');
  await capture(mobile, 'v5d-mobile');
  assert.deepEqual(errors, [], 'Browser errors');
  assert.deepEqual(external, [], 'The offline replay requested network resources');
  console.log(JSON.stringify({frames: first.frameCount, bottomIndex: bottom.index, peakDropMm: input.bottomDepth, timing,
    meshCount: input.meshCount, geometryCount: input.geometryCount, mirrorCount: input.mirrorCount,
    phaseLabels: input.phases, standingTriangles: first.triangles, exactReturn: true,
    viewportWidths: [1220, 390], transport, externalRequests: external.length}));
} finally {
  await browser.close();
}
