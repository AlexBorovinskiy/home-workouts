import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {join} from 'node:path';

const [url, type = 'chromium', screenshot, mediaBase = url] = process.argv.slice(2);
assert(url && ['chromium', 'webkit'].includes(type), 'Pass a phone preview URL and chromium or webkit');
const runtimeModules = process.env.CODEX_PRIMARY_RUNTIME_NODE_MODULES;
const drivers = runtimeModules ? createRequire(import.meta.url)(join(runtimeModules, 'playwright')) : await import('playwright');
const executablePath = type === 'chromium' && runtimeModules ? '/usr/bin/chromium' : undefined;
const options = type === 'chromium' ? {executablePath, args: ['--use-gl=angle', '--use-angle=swiftshader',
  '--enable-unsafe-swiftshader', '--no-sandbox']} : {};
const browser = await drivers[type].launch(options);
try {
  const context = await browser.newContext({...drivers.devices['iPhone 13'], deviceScaleFactor: 1, locale: 'ru-RU'});
  const page = await context.newPage();
  const errors = [], external = [], responses = [], consoleErrors = [];
  const origin = new URL(url).origin;
  page.on('pageerror', error => errors.push(error.message));
  page.on('response', response => responses.push([new URL(response.url()).pathname.split('/').at(-1),
    response.status(), response.headers()['content-type']]));
  page.on('console', message => {
    if (message.type() === 'error') consoleErrors.push(message.text());
  });
  await page.route('**/*', route => {
    if (new URL(route.request().url()).origin === origin) return route.continue();
    external.push(route.request().url());
    return route.abort();
  });
  await page.goto(url, {waitUntil: 'load', timeout: 90000});
  const cdnNotice = origin === 'https://rawcdn.githack.com' && (await page.title()).startsWith('External Content Notice');
  if (cdnNotice) {
    errors.length = 0;
    external.length = 0;
    consoleErrors.length = 0;
    await page.getByRole('button', {name: 'Open the page', exact: true}).tap();
  }
  try {
    await page.waitForFunction(() => window.getCtReplayState, null, {timeout: 10000});
  } catch {
    assert.fail(JSON.stringify({title: await page.title(), errors, external, responses, consoleErrors}));
  }
  const state = () => page.evaluate(() => getCtReplayState());
  const initial = await state();
  assert.equal(initial.meshCount, 160);
  assert.equal(initial.frameCount, 337);
  assert.equal(initial.index, 0);
  assert(initial.triangles < 150000, 'The low triangle count was not applied');
  assert(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth));
  await page.locator('[data-view="side"]').tap();
  const side = await state();
  assert.notDeepEqual(side.camera, initial.camera);
  await page.locator('#bottom').tap();
  const bottom = await state();
  assert.equal(bottom.index, 168);
  assert(bottom.depthMm > 446 && bottom.depthMm < 447);
  if (screenshot) await page.screenshot({path: screenshot, fullPage: true});
  await page.locator('#frame').evaluate((slider, frame) => {
    slider.value = String(frame);
    slider.dispatchEvent(new Event('input'));
  }, 84);
  assert.equal((await state()).index, 84);
  const canvas = await page.locator('canvas').boundingBox();
  assert(canvas);
  const before = (await state()).camera;
  await page.mouse.move(canvas.x + canvas.width / 2, canvas.y + canvas.height / 2);
  await page.mouse.down();
  await page.mouse.move(canvas.x + canvas.width * .68, canvas.y + canvas.height * .55, {steps: 4});
  await page.mouse.up();
  assert.notDeepEqual((await state()).camera, before);
  await page.locator('#standing').tap();
  await page.locator('#play').tap();
  await page.waitForFunction(() => {
    const pose = getCtReplayState();
    return pose.index === 336 && !pose.playing;
  }, null, {timeout: 25000});
  const end = await state();
  assert.deepEqual(end.matrices, initial.matrices);
  const timings = await page.evaluate(() => ({bottomTime: CT_REPLAY.frames[168].t,
    holdUntil: CT_REPLAY.frames[168].holdUntil, duration: CT_REPLAY.frames.at(-1).t}));
  assert.deepEqual(timings, {bottomTime: 2.000168, holdUntil: 2.5, duration: 4.5});
  const clipLinks = await page.locator('.phone-clips a').evaluateAll(links => links.map(link => link.href));
  assert.deepEqual(clipLinks, ['side', 'front', 'oblique'].map(view => new URL(`squat-r5-${view}.mp4`, mediaBase).href));
  assert.deepEqual(errors, []);
  assert.deepEqual(external, []);
  console.log(JSON.stringify({url, engine: type, profile: 'iPhone 13 viewport and touch',
    meshes: initial.meshCount, frames: initial.frameCount, triangles: initial.triangles,
    depthMm: bottom.depthMm, exactReturn: true, drag: true, scrub: true, videoLinks: clipLinks.length,
    externalRequests: external.length, cdnNotice, ...timings}, null, 2));
} finally { await browser.close(); }
