import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {bindSynthetic, engine, pending, producerTimes} from './registration.mjs';

let Matrix4, Quaternion, Vector3, fixture;
const toRad = deg => deg * Math.PI / 180;
const extra = [1, 1.999, 2.001, 2.25, 2.499, 2.5, 2.501, 3.5];
const tolerance = 1e-11; // test fixture only
const distance = (a, b) => Math.max(...a.map((v, i) => Math.abs(v - b[i])));
const depth = i => Math.min(i, 570 - i) / 285;

function input(d, sign = 1) {
  const phi = sign * toRad(17 + 10*d + 51*d**24), c = Math.cos(phi), s = Math.sin(phi);
  const [x, y] = fixture.hipParentM;
  return [
    {id: 'test-root', source: 'midHipPitch', pitchDeg: 10 + 30*d,
      rightM: [0.5 + d/4, 0.875 - 3*d/8, 0.25], leftM: [0.25 + d/4, 0.875 - 3*d/8, -0.125]},
    {id: 'test-pelvis-r', source: 'fixedMount'},
    {id: 'test-femur-r', source: 'parentLocalMatrix',
      delta: [c,s,0,0, -s,c,0,0, 0,0,1,0, x-c*x+s*y,y-s*x-c*y,0,1]}
  ];
}

// Separate closed-form world poses. No bind, input rows, Three or target matrices.
function expected(d) {
  const a = (-3 - 30*d) * Math.PI/180, f = (17 + 10*d + 51*Math.pow(d, 24)) * Math.PI/180;
  const s = Math.sin(a/2), c = Math.cos(a/2), k = Math.SQRT1_2;
  const u = Math.sin(f/2), v = Math.cos(f/2);
  const world = (x, y, z) => [0.375+d/4 + x*Math.cos(a) - y*Math.sin(a),
    0.875-3*d/8 + x*Math.sin(a) + y*Math.cos(a), 0.0625+z];
  return [
    {p: world(0,0,0), q: [0,0,s,c]},
    {p: world(1/8,-1/8,1/16), q: [-s*k,c*k,s*k,c*k]},
    {p: world(3/8,-3/16-Math.cos(f)/4,-1/16-Math.sin(f)/4), q: [c*u,s*u,s*v,c*v]}
  ];
}

function columns({p, q: [x,y,z,w]}) {
  return [
    1-2*(y*y+z*z), 2*(x*y+w*z), 2*(x*z-w*y), 0,
    2*(x*y-w*z), 1-2*(x*x+z*z), 2*(y*z+w*x), 0,
    2*(x*z+w*y), 2*(y*z-w*x), 1-2*(x*x+y*y), 0, ...p, 1
  ];
}

function oracle(a, b, u, branches) {
  if (u === 0) return columns(a);
  const dot = a.q.reduce((sum, x, i) => sum + x*b.q[i], 0);
  // Match the vendored Quaternion.slerp branch for nearly parallel endpoints.
  const near = Math.abs(dot) >= 0.9995;
  branches[near ? 'nlerp' : 'slerp']++;
  const theta = Math.acos(Math.min(1, Math.abs(dot)));
  const weight = t => near ? t : Math.sin(t*theta)/Math.sin(theta);
  const q = a.q.map((x, i) => weight(1-u)*x + (dot < 0 ? -1 : 1)*weight(u)*b.q[i]);
  const norm = Math.hypot(...q);
  return columns({p: a.p.map((x, i) => (1-u)*x + u*b.p[i]), q: q.map(x => x/norm)});
}

// Sample already composed worlds. Preserve stored coefficients, including the hold.
function sample(clock, keys, t) {
  let lo = 0, hi = keys.length;
  while (lo + 1 < hi) {
    const mid = (lo + hi) >> 1;
    if (clock[mid].t <= t) lo = mid;
    else hi = mid;
  }
  const start = clock[lo].holdUntil ?? clock[lo].t;
  if (t <= start) return keys[lo];
  const u = (t - start)/(clock[lo + 1].t - start);
  function parts(row) {
    const p = new Vector3(), q = new Quaternion(), s = new Vector3();
    new Matrix4().fromArray(row).decompose(p, q, s);
    return {p, q, s};
  }
  return keys[lo].map((row, j) => {
    const a = parts(row), b = parts(keys[lo + 1][j]);
    return new Matrix4().compose(a.p.lerp(b.p, u), a.q.slerp(b.q, u), a.s.lerp(b.s, u)).toArray();
  });
}

function compare(world, target) {
  assert(world.length === 3 && target.length === 3 &&
    [...world, ...target].every(row => row.length === 16), 'world-shape');
  const error = Math.max(...world.map((row, j) => distance(row, target[j])));
  assert(error <= tolerance, 'absolute-world');
  return error;
}

