// No archive reader. Real registration requires a new, reviewed source record.
import {createHash} from 'node:crypto';
import {readFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';

const here = path => new URL(path, import.meta.url);
const read = path => readFileSync(here(path));
const sha = x => createHash('sha256').update(x).digest('hex');
const blob = bytes => createHash('sha1').update('blob ' + bytes.length + '\0').update(bytes).digest('hex');
const fixturePin = 'd0a5b520aceb40d67404c9facaaced3ab123255e047519bf275e45014fd2ea95';
const pendingPin = '394c7f3bfef534fee47b4a90d41e6730553bf491d74523153a4d40e6ac5bd8b2';

function need(ok, code) {
  if (!ok) throw new Error(code);
}

export function pending(bytes = read('seek2.pending.json')) {
  need(sha(bytes) === pendingPin, 'unreviewed-evidence');
  const {scope, status, evidence, registration, localCheck} = JSON.parse(bytes);
  const missing = group => Object.keys(group).filter(k => group[k] === 'UNKNOWN');
  need(status === 'UNKNOWN' && missing(registration).length > 0, 'unsafe-promotion');
  return {scope, status: 'BLOCKED', evidence, missing: missing(registration),
    notRun: missing(localCheck), keysCompared: 0, midpointsCompared: 0, extraCompared: 0, residuals: null};
}

// Concatenated public blobs in the order documented in README. Authenticate before parsing.
export function producerTimes(bytes) {
  const {evidence: e} = pending();
  need(bytes.length === 763 + 441 + 2943105, 'public-input-size');
  const manifest = bytes.subarray(0, 763), binding = bytes.subarray(763, 1204), lower = bytes.subarray(1204);
  need(blob(manifest) === e.parSourcesBlob, 'manifest-identity');
  need(blob(binding) === e.parBindingBlob, 'binding-identity');
  need(blob(lower) === e.lowerBlob && sha(lower) === e.lowerSha256, 'lower-identity');
  const m = JSON.parse(manifest), b = JSON.parse(binding);
  need(b.sourcesSha256 === sha(manifest) && b.generator === e.lowerCommit && b.builder === e.builderCommit &&
    m.lower.commit === e.lowerOrigin && m.lower.blob === e.lowerBlob && m.lp.commit === e.lp2Origin &&
    m.lp.blob === e.lp2Blob && m.keys === e.keyCount, 'source-binding');
  // b.replaySha256 identifies A. Neither it nor the lower rows may serve as B.
  const times = JSON.parse(lower).frames.map(({t, hold_until: holdUntil}) =>
    holdUntil == null ? {t} : {t, holdUntil});
  need(sha(JSON.stringify(times)) === e.timesOnlySha256, 'producer-time-identity');
  return times;
}

export async function engine() {
  for (const [path, expected] of [
    ['../../motion-core/kinematics.mjs', 'dd2dda8b1eb87845e62da51f12c8cd6641ab89f1'],
    ['../../opensim-lab/vendor/three-anatomy.mjs', '3cc2b08ed261151ec37287d03dfa86e3433cc74c']
  ]) {
    const bytes = read(path);
    need(blob(bytes) === expected, 'engine-blob');
  }
  const core = await import('../../motion-core/kinematics.mjs');
  const three = await import('../../opensim-lab/vendor/three-anatomy.mjs');
  const {Matrix4, Vector3, Quaternion} = three;
  return {bindRig: core.bindRig, composeMatrixPose: core.composeMatrixPose, Matrix4, Vector3, Quaternion};
}

const shape = (obj, keys) => need(obj && Object.keys(obj).sort().join(' ') === keys, 'fields');
function finite(values, n) {
  need(Array.isArray(values) && values.length === n && [...values].every(Number.isFinite), 'numeric');
  return values;
}
function same(a, b, code) {
  finite(b, a.length);
  need(a.every((v, i) => Math.abs(v - b[i]) <= 1e-12), code);
}

// Only the approved test registration can reach FK. No seek2 or world-target input.
export async function bindSynthetic(record) {
  record = structuredClone(record);
  const {bindRig, composeMatrixPose, Matrix4, Vector3} = await engine();
  const matrix = a => new Matrix4().fromArray(finite(a, 16));
  const point = a => new Vector3().fromArray(finite(a, 3));
  const {scope, reference, links} = record;
  need(scope === 'synthetic/right-root-pelvis-femur/v1', 'scope');
  need(links.length === 3 && links[0].parentId === null &&
    links[1].parentId === links[0].id && links[2].parentId === links[1].id, 'parent');
  const [root, pelvis, femur] = links;
  const rig = bindRig(links);
  for (const link of links) same(rig.byId.get(link.id).bind.toArray(), link.bind, 'bind');
  const rootRef = matrix(reference.rootWorld);
  same(rootRef.clone().multiply(matrix(pelvis.bind)).toArray(), reference.pelvisWorld, 'mount');
  const p = point(record.hipParentM);
  same(point(record.hipChildM).applyMatrix4(matrix(femur.bind)).toArray(), p.toArray(), 'hip');
  // Also pins units, axes, source types, order, identifiers and independent rest values.
  need(sha(JSON.stringify(record)) === fixturePin, 'unreviewed-registration');
  const rootInverse = matrix(root.bind).invert();
  const offset = new Matrix4().makeTranslation(point(reference.midHipM).negate());
  const pitch = reference.pitchDeg;
  const sources = links.map(({id, source}) => ({id, source}));

  return rows => {
    need(Array.isArray(rows) && rows.length === sources.length, 'source-count');
    for (const [i, {id, source}] of sources.entries()) {
      need(rows[i]?.id === id && rows[i].source === source, 'source-identity');
    }
    const [motion, mount, hip] = rows;
    shape(motion, 'id leftM pitchDeg rightM source');
    shape(mount, 'id source');
    shape(hip, 'delta id source');
    need(Number.isFinite(motion.pitchDeg), 'pitch');
    const h = point(motion.rightM).add(point(motion.leftM)).multiplyScalar(0.5);
    const turn = new Matrix4().makeRotationZ((pitch - motion.pitchDeg) * Math.PI / 180);
    const change = new Matrix4().makeTranslation(h).multiply(turn).multiply(offset);
    const rootDelta = change.multiply(rootRef).multiply(rootInverse);
    const hipDelta = matrix(hip.delta);
    same(point(record.hipAxisParent).transformDirection(hipDelta).toArray(), record.hipAxisParent, 'hip-axis');
    same(p.clone().applyMatrix4(hipDelta).toArray(), p.toArray(), 'hip-pivot');
    const pose = composeMatrixPose(rig, new Map([
      [root.id, rootDelta.toArray()], [pelvis.id, new Matrix4().toArray()], [femur.id, hip.delta]
    ]));
    return links.map(link => pose.world.get(link.id).toArray());
  };
}

if (import.meta.main ?? (process.argv[1] && pathToFileURL(process.argv[1]).href === import.meta.url)) {
  try {
    need(process.argv.length === 2, 'no-input');
    const {evidence, ...report} = pending();
    console.log(JSON.stringify({...report, replaySha256: evidence.replaySha256}));
    process.exitCode = 2;
  } catch {
    console.error(JSON.stringify({status: 'REJECTED', keysCompared: 0, residuals: null}));
    process.exitCode = 1;
  }
}
