import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {once} from 'node:events';
import {createReadStream} from 'node:fs';
import {mkdir, readFile, realpath, stat} from 'node:fs/promises';
import {createServer} from 'node:http';
import {createRequire} from 'node:module';
import {extname, join, relative, resolve, sep} from 'node:path';
import {pathToFileURL} from 'node:url';

const SOURCE_COMMIT = 'cc7d6f65a1d58d902d168050c1b3f79180124bbf';
const SOURCE_SHA256 = '52d81a4d043f359e8cff160bc3247206e9ed98316db0f3cabd62f37a8bf6b88e';
const ARMS_SHA256 = '28d23555f83cf82c65ceabe62beba20717cd63c51e649816ad4520793a9ce7c2';
const BOTTOM = 168;
const SKULL_GROUP = 'CTSkull';
const AXIAL_GROUPS = {AAH: 60, CTNeck: 25, CTPelvis: 2, CTShoulder: 4, CTSkull: 2, CTThorax: 25};
const FOREFOOT = ['navicular', 'cuboid', 'medial_cuneiform', 'intermediate_cuneiform', 'lateral_cuneiform',
  ...Array.from({length: 5}, (_, i) => `metatarsal_${i + 1}`),
  ...Array.from({length: 5}, (_, i) => `phalange_foot_${i + 1}`)];
const LEG = ['femur', 'tibia', 'fibula', 'talus', 'calcaneus', 'patella', 'forefoot'];
const UPPER_BONE_KEYS = new Set(Object.keys(AXIAL_GROUPS));

function xyz(matrix, point) {
  return [0, 1, 2].map(axis => matrix[axis + 12] + point.reduce((sum, value, i) => sum + matrix[axis + 4 * i] * value, 0));
}

function inversePoint(matrix, point) {
  const [a, d, g, , b, e, h, , c, f, i, , tx, ty, tz] = matrix;
  const [x, y, z] = [point[0] - tx, point[1] - ty, point[2] - tz];
  const det = a * (e * i - f * h) - b * (d * i - f * g) + c * (d * h - e * g);
  assert(det > 1e-12, 'Expected a proper, invertible spatial transform');
  return [((e * i - f * h) * x + (c * h - b * i) * y + (b * f - c * e) * z) / det,
    ((f * g - d * i) * x + (a * i - c * g) * y + (c * d - a * f) * z) / det,
    ((d * h - e * g) * x + (b * g - a * h) * y + (a * e - b * d) * z) / det];
}

const distanceMm = (a, b) => 1000 * Math.hypot(...a.map((value, i) => value - b[i]));
const exactMatrix = (a, b) => a.length === b.length && a.every((value, i) => value === b[i]);

function legAnchorError(frames, replace = (pose, side, bone) => pose[`bones_${side}`][bone]) {
  let kneeMm = 0;
  let hipMm = 0;
  const reflectCenter = ([x, y, z]) => [x, y, -z];
  for (const side of ['right', 'left']) {
    const first = frames[0];
    const hip = ({pelvis}) => pelvis[`hip_centre_${side}`];
    const knee = ({knee_centre_right: right}) => side === 'right' ? right : reflectCenter(right);
    const localHip = inversePoint(first[`bones_${side}`].femur, hip(first));
    const localFemurKnee = inversePoint(first[`bones_${side}`].femur, knee(first));
    const localTibiaKnee = inversePoint(first[`bones_${side}`].tibia, knee(first));
    for (const pose of frames) {
      const femur = replace(pose, side, 'femur');
      const tibia = replace(pose, side, 'tibia');
      hipMm = Math.max(hipMm, distanceMm(xyz(femur, localHip), hip(pose)));
      kneeMm = Math.max(kneeMm, distanceMm(xyz(femur, localFemurKnee), xyz(tibia, localTibiaKnee)));
    }
  }
  return {hipMm, kneeMm};
}