// A different parent can have consistent rest, mount and both hip anchors.
// Even that internally consistent record must fail the independent identity pin.
function substituteParent(record) {
  const [, pelvis, femur] = record.links;
  const shift = new Matrix4().makeTranslation(0.02, 0, 0);
  const move = m => new Matrix4().fromArray(m).multiply(shift).toArray();
  pelvis.slot = 127;
  pelvis.id = femur.parentId = 'test-pelvis-l';
  pelvis.restWorld = move(pelvis.restWorld);
  pelvis.bind = move(pelvis.bind);
  record.reference.pelvisWorld = move(record.reference.pelvisWorld);
  femur.bind = shift.invert().multiply(new Matrix4().fromArray(femur.bind)).toArray();
  record.hipParentM[0] -= 0.02;
}

function controlsOfRegistration() {
  return [
    ['parent', r => r.links[2].parentId = r.links[0].id],
    ['parent', r => r.links[1].parentId = 'UNKNOWN'],
    ['bind', r => r.links[1].bind[12] += 0.01],
    ['bind', r => r.links[2].restWorld[13] += 0.01],
    ['mount', r => r.reference.pelvisWorld[14] += 0.01],
    ['hip', r => r.hipChildM[1] += 0.01],
    ['unreviewed-registration', r => r.order = 'worldParent * bind * deltaParent'],
    ['unreviewed-registration', r => r.units = 'mm,deg,s'],
    ['unreviewed-registration', r => r.matrix = 'row-major'],
    ['unreviewed-registration', r => r.axes = '+X forward,+Y up,+Z left'],
    ['unreviewed-registration', r => r.pitch = 'Rz(current-ref)'],
    ['unreviewed-registration', r => r.hipAxisParent = [1,0,0]],
    ['unreviewed-registration', r => r.links[1].slot = 127],
    ['unreviewed-registration', r => r.links[1].slot = 107],
    ['unreviewed-registration', substituteParent],
    ['unreviewed-registration', r => r.links[2].source = 'targetWorld']
  ];
}

async function controls(fk, keys, reference) {
  const pre = pending();
  assert.equal(pre.status, 'BLOCKED');
  assert.equal(pre.keysCompared, 0);
  assert.equal(pre.residuals, null);
  await assert.rejects(bindSynthetic(pre), /^Error: scope$/);
  const bytes = readFileSync(new URL('seek2.pending.json', import.meta.url), 'utf8');
  const tamper = [
    [pre.evidence.replaySha256, 'd7bbda7e7f5c13cee52cf670ec9ba0e657feba956e6c377d794a8bc01c08d662'],
    [pre.evidence.lowerCommit, 'stale'],
    ['"slot19ParentId": "UNKNOWN"', '"slot19ParentId": "test-pelvis-r"'],
    ['"status": "UNKNOWN"', '"status": "REGISTERED"']
  ];
  for (const [original, replacement] of tamper) {
    const copy = bytes.replace(original, replacement);
    assert.notEqual(copy, bytes);
    assert.throws(() => pending(copy), /unreviewed-evidence/);
  }
  assert.throws(() => producerTimes(Buffer.from('[]')), /public-input-size/);
  const changes = controlsOfRegistration();
  changes.push(['bind', r => r.links.forEach((link, j) => link.restWorld = keys[0][j])]);
  for (const [message, change] of changes) {
    const copy = structuredClone(fixture);
    change(copy);
    await assert.rejects(bindSynthetic(copy), {message});
  }
  const badRows = [
    ['source-count', rows => rows.pop()],
    ['source-count', rows => rows.push(rows[2])],
    ['source-identity', rows => rows[2] = rows[1]],
    ['source-identity', rows => rows[2].id = 'UNKNOWN'],
    ['source-identity', rows => rows.reverse()],
    ['fields', rows => rows[1].world = keys[0][1]],
    ['fields', rows => rows[2].angle = 0],
    ['numeric', rows => rows[0].leftM[0] = NaN],
    ['hip-axis', rows => rows[2].delta = new Matrix4().makeRotationX(0.2).toArray()],
    ['hip-pivot', rows => rows[2].delta[12] += 0.01]
  ];
  for (const [message, change] of badRows) {
    const rows = input(0.5);
    change(rows);
    assert.throws(() => fk(rows), {message});
  }
  // A wrong local offset disappears from every first-relative measurement.
  const rightShift = new Matrix4().makeTranslation(0.02, 0, 0);
  const original = keys.map(rows => new Matrix4().fromArray(rows[1]));
  const wrong = original.map(m => m.clone().multiply(rightShift));
  const relative = track => track.map(m => m.clone().multiply(track[0].clone().invert()).toArray());
  const rel = relative(original), shifted = relative(wrong);
  assert(rel.every((a, i) => distance(a, shifted[i]) < tolerance));
  const absolute = reference[285].map(columns);
  const substituted = [...keys[285]];
  substituted[1] = wrong[285].toArray();
  assert.throws(() => compare(substituted, absolute), /absolute-world/);
  assert.throws(() => compare(fk(input(1,-1)), absolute), /absolute-world/);
  const wrongOrder = [...keys[285]];
  wrongOrder[2] = new Matrix4().fromArray(wrongOrder[1])
    .multiply(new Matrix4().fromArray(fixture.links[2].bind))
    .multiply(new Matrix4().fromArray(input(1)[2].delta)).toArray();
  assert.throws(() => compare(wrongOrder, absolute), /absolute-world/);
  return {evidenceRejections: tamper.length + 2, registrationRejections: changes.length,
    sourceRejections: badRows.length, absoluteMismatchesDetected: 3, relativeBlindSpotKeys: rel.length};
}

