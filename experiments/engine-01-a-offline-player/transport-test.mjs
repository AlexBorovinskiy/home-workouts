// Clock-only regression for #7928506829. No ZIP, geometry, pose calculation or FPS measurement.
import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {readFileSync} from 'node:fs';
import {compileFunction} from 'node:vm';
import {readProducer} from './knee.mjs';

const raw = execFileSync('git', ['--no-lazy-fetch', '--no-replace-objects', 'cat-file', 'blob',
  '643b9b0ca99fe01cfcf00577054637bb0aa9ea2f'], {cwd:import.meta.dirname, maxBuffer:3000000});
const rows = (await readProducer(raw)).map(({t}) => ({t}));
const times = rows.map(r => r.t), end = times.at(-1), bottom = times.indexOf(2);
assert.equal(times.length, 571);
assert.ok(bottom === 285 && times[bottom + 1] > 2.5 && end === 4.5);

// Execute the actual local handlers, including the seek's two clocks. Never
// compile producer data. Fail on missing or ambiguous source boundaries.
const player = readFileSync(new URL('./player.mjs', import.meta.url), 'utf8');
const sync = readFileSync(new URL('./sync.mjs', import.meta.url), 'utf8');
function section(source, begin, end) {
  const i = source.indexOf(begin), j = source.indexOf(end);
  assert.ok(i >= 0 && j > i && i === source.lastIndexOf(begin) && j === source.lastIndexOf(end), begin);
  return source.slice(i, j);
}

const make = compileFunction(`
  'use strict';
  let now = 0, pending, animation, pose, active, startTime, startedAt;
  let paired = true, busy = false, playing = false, transport = 0, speed = 1;
  const performance = {now: () => now};
  function requestAnimationFrame(cb) {
    if (pending) throw new Error('duplicate-raf');
    return pending = cb;
  }
  function cancelAnimationFrame(id) { if (id === pending) pending = null; }

  // UI and pose sinks. Rendering and real composeMatrixPose are covered in browser_test.py.
  const noop = () => {}, attr = noop, display = noop, draw = noop, resize = noop,
    graphX = noop, graphY = noop, describeSample = noop, describeMode = noop, seconds = noop;
  const slider = {style:{}, setAttribute:noop}, byId = () => slider;
  const sceneData = {frames:rows, playback:{end:rows.at(-1).t, seek:time => ({time})}};
  ${section(sync, 'function requireSync(', 'export async function createComparison(')}
  const comparison = {continuous, clear:noop, sample:noop,
    ${section(sync, 'keyTime(t) {', '    dispose() {')}
  };
  ${section(player, 'function seek(', 'function step(')}
  ${section(player, 'function chooseMode(', 'async function attachDonors(')}
  ${section(player, "byId('speed').onchange", 'for (const button of views)')}
  return {
    jump, togglePlay, chooseMode, rate: value => slider.onchange({target:{value}}),
    get playing() { return playing; }, get transport() { return transport; },
    get time() { return pose.time; },
    frame(ms) {
      now = ms;
      const cb = pending;
      pending = null;
      if (cb) cb(now);
      if (Boolean(pending) !== playing) throw new Error('raf-state');
    }
  };
`, ['rows','continuous']);

// Independent oracle. Walk forward through the public timestamps, using only
// start, callback number, cadence and rate to determine the expected instant.
function run(start, rate, hz, paired, continuous = false) {
  const app = make(rows, continuous), stepped = paired && !continuous;
  app.jump(start);
  app.chooseMode(paired);
  app.rate(rate);
  assert.equal(app.time, start);
  app.togglePlay();
  const origin = start === end ? 0 : start;
  let key = 0, callbacks = 0, wrong = 0;
  while (times[key + 1] <= origin) key++;
  assert.equal(app.transport, origin);
  const immediate = app.time === (stepped ? times[key] : origin);
  do {
    callbacks++;
    assert.ok(callbacks <= Math.ceil((end - origin) * hz / rate) + 1, 'runaway');
    app.frame(callbacks * 1000 / hz);
    const expected = Math.min(end, origin + callbacks * rate / hz);
    assert.ok(Math.abs(app.transport - expected) < 1e-12, 'transport');
    while (times[key + 1] <= expected) key++;
    if (stepped ? app.time !== times[key] : Math.abs(app.time - expected) > 1e-12) wrong++;
  } while (app.playing);
  assert.equal(app.time, end);
  return {callbacks, wrong, immediate};
}

const report = {keys:times.length, starts:0, callbacks:0, failingStarts:0, wrongCallbacks:0,
  restoredOnPlay:0, controls:0};
const profile = {mode:'continuous-paired', starts:0, callbacks:0};
for (const rate of [.25, 1, 2]) for (const hz of [30, 60, 120]) {
  for (let i = 1; i < times.length; i++) {
    const start = (times[i-1] + times[i])/2;
    const r = run(start, rate, hz, true);
    report.starts++;
    report.callbacks += r.callbacks;
    report.failingStarts += Number(r.wrong > 0);
    report.wrongCallbacks += r.wrong;
    report.restoredOnPlay += Number(r.immediate);
    const free = run(start, rate, hz, true, true);
    assert.ok(free.immediate && !free.wrong, 'profile-rounded-to-key');
    profile.starts++;
    profile.callbacks += free.callbacks;
  }
  for (const paired of [false,true]) {
    for (const t of paired ? [0,2,times[bottom + 1],end] : [0,2.25,end]) {
      const c = run(t,rate,hz,paired);
      assert.ok(!c.wrong && c.immediate, 'exact-or-solo');
      report.controls++;
    }
  }
}
console.log(JSON.stringify(report));
console.log(JSON.stringify(profile));
assert.equal(report.wrongCallbacks, 0, 'latest-reached-key');
assert.equal(report.restoredOnPlay, report.starts, 'immediate-play');

// Pause in the hold, resume at another speed, switch views and cross the next key.
const app = make(rows);
app.jump(2.25);
app.chooseMode(false);
app.togglePlay();
app.frame(50);
assert.equal(app.time, 2.3);
app.chooseMode(true);
assert.ok(!app.playing && app.time === 2.3);
app.togglePlay();
assert.ok(app.time === 2 && app.transport === 2.3);
app.frame(100);
app.togglePlay();
app.frame(1100);
assert.ok(!app.playing && app.time === 2 && Math.abs(app.transport - 2.35) < 1e-12);
app.rate(.25);
app.togglePlay();
app.frame(1700);
assert.ok(app.time === 2 && Math.abs(app.transport - 2.5) < 1e-12);
app.rate(2);
app.frame(1730);
assert.equal(app.time, 2);
app.frame(1740);
assert.equal(app.time, times[bottom + 1]);
app.chooseMode(false);
assert.ok(!app.playing && Math.abs(app.transport - 2.58) < 1e-12);
app.togglePlay();
app.frame(1750);
assert.ok(Math.abs(app.time - 2.6) < 1e-12);
console.log('Clock OK · solo/paired · hold · pause/resume · rate change · return');