function inspectSource(frames) {
  assert.equal(frames.length, 337);
  assert.equal(frames[0].t, 0);
  assert.equal(frames.at(-1).t, 4.5);
  assert.equal(frames[BOTTOM].t, 2.000168);
  assert.equal(frames[BOTTOM].hold_until, 2.5);
  assert(frames.every((frame, i) => !i || frame.t > frames[i - 1].t));
  assert(frames.every((frame, i) => frame.direction === (i <= BOTTOM ? 'descent' : 'ascent')));
  for (const side of ['right', 'left']) {
    const key = `bones_${side}`;
    for (const bone of LEG) {
      assert(exactMatrix(frames[0][key][bone], frames.at(-1)[key][bone]), `Return mismatch for ${side} ${bone}`);
    }
    assert(frames.every(frame => exactMatrix(frame[key].forefoot, frames[0][key].forefoot)), `${side} forefoot moves`);
  }
  const nominal = legAnchorError(frames);
  assert(nominal.hipMm < 1e-6 && nominal.kneeMm < 1e-6, 'Saved limb closure regressed');
  const negative = legAnchorError(frames, (frame, side, bone) => {
    const matrix = frame[`bones_${side}`][bone];
    return frame === frames[153] && side === 'right' && bone === 'tibia' ?
      matrix.map((value, i) => i === 12 ? value + 0.01 : value) : matrix;
  });
  assert(negative.kneeMm > 9.99, 'Negative control did not detect the injected knee separation');
  return {frames: frames.length, durationSec: 4.5, depthMm: frames[BOTTOM].pelvis_drop_mm,
    holdUntilSec: 2.5, exactForefoot: true, exactLimbReturn: true,
    trackedAnchors: nominal, negativeControlKneeMm: negative.kneeMm};
}

