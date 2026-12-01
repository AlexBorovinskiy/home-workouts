import {chromium} from 'playwright';
import fs from 'node:fs/promises';
import path from 'node:path';
import {visualSquatPlaybackPrefix, referencePlaybackViews, visualSquatComparisonFiles} from './ct-reference-playback.mjs';

const dir = path.resolve(process.argv[2] || 'qa-results/demo/visual-squat');
const report = JSON.parse(await fs.readFile(path.join(dir, 'visual-squat.json'), 'utf8'));
const {frames} = report;
if (!report.complete || !Array.isArray(frames) ||
    !Number.isFinite(report.maxHipTurnDegPerFrame) || report.maxHipTurnDegPerFrame > 10) {
  throw new Error('The rendered CT cycle is incomplete or contains an abrupt femur turn.');
}
const html = 'visual-squat.html';
const imageFiles = frames.flatMap((_, i) => referencePlaybackViews.map(({name}) =>
  visualSquatPlaybackPrefix(i) + '-' + name + '.jpg'));
const comparisonFiles = visualSquatComparisonFiles(report.comparison ?? []);
await Promise.all([...imageFiles,...comparisonFiles].map(async name => {
  if ((await fs.stat(path.join(dir, name))).size < 1000) throw new Error('Invalid frame ' + name);
}));
const visibleFiles = new Set([html, ...imageFiles, ...comparisonFiles]);
const browser = await chromium.launch();
try {
  const page = await browser.newPage({viewport: {width: 1100, height: 900}});
  const url = 'http://visual-squat.local/';
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  await page.route(url + '**', route => {
    const name = new URL(route.request().url()).pathname.slice(1) || html;
    return visibleFiles.has(name) ? route.fulfill({path: path.join(dir, name)}) : route.fulfill({status: 404});
  });
  await page.goto(url);
  const toggle = page.locator('#toggle');
  await toggle.click();
  await page.waitForFunction(() => Number(document.querySelector('#seek').value) > 0);
  await toggle.click();
  const bottom = frames.findIndex(frame => frame.phase === 'bottom');
  await page.locator('#seek').evaluate((slider, index) => {
    slider.value = String(index);
    slider.dispatchEvent(new Event('input'));
  }, bottom);
  for (const {name} of referencePlaybackViews) {
    await page.locator('#view').selectOption(name);
    await page.waitForFunction(suffix => {
      const image = document.querySelector('#frame');
      return image.src.endsWith(suffix) && image.complete && image.naturalWidth > 0;
    }, `-${name}.jpg`);
  }
  if (comparisonFiles.length) {
    await page.locator('#comparison summary').click();
    await page.locator('#compare-phase').selectOption('bottom');
    await page.locator('#compare-region').selectOption('ankle-l');
    await page.waitForFunction(() => ['before','after'].every(version => {
      const image = document.getElementById('compare-' + version);
      return image.src.endsWith(version + '-bottom-ankle-l.jpg') && image.complete && image.naturalWidth > 0;
    }));
  }
  await page.setViewportSize({width: 390, height: 844});
  if (!await page.locator('#repeat').isVisible() || errors.length) throw new Error('Visual player errors ' + errors.join(', '));
  await page.screenshot({path: path.join(dir, 'visual-squat-mobile.png')});
  await fs.writeFile(path.join(dir, 'browser-check.json'), JSON.stringify({
    frameCount: frames.length,
    renderedImages: imageFiles.length,
    views: referencePlaybackViews.map(({name}) => name),
    comparisonImages: comparisonFiles.length,
    checked: ['play', 'pause', 'seek', 'view selection', 'phone viewport',
      ...(comparisonFiles.length ? ['matched comparison views'] : [])],
    browser: 'Chromium'
  }, null, 2));
} finally {
  await browser.close();
}
