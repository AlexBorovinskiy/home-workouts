// CLI for the isolated body link. Only aggregates cross this boundary.
import {Matrix4, Quaternion, Vector3} from '../../opensim-lab/vendor/three-anatomy.mjs';
import {need} from './body.mjs';
import {boundary, createHipSource, publicCheck, syntheticOracle} from './source.mjs';

function options([selection,...args]) {
  need(['--synthetic','--public','--producer'].includes(selection), 'select-one-mode');
  const parsed = {mode:selection.slice(2)};
  const flags = new Map([['--adapter-dir','adapterDir']]);
  if (parsed.mode === 'producer') {
    flags.set('--profile','profile');
    flags.set('--factors','factors');
    flags.set('--source-dir','sourceDir');
  }
  for (let i=0; i<args.length; i+=2) {
    const name = flags.get(args[i]);
    need(name && !Object.hasOwn(parsed,name) && args[i+1] && !args[i+1].startsWith('--'), 'arguments');
    parsed[name] = args[i+1];
  }
  return parsed;
}

function rejectBetween(source,t) {
  try { source.sample(t); }
  catch (err) { if (err.message === 'not-exact-key') return; throw err; }
  throw new Error('intermediate-accepted');
}

function cycle(source) {
  const {times} = source;
  const rows = times.map((t,i) => {
    const key = source.sample(t);
    need(key.time === t && key.index === i && key.held === (i === 285), 'key-alignment');
    const result = source.solve(key,t);
    return source.verify(result,key,t);
  });
  const probes = [2.00001,2.1,2.25,2.49999,2.5,2.50001,2.55,4.49999];
  for (let i=1; i<times.length; i++) rejectBetween(source,(times[i-1]+times[i])/2);
  for (const t of probes) rejectBetween(source,t);
  need(rows.length === 571 && times[285] === 2 && times.at(-1) === 4.5, 'cycle-length');
  const peak = field => Math.max(...rows.map(row=>row[field]));
  return {rows, report:{...boundary, scope:source.mode, clock:source.clock, computedKeys:rows.length,
    heldKeys:rows.filter(r=>r.key.held).length, rejectedMidpoints:times.length-1,
    rejectedAdditionalTimes:probes.length, pivotMaxMm:peak('pivotMm'),
    producerRotationMaxAbs:peak('orientationError'), sourceCenterGapMaxMm:peak('sourceCenterGapMm')}};
}

const distance = (a,b) => Math.max(...a.elements.map((v,k)=>Math.abs(v-b.elements[k])));
const rotate = q => new Matrix4().makeRotationFromQuaternion(q);

// Separate quaternion construction from synthetic_hip.py. Extrinsic zx means Rx * Rz.
// This control never runs with a real source. Hold the CT pivot fixed even in the
// wrong-parent candidate, so a centre-only comparison cannot detect the swap.
function compareSynthetic(rows, oracle) {
  const {target,knee} = oracle;
  const kneeBasis = i => new Matrix4().set(...knee[i].flat()).setPosition(0,0,0);
  const p = u => new Quaternion().setFromAxisAngle(new Vector3(1,0,0),.14*u)
    .multiply(new Quaternion().setFromAxisAngle(new Vector3(0,0,1),.1+.37*u));
  const rot = i => new Matrix4().fromArray(target[i]).setPosition(0,0,0);
  const constant = rotate(p(0).invert()).multiply(rot(0)).multiply(kneeBasis(0).invert());
  const c = new Vector3(.03,.12,.09);
  // The same named synthetic reference as 377c70cc, independently constructed here.
  const rest = new Matrix4().makeRotationY(-.24).setPosition(.01,.24,.02);
  const restTurn = new Quaternion().setFromRotationMatrix(rest);
  let bakedMaxAbs=0, bodyMaxAbs=0, relativeMaxAbs=0, localBasisMaxAbs=0;
  let wrongKeys=0, wrongMaxMm=0, wrongPivotMaxMm=0;
  for (const [i,row] of rows.entries()) {
    const k = Math.min(i,570-i), parent = p(k/285);
    const expected = new Matrix4().fromArray(target[i]);
    const q = new Quaternion().setFromRotationMatrix(expected);
    const relative = parent.clone().invert().multiply(q);
    const localBasis = rotate(relative.clone().multiply(restTurn));
    bakedMaxAbs = Math.max(bakedMaxAbs, distance(expected,row.bakedWorld));
    bodyMaxAbs = Math.max(bodyMaxAbs,distance(expected.clone().multiply(rest),row.bodyWorld));
    relativeMaxAbs = Math.max(relativeMaxAbs,distance(rotate(relative),row.relative));
    localBasisMaxAbs = Math.max(localBasisMaxAbs,distance(localBasis,row.localBody.clone().setPosition(0,0,0)));
    const wrong = rotate(parent).multiply(constant).multiply(kneeBasis(k));
    const at = c.clone().applyMatrix4(expected);
    wrong.setPosition(at.clone().sub(c.clone().applyMatrix4(wrong)));
    const mismatch = distance(expected,wrong);
    if (mismatch > 1e-12) wrongKeys++;
    if (!k) need(mismatch < 1e-12, 'stance-control');
    wrongPivotMaxMm = Math.max(wrongPivotMaxMm,1000*c.clone().applyMatrix4(wrong).distanceTo(at));
    wrongMaxMm = Math.max(wrongMaxMm,1000*new Vector3().setFromMatrixPosition(expected)
      .distanceTo(new Vector3().setFromMatrixPosition(wrong)));
  }
  need(Math.max(bakedMaxAbs,bodyMaxAbs,relativeMaxAbs,localBasisMaxAbs) < 1e-12 &&
    rows.every(r=>r.sourceCenterGapMm < 1e-9),
    'synthetic-oracle');
  need(wrongKeys === 569 && wrongPivotMaxMm < 1e-9, 'wrong-parent-control');
  return {bakedMaxAbs, bodyMaxAbs, relativeMaxAbs, localBasisMaxAbs, wrongParent:{matchesStanceAndReturn:true,
    differentKeys:wrongKeys, maxOriginMm:wrongMaxMm, pivotMaxMm:wrongPivotMaxMm}};
}

async function main(args) {
  const opts = options(args);
  if (opts.mode === 'public') return publicCheck(opts.adapterDir);
  const source = await createHipSource(opts);
  const {rows,report} = cycle(source);
  if (opts.mode === 'synthetic') {
    report.synthetic = compareSynthetic(rows,await syntheticOracle(opts.adapterDir));
  } else {
    report.completeArchives = false;
    report.pelvisSource = 'verified-subset';
    report.femurSource = 'claude-producer-factors/1';
    report.rotation = 'R(STANCE) * R(W) * R(Rf)';
    report.registrationBlocker = 'approved-body-map';
  }
  return report;
}

try {
  console.log(JSON.stringify(await main(process.argv.slice(2))));
} catch (error) {
  const reason = /^[a-z0-9-]{1,48}$/.test(error.message) ? error.message : 'invalid-input';
  console.error(JSON.stringify({...boundary, blocked:true, reason}));
  process.exitCode = 1;
}