function inspectBundle(payload, sourceFrames, arms, archive, topology) {
  assert.equal(payload.modelRevision, 5);
  assert.equal(payload.sourceCommit, SOURCE_COMMIT);
  assert.equal(payload.frames.length, sourceFrames.length);
  assert.equal(payload.meshes.length, 160, 'Incomplete or duplicated full skeleton');
  const indexForId = new Map(payload.meshes.map((mesh, i) => [mesh.id, i]));
  assert.equal(indexForId.size, payload.meshes.length);
  const geometry = new Set(payload.geometryIds);
  assert(payload.meshes.every(mesh => geometry.has(mesh.geometry)), 'A rendered bone has no registered geometry');
  const old = archive.meshKeys.map((id, i) => ({id, key: JSON.parse(id), oldIndex: i, index: indexForId.get(id)}));
  const upper = old.filter(({key}) => UPPER_BONE_KEYS.has(key[0]));
  assert.equal(upper.length, 118);
  assert(upper.every(({index}) => index !== undefined), 'A registered torso, hand, skull, or shoulder surface is missing');
  const upperGroups = Object.fromEntries([...UPPER_BONE_KEYS].map(group => [group, upper.filter(entry => entry.key[0] === group).length]));
  assert.deepEqual(upperGroups, AXIAL_GROUPS);

  const legRows = [];
  for (const side of ['right', 'left']) {
    for (const [family, names] of LEG.map(bone => [bone, bone === 'forefoot' ? FOREFOOT : [bone]])) {
      for (const name of names) {
        const index = indexForId.get(`${name}-${side[0]}`);
        assert(index !== undefined, `Missing ${side} ${name}`);
        assert.equal(payload.meshes[index].mirrorZ, side === 'left', `${side} ${name} geometry transform`);
        legRows.push({index, key: `bones_${side}`, family, name});
      }
    }
  }
  for (const [i, frame] of payload.frames.entries()) {
    const expected = sourceFrames[i];
    assert.equal(frame.t, expected.t, `Same-row time mismatch at ${i}`);
    assert.equal(frame.phase, expected.direction === 'descent' ? 'descent' : 'return', `Same-row direction mismatch at ${i}`);
    assert.equal(frame.holdUntil, expected.hold_until, `Same-row hold mismatch at ${i}`);
    assert.equal(frame.pelvisDropMm, expected.pelvis_drop_mm, `Same-row depth mismatch at ${i}`);
    assert.equal(frame.trunkDeg, expected.pelvis_drop_mm === 0 ? 0 : arms[i].trunk_pitch_deg,
      `Same-row arms-consistent trunk target mismatch at ${i}`);
    assert.equal(frame.matrices.length, payload.meshes.length);
    assert(frame.matrices.every(matrix => matrix.length === 16 && matrix.every(Number.isFinite)), `Invalid surface pose at ${i}`);
    for (const row of legRows) {
      assert(exactMatrix(frame.matrices[row.index], expected[row.key][row.family]),
        `Source pose changed for frame ${i} ${row.key} ${row.name}`);
    }
  }
  for (const [i, matrix] of payload.frames[0].matrices.entries()) {
    assert(exactMatrix(matrix, payload.frames.at(-1).matrices[i]), `The cycle did not close at mesh ${payload.meshes[i].id}`);
  }

  const ref = new Map(upper.map(entry => [entry.key[2], entry]));
  const matches = [];
  const anchors = archive.lumbarFlexion.standingAnchorsM;
  for (const {joint, child, parent} of topology.joints) {
    if (!anchors[joint] || !ref.has(parent) || !ref.has(child)) continue;
    const first = ref.get(parent);
    const second = ref.get(child);
    matches.push({joint, parent: first.index, child: second.index,
      p: inversePoint(archive.frames[0].matrices[first.oldIndex], anchors[joint]),
      c: inversePoint(archive.frames[0].matrices[second.oldIndex], anchors[joint])});
  }
  let maxUpperAnchorMm = 0;
  let worstUpperAnchor = null;
  for (const [i, frame] of payload.frames.entries()) {
    for (const joint of matches) {
      const gap = distanceMm(xyz(frame.matrices[joint.parent], joint.p), xyz(frame.matrices[joint.child], joint.c));
      if (gap > maxUpperAnchorMm) {
        maxUpperAnchorMm = gap;
        worstUpperAnchor = {frame: i, joint: joint.joint};
      }
    }
  }
  assert(matches.length >= 45, 'Incomplete registered upper-chain anchor coverage');
  const moving = ({key, index}) => !exactMatrix(payload.frames[0].matrices[index], payload.frames[BOTTOM].matrices[index]);
  assert(upper.filter(({key}) => key[0] === SKULL_GROUP).every(moving), 'Head/jaw do not follow the squat');
  assert(upper.filter(({key}) => key[0] === 'AAH').every(moving), 'An arm or hand surface is detached from the cycle');
  return {sameRowFrames: payload.frames.length, legMatricesMatched: legRows.length * payload.frames.length,
    renderedMeshes: payload.meshes.length, upperGroups, exactStandingReturn: true,
    jointOriginDiagnostic: {archivedAnchors: matches.length, maxUpperAnchorMm, worstUpperAnchor}};
}

async function localStream(root) {
  const types = {'.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.mjs': 'text/javascript',
    '.css': 'text/css', '.json': 'application/json', '.jpg': 'image/jpeg', '.png': 'image/png', '.bin': 'application/octet-stream'};
  const server = createServer(async (request, response) => {
    try {
      const path = decodeURIComponent(new URL(request.url, 'http://localhost').pathname);
      const file = await realpath(join(root, path));
      const within = relative(root, file);
      if (!within || within === '..' || within.startsWith(`..${sep}`) || request.method !== 'GET') throw Error('Not found');
      const entry = await stat(file);
      if (!entry.isFile()) throw Error('Not found');
      response.writeHead(200, {'Content-Type': types[extname(file)] ?? 'application/octet-stream', 'Content-Length': entry.size});
      const stream = createReadStream(file);
      stream.on('error', () => response.destroy());
      response.on('close', () => stream.destroy());
      stream.pipe(response);
    } catch { response.writeHead(404).end(); }
  });
  server.listen(0, '127.0.0.1');
  await once(server, 'listening');
  return {server, base: `http://127.0.0.1:${server.address().port}/`};
}

