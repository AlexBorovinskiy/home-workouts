// Local comparisons begin only after a completed, immutable source prediction.
import {resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
import {inflateRawSync} from 'node:zlib';
import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import {openArchive} from '../engine-01-a-offline-player/archive.mjs';
import {importReplay} from '../engine-01-a-offline-player/importer.mjs';
import {bytesFor,git,read,sha} from '../engine-01-a-left-hip/input.mjs';
import {need} from '../engine-01-a-left-hip/basis.mjs';
import {LOWER,mirror,residual,trackHash} from '../engine-01-a-left-knee/left.mjs';
import {groups,sample,samePose} from '../engine-01-a-left-chain/timeline.mjs';
import {forecast,transferControl,verify} from './source.mjs';
import {geometry} from './geometry.mjs';

async function compare(source,clock,track) {
  const ref=await sample(clock,track.map(m=>[m]));
  need(ref.every((s,i)=>samePose(s.pose,source.samples[i].pose)),'comparison-time');
  const actual=source.samples.map(s=>s.world[0]), expected=ref.map(s=>s.world[0]);
  const out={referenceSha256:trackHash(track)};
  for (const [kind,[start,end]] of Object.entries(groups)) {
    const result=residual(actual.slice(start,end),expected.slice(start,end));
    need(result.maxAbs<1e-8,'comparison-22-'+kind); // arithmetic guard from the existing chain
    out[kind]=result;
  }
  return Object.freeze(out);
}

// No estimate of a bind from either lower series. Check the effective optional
// terms on the *right* separately from evaluating the frozen *left* forecast.
export function checkFixed(rightTibia,rightFibula) {
  need(rightTibia.length===571 && rightFibula.length===571,'right-count');
  const delta=residual(rightTibia,rightFibula);
  need(delta.maxAbs<1e-8,'producer-excursion');
  return delta;
}

const witnesses=new WeakMap();
export async function compareLower(source,folder) {
  verify(source);
  need(folder,'source-dir');
  const raw=bytesFor('lower',folder);
  const {schema,timing,frames}=JSON.parse(raw);
  need(schema.name==='claude-squat-frames/1' && schema.revision===7 &&
    schema.bones.tibia==='TIBIA_RIGHT' && schema.bones.fibula==='FIBULA_RIGHT' &&
    schema.matrices==='4x4 local->world, column-major; right: donor-reference local buffers; left: buffers S*p (S=diag(1,1,-1), reversed winding), matrix S*M*S' &&
    schema.frame==='symmetric world (data_sym): metres, +X anterior, +Y up, +Z right, pelvic plane z=0' &&
    schema.timing_mode==='path' && timing.T_DOWN===2 && timing.T_HOLD===.5 && timing.T_UP===2,'producer-format');
  const right=frames.map(k=>k.bones_right.fibula);
  const effectiveFixed=checkFixed(frames.map(k=>k.bones_right.tibia),right);
  for (const k of frames) for (const name of ['tibia','fibula']) {
    need(mirror(new T.Matrix4().fromArray(k.bones_right[name]))
      .equals(new T.Matrix4().fromArray(k.bones_left[name])),'producer-side');
  }
  const clock=frames.map(k=>({t:k.t,phase:k.direction,pelvisDropMm:k.pelvis_drop_mm,holdUntil:k.hold_until}));
  const left=frames.map(k=>k.bones_left.fibula);
  const out=Object.freeze({blob:LOWER,sha256:sha(raw),effectiveFixed,
    reference21Sha256:trackHash(frames.map(k=>k.bones_left.tibia)),
    slot22:await compare(source,clock,left),control:transferControl(source,left)});
  witnesses.set(out,{source,right});
  return out;
}

// Private QA may compare B. The public c05 archive is strictly a geometry witness.
export async function compareArchive(source,lower,kind,path) {
  verify(source);
  const verified=witnesses.get(lower);
  need(verified?.source===source,'lower-required');
  need((kind==='c05' && !path) || (kind==='seek2' && path),'archive-kind');
  const bytes=kind==='c05'?git('bdb796e4981658004197f34541ecdd5084b69aea',50581610):read(path,56131164);
  const input=await openArchive(bytes,kind,inflateRawSync);
  const data=await importReplay(T,input);
  try {
    const out={kind,archiveSha256:sha(bytes),geometry:geometry(input,data,source,verified.right)};
    if (kind==='seek2') {
      const left=data.frames.map(k=>k.matrices[22]);
      need(trackHash(data.frames.map(k=>k.matrices[21]))===lower.reference21Sha256 &&
        trackHash(left)===lower.slot22.referenceSha256,'lower-binding');
      out.replaySha256=input.sourceHash;
      out.slot22=await compare(source,data.frames,left);
      out.control=transferControl(source,left);
    }
    return out;
  } finally {
    data.dispose();
  }
}

async function run([mode,...args]) {
  need(['--source-only','--lower','--c05','--seek2'].includes(mode),'mode');
  function path() {
    const value=args.shift();
    need(value && !value.startsWith('--'),'path');
    return resolve(value);
  }
  const target=mode==='--seek2'?path():null;
  need(args.shift()==='--drive','drive-required');
  const drive=path();
  need(args.shift()==='--atlas','atlas-required');
  const atlas=path();
  let folder;
  if (mode!=='--source-only') {
    need(args.shift()==='--source-dir','source-dir');
    folder=path();
  }
  const paths=[drive,atlas];
  if (target) paths.push(target);
  if (folder) paths.push(folder,resolve(folder,'squat_frames_glideBs3par.json'));
  need(!args.length && new Set(paths).size===paths.length,'arguments');
  const source=await forecast(drive,atlas);
  const out={source:source.report,reportSha256:source.reportSha256,lower:null,archive:null,seek2BKeys:0};
  if (mode==='--source-only') return out;
  console.error(JSON.stringify({stage:'forecast-frozen',reportSha256:source.reportSha256,
    keySha256:source.report.keySha256,sampleSha256:source.report.sampleSha256}));
  out.lower=await compareLower(source,folder);
  if (mode==='--c05' || target) {
    out.archive=await compareArchive(source,out.lower,target?'seek2':'c05',target);
    if (target) out.seek2BKeys=out.archive.slot22.keys.count;
  }
  return out;
}

if (process.argv[1] && pathToFileURL(process.argv[1]).href===import.meta.url) {
  try {
    console.log(JSON.stringify(await run(process.argv.slice(2))));
  } catch (e) {
    const reason=/^[a-z0-9-]{1,60}$/.test(e.message)?e.message:'unavailable-input';
    console.error(JSON.stringify({blocked:true,reason,verdict:null}));
    process.exitCode=1;
  }
}