function publicClock() {
  const bytes = readFileSync(0);
  const times = producerTimes(bytes);
  for (const [i, message] of [[0, 'manifest-identity'], [763, 'binding-identity'], [1204, 'lower-identity']]) {
    const corrupt = Buffer.from(bytes);
    corrupt[i] ^= 1;
    assert.throws(() => producerTimes(corrupt), {message});
  }
  return times;
}

async function run() {
  const args = process.argv.slice(2);
  const producer = args.length === 1 && args[0] === '--producer';
  assert(producer || args.length === 0, 'unsupported-argument');
  pending();
  ({Matrix4, Quaternion, Vector3} = await engine());
  fixture = JSON.parse(readFileSync(new URL('fixture.json', import.meta.url)));
  const clock = producer ? publicClock() : Array.from({length: 571}, (_, i) => {
    const t = 2 * depth(i)**1.4;
    return i === 285 ? {t: 2, holdUntil: 2.5} : {t: i < 285 ? t : 4.5-t};
  });
  const fk = await bindSynthetic(fixture);
  const keys = clock.map((_, i) => fk(input(depth(i))));
  const refs = clock.map((_, i) => expected(depth(i)));
  assert.deepEqual(keys[570], keys[0]);
  for (const [j, link] of fixture.links.entries()) assert.notDeepEqual(keys[0][j], link.restWorld);
  const mids = clock.slice(1).map((b, i) => ((clock[i].holdUntil ?? clock[i].t) + b.t)/2);
  const times = [...clock.map(k => k.t), ...mids, ...extra].sort((a, b) => a-b);
  assert.equal(new Set(times).size, 1149);
  let maxKey = 0, maxInterpolated = 0;
  const forward = new Map(), branches = {nlerp: 0, slerp: 0};
  for (const t of times) {
    const i = clock.findLastIndex(k => k.t <= t);
    const start = i === 285 ? 2.5 : clock[i].t;
    const u = t <= start ? 0 : (t-start)/(clock[i+1].t-start);
    const wanted = refs[i].map((a, j) => oracle(a, refs[i+1]?.[j], u, branches));
    const got = sample(clock, keys, t);
    forward.set(t, structuredClone(got));
    const error = compare(got, wanted);
    if (!u) assert.strictEqual(got, keys[i]);
    if (clock[i].t === t) maxKey = Math.max(maxKey, error);
    else maxInterpolated = Math.max(maxInterpolated, error);
  }
  for (const t of [2, 2.001, 2.25, 2.499, 2.5]) assert.strictEqual(sample(clock, keys, t), keys[285]);
  assert.notDeepEqual(sample(clock, keys, 2.501), keys[285]);
  assert(branches.nlerp > 0 && branches.slerp > 0);
  for (const t of times.toReversed()) assert.deepEqual(sample(clock, keys, t), forward.get(t));
  const negatives = await controls(fk, keys, refs);
  negatives.publicBlobRejections = producer ? 3 : 0;
  const {evidence, ...blocked} = pending();
  console.log(JSON.stringify({node: process.version, engine: evidence.engineCommit,
    synthetic: {clock: producer ? 'lower-times-only' : 'synthetic', keys: keys.length, links: 3,
      holdKey: 285, holdUntil: clock[285].holdUntil, firstAscent: clock[286].t, returnAt: clock[570].t,
      midpoints: mids.length, extras: extra.length, reverseSamples: times.length, branches,
      maxKey, maxInterpolated, negatives},
    seek2B: {status: blocked.status, keysCompared: blocked.keysCompared, residuals: blocked.residuals}}));
}

run().catch(error => {
  console.error(JSON.stringify({status: 'FAILED', code: error.code ?? 'input-or-registration'}));
  process.exitCode = 1;
});