async function inspectBrowser(bundle, captures, sourceFrames, arms, archive, topology) {
  const runtimeModules = process.env.CODEX_PRIMARY_RUNTIME_NODE_MODULES;
  const {chromium} = runtimeModules ? createRequire(import.meta.url)(join(runtimeModules, 'playwright')) : await import('playwright');
  const executablePath = process.env.CT_REPLAY_CHROMIUM_PATH ?? (runtimeModules ? '/usr/bin/chromium' : undefined);
  const browser = await chromium.launch({executablePath, args: ['--use-gl=angle', '--use-angle=swiftshader',
    '--enable-unsafe-swiftshader', '--no-sandbox']});
  const root = await realpath(bundle);
  const file = pathToFileURL(join(root, 'index.html')).href;
  const errors = [], external = [];
  let stream;
  if (captures) await mkdir(captures, {recursive: true});
  const state = page => page.evaluate(() => getCtReplayState());
  const capture = async (page, name) => {
    if (captures) await page.screenshot({path: join(captures, `${name}.jpg`), type: 'jpeg', quality: 90, fullPage: true});
  };
  async function open(viewport) {
    const page = await browser.newPage({viewport});
    page.on('pageerror', error => errors.push(error.message));
    page.on('crash', () => errors.push('Chromium page crashed'));
    await page.route(/^https?:\/\//i, route => {
      const url = route.request().url();
      if (stream && url.startsWith(stream.base)) return route.continue();
      external.push(url);
      return route.abort();
    });
    if (!stream) {
      try { await page.goto(file, {waitUntil: 'load', timeout: 120000}); }
      catch (error) {
        if (!error.message.includes('ERR_BLOCKED_BY_ADMINISTRATOR')) throw error;
        stream = await localStream(root);
        await page.close();
        return open(viewport);
      }
    }
    if (stream) await page.goto(stream.base + 'index.html', {waitUntil: 'load', timeout: 120000});
    if (await page.locator('#error').isVisible()) throw Error(await page.locator('#error').textContent());
    await page.waitForFunction(() => window.getCtReplayState, null, {timeout: 60000});
    return page;
  }

  try {
    const page = await open({width: 1220, height: 900});
    const payload = await page.evaluate(() => ({modelRevision: CT_REPLAY.modelRevision, sourceCommit: CT_REPLAY.sourceCommit,
      meshes: CT_REPLAY.meshes, frames: CT_REPLAY.frames.map(({t, phase, holdUntil, pelvisDropMm, trunkDeg, matrices}) =>
        ({t, phase, holdUntil, pelvisDropMm, trunkDeg, matrices})), geometryIds: CT_REPLAY.geometry.map(({id}) => id)}));
    const inventory = inspectBundle(payload, sourceFrames, arms, archive, topology);

    // The full page is not allowed to load online materials, scripts or geometry.
    const zero = await state(page);
    assert.equal(zero.meshCount, inventory.renderedMeshes);
    assert(zero.triangles > 1_804_912, 'The geometry viewer rendered only the lower-body control');
    assert.equal(zero.index, 0);
    await page.locator('[data-view="front"]').click();
    const front = await state(page);
    await capture(page, 'mvp-standing-front');
    await page.locator('[data-view="side"]').click();
    assert.notDeepEqual((await state(page)).camera, front.camera);
    await capture(page, 'mvp-standing-side');
    await page.locator('#bottom').click();
    const bottom = await state(page);
    assert.equal(bottom.index, BOTTOM);
    assert.deepEqual(bottom.matrices, payload.frames[BOTTOM].matrices);
    await capture(page, 'mvp-bottom-side');
    await page.locator('[data-view="oblique"]').click();
    await capture(page, 'mvp-bottom-oblique');

    const timing = await page.evaluate(() => {
      const play = document.getElementById('play');
      const standing = document.getElementById('standing');
      const requestFrame = window.requestAnimationFrame;
      let callback;
      const origin = 10000;
      Object.defineProperty(performance, 'now', {configurable: true, value: () => origin});
      window.requestAnimationFrame = fn => { callback = fn; return 100; };
      try {
        standing.click();
        play.click();
        const peak = CT_REPLAY.frames[168].matrices;
        return [2.25, 2.5, 2.51, 4.5].map(t => {
          callback(origin + t * 1000);
          const pose = getCtReplayState();
          return {t, index: pose.index, depthMm: pose.depthMm, exactBottom: JSON.stringify(pose.matrices) === JSON.stringify(peak),
            exactStanding: JSON.stringify(pose.matrices) === JSON.stringify(CT_REPLAY.frames[0].matrices)};
        });
      } finally {
        if (getCtReplayState().playing) play.click();
        window.requestAnimationFrame = requestFrame;
        delete performance.now;
        standing.click();
      }
    });
    assert(timing.slice(0, 2).every(entry => entry.index === BOTTOM && entry.exactBottom), 'A body mesh moved before the source hold ended');
    const lower = sourceFrames[BOTTOM], upper = sourceFrames[BOTTOM + 1];
    const expectedRise = lower.pelvis_drop_mm + (upper.pelvis_drop_mm - lower.pelvis_drop_mm) * (2.51 - 2.5) / (upper.t - 2.5);
    assert(Math.abs(timing[2].depthMm - expectedRise) < 1e-7 && !timing[2].exactBottom, 'The whole-body player did not exit the hold correctly');
    assert.equal(timing.at(-1).index, 336);
    assert(timing.at(-1).exactStanding, 'Playback failed to return all surfaces to the initial matrices');

    await page.locator('#play').click();
    await page.waitForFunction(() => { const s = getCtReplayState(); return s.index === 336 && !s.playing; }, null, {timeout: 45000});
    assert.deepEqual((await state(page)).matrices, zero.matrices);
    await capture(page, 'mvp-return-oblique');
    await page.close();

    const mobile = await open({width: 390, height: 844});
    assert(await mobile.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), 'Mobile horizontal overflow');
    await mobile.locator('#bottom').click();
    await capture(mobile, 'mvp-mobile-bottom');
    await mobile.close();
    assert.deepEqual(external, [], 'Offline playback attempted external requests');
    assert.deepEqual(errors, [], 'Playback reported JavaScript or rendering errors');
    return {inventory, timing, renderedTrianglesAtStart: zero.triangles, transport: stream ? 'loopback' : 'file',
      viewportWidths: [1220, 390], externalRequests: external.length, surfaceContactTest: 'not run by this checker'};
  } finally {
    await browser.close();
    if (stream) await new Promise(resolveClose => stream.server.close(resolveClose));
  }
}

