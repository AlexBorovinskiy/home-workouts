import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {readFile} from 'node:fs/promises';
import {join} from 'node:path';

const [folder, screenshot] = process.argv.slice(2);
assert(folder, 'Pass the extracted axial registration results folder');
const {chromium} = process.env.CODEX_PRIMARY_RUNTIME_NODE_MODULES
  ? createRequire(import.meta.url)(join(process.env.CODEX_PRIMARY_RUNTIME_NODE_MODULES, 'playwright'))
  : await import('playwright');
const executablePath = process.env.CT_GALLERY_CHROMIUM_PATH ??
  (process.env.CODEX_PRIMARY_RUNTIME_NODE_MODULES ? '/usr/bin/chromium' : undefined);
const read = file => readFile(join(folder, file));
const report = JSON.parse(await read('axial-registration.json'));
const url = 'http://127.0.0.1/ct-axial-registration.html';
const browser = await chromium.launch({executablePath, args: ['--no-sandbox']});
const stageIds = ['donor', 'registered', 'standing'];
const viewIds = ['sagittal', 'posterior', 'oblique', 'l2l1', 'l5s1'];
const errors = [];
const external = [];
try {
  const page = await browser.newPage({viewport: {width: 390, height: 850}});
  page.on('pageerror', error => errors.push(error.message));
  await page.route('**/*', route => {
    if (route.request().url() === url) {
      return route.fulfill({path: join(folder, 'ct-axial-registration.html'), contentType: 'text/html'});
    }
    external.push(route.request().url());
    return route.fulfill({status: 404});
  });
  await page.goto(url);
  const stageSelector = page.locator('#stage');
  const viewSelector = page.locator('#view');
  const options = select => select.locator('option').evaluateAll(nodes => nodes.map(node => node.value));
  assert.deepEqual(await options(stageSelector), stageIds);
  assert.deepEqual(await options(viewSelector), viewIds);
  assert.equal(await page.locator('#legend').count(), Number(report.overlays === 'triangle-intersection-segments'));
  let measuredPairs = 0;
  let checkedImages = 0;
  for (const stage of stageIds) {
    await stageSelector.selectOption(stage);
    const pairs = report.stages[stage].pairs;
    const hits = pairs.filter(row => row.hit);
    const clear = pairs.filter(row => !row.hit);
    const reported = await page.locator('#crossings li').evaluateAll(nodes => nodes.map(node => ({
      pair: node.dataset.pair,
      triangleHits: node.querySelector('strong')?.textContent ?? null,
    })));
    assert.deepEqual(reported, hits.map(({pair, triangleHits}) => ({
      pair,
      triangleHits: triangleHits == null ? null : String(triangleHits),
    })));
    assert.equal(await page.locator('#count').textContent(), 'Пересекающиеся пары · ' + hits.length + ' из ' + pairs.length);
    assert.equal(await page.locator('#other-pairs').isVisible(), Boolean(clear.length));
    assert.equal(await page.locator('#flags').isVisible(), pairs.some(row =>
      row.directionDisagrees || row.truncated || row.coplanarOrDegenerate));
    measuredPairs += pairs.length;
    for (const view of viewIds) {
      await viewSelector.selectOption(view);
      const expected = 'data:image/jpeg;base64,' + (await read('registration-' + stage + '-' + view + '.jpg')).toString('base64');
      assert.equal(await page.locator('#image').getAttribute('src'), expected);
      const decoded = await page.locator('#image').evaluate(async image => {
        await image.decode();
        return image.naturalWidth > 0 && image.naturalHeight > 0;
      });
      assert(decoded, 'The CT capture did not decode at ' + stage + '/' + view);
      checkedImages++;
    }
  }
  const fits = () => page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth);
  assert(await fits(), 'Mobile view overflow at 390 px');
  if (screenshot) await page.screenshot({path: screenshot, fullPage: true});
  await page.setViewportSize({width: 1100, height: 850});
  assert(await fits(), 'Desktop view overflow at 1100 px');
  assert.deepEqual(errors, [], 'Browser errors');
  assert.deepEqual(external, [], 'External requests');
  console.log(JSON.stringify({checkedImages, measuredPairs, viewportWidths: [390, 1100], externalRequests: external.length}));
} finally {
  await browser.close();
}
