import assert from 'node:assert/strict';
import {spawn} from 'node:child_process';
import {once} from 'node:events';
import {mkdir} from 'node:fs/promises';
import {createRequire} from 'node:module';
import {join} from 'node:path';

const [url, output] = process.argv.slice(2);
assert(url && output, 'Pass the running phone player URL and the output directory');
await mkdir(output, {recursive: true});

const runtimeModules = process.env.CODEX_PRIMARY_RUNTIME_NODE_MODULES;
const {chromium} = runtimeModules ? createRequire(import.meta.url)(join(runtimeModules, 'playwright')) : await import('playwright');
const browser = await chromium.launch({executablePath: runtimeModules ? '/usr/bin/chromium' : undefined,
  args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--no-sandbox']});
const sizes = {width: 540, height: 720};
const fps = 24;
const views = [['side', 'Сбоку'], ['front', 'Спереди'], ['oblique', 'Три четверти']];
const captures = [];

async function open() {
  const page = await browser.newPage({viewport: sizes, deviceScaleFactor: 1});
  const origin = new URL(url).origin;
  await page.route('**/*', route => new URL(route.request().url()).origin === origin ? route.continue() : route.abort());
  await page.goto(url, {waitUntil: 'load', timeout: 90000});
  await page.waitForFunction(() => window.getCtReplayState, null, {timeout: 30000});
  await page.addStyleTag({content: `
    html,body { margin:0; overflow:hidden; background:#0d1626; }
    main { padding:0; }
    #viewport { position:fixed; inset:0; width:100vw; height:100vh; border:0; border-radius:0; }
    header, aside, footer, .transport, .timeline { visibility:hidden; }
    #phase { top:70px; left:26px; background:transparent; border:0; padding:0; font-size:17px; color:#b6c4df; }
    #video-title { position:fixed; top:27px; left:26px; z-index:2; font-size:27px; font-weight:650; color:#edf1fb; }
  `});
  await page.evaluate(() => {
    const title = document.createElement('div');
    title.id = 'video-title';
    document.body.append(title);
    const origin = 10000;
    let callback;
    Object.defineProperty(performance, 'now', {configurable: true, value: () => origin});
    window.requestAnimationFrame = next => { callback = next; return 100; };
    window.setClipView = (side, label) => {
      const byId = id => document.getElementById(id);
      byId('standing').click();
      document.querySelector(`[data-view="${side}"]`).click();
      title.textContent = `Приседание · ${label}`;
      byId('play').click();
    };
    window.setClipTime = t => {
      if (getCtReplayState().playing) callback(origin + t * 1000);
      const {playbackTime, index, frameCount, meshCount} = getCtReplayState();
      return {playbackTime, index, frameCount, meshCount};
    };
  });
  return page;
}

async function encode(page, side, label) {
  await page.evaluate(([key, title]) => window.setClipView(key, title), [side, label]);
  const filename = `squat-r5-${side}.mp4`;
  const encoder = spawn('ffmpeg', ['-hide_banner', '-loglevel', 'error', '-y', '-f', 'image2pipe',
    '-framerate', String(fps), '-i', 'pipe:0', '-vf', 'scale=in_range=full:out_range=limited,format=yuv420p',
    '-c:v', 'libx264', '-preset', 'fast', '-crf', '20', '-profile:v', 'main', '-level', '3.1', '-color_range', 'tv',
    '-movflags', '+faststart', join(output, filename)],
  {stdio: ['pipe', 'ignore', 'inherit']});
  const closed = once(encoder, 'close');
  let state;
  try {
    const frames = Math.round(5.5 * fps);
    for (let frame = 0; frame < frames; frame++) {
      // Half a second of stillness before and after the original 4.5-second cycle.
      const time = Math.max(0, Math.min(4.5, frame / fps - 0.5));
      state = await page.evaluate(t => window.setClipTime(t), time);
      const screenshot = await page.screenshot({type: 'jpeg', quality: 92});
      await new Promise((resolve, reject) => encoder.stdin.write(screenshot, error => error ? reject(error) : resolve()));
    }
  } finally { encoder.stdin.end(); }
  const [code] = await closed;
  assert.equal(code, 0, `FFmpeg failed for ${side}`);
  assert.deepEqual(state, {playbackTime: 4.5, index: 336, frameCount: 337, meshCount: 160});
  return {filename, durationSec: 5.5, fps, ...sizes, finalFrame: state.index};
}

try {
  const page = await open();
  for (const [view, label] of views) {
    captures.push(await encode(page, view, label));
    process.stderr.write(`Rendered ${view}\n`);
  }
  console.log(JSON.stringify(captures, null, 2));
} finally { await browser.close(); }