const [sourceFile, bundle, armsFile, archivedLumbar, captures] = process.argv.slice(2);
assert(sourceFile, 'Usage: node qa/check-squat-mvp.mjs R5_JSON [BUNDLE_DIR ARMS_JSON ARCHIVED_LUMBAR_JSON [CAPTURES_DIR]]');
const bytes = await readFile(sourceFile);
assert.equal(createHash('sha256').update(bytes).digest('hex'), SOURCE_SHA256, 'Unexpected r5 source pin');
const source = JSON.parse(bytes);
assert.equal(source.schema.revision, 5);
const result = {sourceCommit: SOURCE_COMMIT, sourceSha256: SOURCE_SHA256, source: inspectSource(source.frames)};
if (bundle) {
  assert(armsFile && archivedLumbar, 'Pass the matched arm schedule and original lumbar trial with standing anchors');
  const armed = await readFile(armsFile);
  assert.equal(createHash('sha256').update(armed).digest('hex'), ARMS_SHA256, 'Unexpected r5 arm schedule pin');
  const arms = JSON.parse(armed).rows.filter(row => row.schedule === 'arms_forward_ramp');
  assert.deepEqual(arms.map(row => [row.t, row.direction, row.drop_mm, row.hold_until]),
    source.frames.map(row => [row.t, row.direction, row.pelvis_drop_mm, row.hold_until ?? null]));
  const [archive, topology] = await Promise.all([readFile(archivedLumbar).then(JSON.parse),
    readFile(new URL('../unified-rig/topology.json', import.meta.url)).then(JSON.parse)]);
  result.browser = await inspectBrowser(resolve(bundle), captures, source.frames, arms, archive, topology);
}
console.log(JSON.stringify(result, null, 2));
