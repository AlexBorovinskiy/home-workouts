import assert from 'node:assert/strict';
import {readFile, writeFile} from 'node:fs/promises';
import {join} from 'node:path';
import {pathToFileURL} from 'node:url';

const [folder, reportPath] = process.argv.slice(2);
assert(folder && reportPath, 'Pass the viewer output directory and pinned planted-leg.json path');
const playwright = process.env.CT_PLAYWRIGHT_MODULE;
const {chromium} = await import(playwright ? pathToFileURL(playwright) : 'playwright');
const source = JSON.parse(await readFile(reportPath, 'utf8'));
const model = join(folder, 'ct-linked-ankle-replay.html');
const url = 'http://127.0.0.1/linked-replay.html';
const browser = await chromium.launch({
  executablePath:process.env.CT_CHROMIUM_PATH,
  args:['--no-sandbox', '--use-gl=angle', '--use-angle=swiftshader',
    '--enable-unsafe-swiftshader', '--disable-dev-shm-usage'],
});
const results = {};
try {
  const page = await browser.newPage({viewport:{width:1100, height:885}});
  const errors = [], external = [];
  page.on('pageerror', error => errors.push(error.message));
  page.on('console', message => { if (message.type() === 'error') errors.push(message.text()); });
  await page.route('**/*', route => {
    const requested = route.request().url();
    if (requested === url) return route.fulfill({path:model, contentType:'text/html'});
    if (requested !== new URL('favicon.ico', url).href) external.push(requested);
    return route.fulfill({status:204});
  });
  await page.goto(url);
  await page.waitForFunction(() => window.__ctLinkedAnkleReplay, null, {timeout:20000});
  const state = () => page.evaluate(() => window.__ctLinkedAnkleReplay.state());
  const select = page.locator('#side');
  const slider = page.locator('#seek');
  const play = page.locator('#play');
  const seek = i => slider.evaluate((input, value) => {
    input.value = value;
    input.dispatchEvent(new Event('input'));
  }, i);

  for (const [side, suffix] of [['r', 'RIGHT'], ['l', 'LEFT']]) {
    const row = source.sides[side];
    const meshNames = ['TIBIA', 'FIBULA', 'TALUS', 'CALCANEUS'].map(name => name + '_' + suffix + '.stl');
    const indices = meshNames.map(file => row.meshKeys.findIndex(key => JSON.parse(key)[4] === file));
    const poses = row.track.frames.map(frame => indices.map(index => frame.matrices[index]));
    const talusDrift = Math.max(...poses.flatMap(pose =>
      pose[2].map((value, i) => Math.abs(value - poses[0][2][i]))));
    assert(talusDrift < 1e-14);
    assert(poses.every(pose => pose[3].every((value, i) => value === poses[0][3][i])));
    assert(poses.some(pose => Math.abs(pose[0][1] - poses[0][0][1]) > .01));
    assert.deepEqual(poses.at(-1), poses[0]);
    await select.selectOption(side);
    assert.equal((await state()).frameIndex, 0);
    assert.deepEqual((await state()).meshes, meshNames);
    assert.equal(await slider.getAttribute('max'), '64');
    const phases = {};
    for (const [name, offset, action] of [
      ['standing', 0, () => seek(0)],
      ['half', .5, () => page.locator('[data-offset="0.5"]').click()],
      ['one', 1, () => page.locator('[data-offset="1"]').click()],
      ['return', 0, () => seek(64)],
    ]) {
      await action();
      const current = await state();
      const expectedAngle = row.standingAnkleDeg + offset;
      assert.deepEqual(current.matrices, poses[current.frameIndex]);
      assert.equal(row.track.frames[current.frameIndex].angleDeg, expectedAngle);
      phases[name] = {index:current.frameIndex, angleDeg:expectedAngle};
      if (name === 'standing' || name === 'one') {
        await page.locator('[data-view="side"]').click();
        await page.screenshot({path:join(folder, 'replay-' + side + '-' + name + '-side.png')});
      }
    }
    const contact = side === 'r' ? 'пятка, первая плюсневая, пятая плюсневая' : 'пятка, пятая плюсневая';
    assert.equal(await page.locator('#contact').textContent(), contact);
    await page.locator('#reset').click();
    assert.deepEqual((await state()).matrices, poses[0]);
    await play.click();
    await page.waitForFunction(() => window.__ctLinkedAnkleReplay.state().frameIndex > 1);
    await play.click();
    const held = await state();
    assert.equal(held.playing, false);
    assert.deepEqual(held.matrices, poses[held.frameIndex]);
    await play.click();
    await page.waitForFunction(() => {
      const current = window.__ctLinkedAnkleReplay.state();
      return current.frameIndex === 64 && !current.playing;
    }, null, {timeout:18000});
    assert.deepEqual((await state()).matrices, poses[0]);

    const cameras = [];
    for (const view of ['front', 'side', 'oblique', 'ankle']) {
      const button = page.locator('[data-view="' + view + '"]');
      await button.click();
      assert.equal(await button.getAttribute('aria-pressed'), 'true');
      const current = await state();
      assert.equal(current.view, view);
      cameras.push(current.camera);
    }
    assert.equal(new Set(cameras.map(JSON.stringify)).size, cameras.length);
    await page.screenshot({path:join(folder, 'replay-' + side + '-ankle-close-up.png')});
    const before = await state();
    const box = await page.locator('canvas').boundingBox();
    await page.mouse.move(box.x + box.width*.55, box.y + box.height*.52);
    await page.mouse.down();
    await page.mouse.move(box.x + box.width*.7, box.y + box.height*.6, {steps:4});
    await page.mouse.up();
    assert.equal((await state()).view, 'free');
    assert.notDeepEqual((await state()).camera, before.camera);
    results[side] = {nativeMeshes:meshNames, sampledFrames:poses.length, phases,
      maximumTalarCoefficientDifference:talusDrift, exactCalcaneus:true, closedPlayback:true};
  }
  await page.setViewportSize({width:390, height:805});
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth), false);
  assert.deepEqual(errors, []);
  assert.deepEqual(external, []);
  const report = {...results, views:['front', 'side', 'oblique', 'ankle', 'orbit'],
    checkedViewportWidths:[1100, 390], externalRequests:external.length, errors};
  await writeFile(join(folder, 'browser-check.json'), JSON.stringify(report, null, 2) + '\n');
  console.log('Verified both 65-frame replays, exact standing and return, four presets, free orbit and no external requests.');
} finally {
  await browser.close();
}
