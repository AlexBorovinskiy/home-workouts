// Source-only packaging. No target parameter, no projection of a left recording.
import {readFileSync, writeFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {forecast, verify} from '../engine-01-a-left-chain/chain.mjs';
import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import {bytesFor, source, sha} from '../engine-01-a-left-hip/input.mjs';
import {inverse, mul, need} from '../engine-01-a-left-hip/basis.mjs';
import {weldSolver} from '../engine-01-a-offline-player/weld.mjs';
import {kneeStep, trackHash} from '../engine-01-a-left-knee/left.mjs';
import {clockDigest} from '../engine-01-a-offline-player/archive.mjs';
import {header, pins, projectProfile} from './profile.mjs';

// The accepted forecast intentionally does not expose its closure over knee steps.
// Re-select the two authenticated right tracks, keeping the left blocks opaque.
async function rightKnees(folder, report) {
  const raw = bytesFor('lower',folder).toString('utf8');
  const projection = raw.replace(/"bones_left": \{[^{}]*\}/g,'"withheld": true')
    .replace(/"bones_right": \{[^{}]*\}/g, block => {
      const a = block.match(/"femur": \[[^\]]+\]/)[0], b = block.match(/"tibia": \[[^\]]+\]/)[0];
      return '"joint": {'+a+','+b+'}';
    });
  need(!/"bones_(left|right)"/.test(projection),'unmasked-source');
  const rows = JSON.parse(projection).frames;
  need(rows.length === 571 && rows.every(r=>r.withheld) &&
    await clockDigest(rows.map(r=>({t:r.t,phase:r.direction,pelvisDropMm:r.pelvis_drop_mm,
      holdUntil:r.hold_until}))) === report.clockSha256,'drive-clock');
  const knees = rows.map(({joint})=>kneeStep(joint.femur,joint.tibia).local);
  need(trackHash(knees) === report.kneeLocalSha256,'drive-knee');
  return knees;
}

export async function prepare(profile, folder) {
  need(arguments.length === 2,'prepare-arguments');
  for (const [path, hash] of [
    ['chain.mjs','bb4a1038381d0c546a917b3cd4ebb582ac57dee3ab212ccf4058a793de5e323f'],
    ['timeline.mjs','7ef0efb2ff6c5379cf724b66115fa6b3415bfd0be904bc70421c99001d28a449']
  ]) need(sha(readFileSync(new URL('../engine-01-a-left-chain/'+path,import.meta.url)))===hash,'chain-version');
  const chain = await forecast(profile,folder);
  verify(chain);
  need(chain.reportSha256 === pins.report && chain.report.keySha256 === pins.keys &&
    chain.report.sampleSha256 === pins.samples,'chain-provenance');
  const {f,driver} = await source(profile,folder);
  need(driver.provenance.profileSha===pins.source && driver.inputSha===pins.fields &&
    driver.inputSha===chain.report.profileFields,'source-fields');
  // Keep the original double-precision rotation coefficients. Native browser
  // and Node trigonometry can differ in the last bit. No target or key-0 fit.
  const matrix = a=>new T.Matrix4().fromArray(a);
  const weld = await weldSolver();
  const H = mul(inverse(weld(new T.Matrix4()).world),inverse(matrix(f.donorSacrum)),matrix(f.pelvisPlaced));
  const commands = f.drive.map(({midM,pitchDeg})=>{
    const z=T.MathUtils.degToRad(f.r5PitchDeg-pitchDeg);
    return [...midM,Math.cos(z),Math.sin(z)];
  });
  const sourceDrives=[driver.reference.elements,H.elements,chain.hip.reference.D.elements,
    f.r5MidM,...commands];
  const relative = await rightKnees(folder,chain.report);
  const drives = [...sourceDrives,...chain.hip.rows.map(r=>r.local.elements),...relative];
  const bytes = Buffer.concat([Buffer.from(header),Buffer.from(JSON.stringify(driver.clock)),
    Buffer.from(new Float64Array(drives.flat()).buffer)]);
  const actual = await projectProfile(bytes);
  need(actual.frames.every((row,i)=>row.matrices.every((a,j)=>a.every((v,n)=>
    Object.is(v,chain.keys[i][j][n])))),'projection-roundtrip');
  return bytes;
}

if (process.argv[1] && pathToFileURL(process.argv[1]).href === import.meta.url) {
  try {
    const [p,profile,d,folder,o,out,...tail] = process.argv.slice(2);
    need(p==='--profile' && d==='--source-dir' && o==='--out' && !tail.length &&
      [profile,folder,out].every(s=>s && !s.startsWith('--')),'arguments');
    const bytes = await prepare(profile,folder);
    writeFileSync(out,bytes,{flag:'wx',mode:0o600});
    console.log(JSON.stringify({source:'ad2ca23',bytes:bytes.length,sha256:sha(bytes),
      keySha256:pins.keys,samplesSha256:pins.samples,comparedKeys:571*5,seek2BKeys:0}));
  } catch (e) {
    console.error(JSON.stringify({blocked:true,reason:e.code==='EEXIST'?'output-exists':
      /^[a-z0-9-]{1,48}$/.test(e.message)?e.message:'source-or-output'}));
    process.exitCode=1;
  }
}
