// Comparison boundary. This module cannot supply a reference to the solver.
import {resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
import {inflateRawSync} from 'node:zlib';
import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import {openArchive} from '../engine-01-a-offline-player/archive.mjs';
import {importReplay} from '../engine-01-a-offline-player/importer.mjs';
import {bytesFor,git,read,sha} from '../engine-01-a-left-hip/input.mjs';
import {need} from '../engine-01-a-left-hip/basis.mjs';
import {groups,sample,samePose} from '../engine-01-a-left-chain/timeline.mjs';
import {residual,trackHash} from '../engine-01-a-left-knee/left.mjs';
import {roles,links} from './chain.mjs';
import {clockOf,pins} from './inputs.mjs';
import {forecast,verify} from './source.mjs';
import {localControls,transfer} from './controls.mjs';

const compared=new WeakMap();
const hashRows=rows=>trackHash(rows.flat());
async function compare(source,clock,rows) {
  const before=hashRows(rows);
  const reference=await sample(clock,rows);
  need(reference.every((s,i)=>samePose(s.pose,source.samples[i].pose)),'comparison-time');
  const bySlot={};
  for (const [j,link] of links.entries()) {
    const summary={};
    for (const [name,[first,last]] of Object.entries(groups)) {
      const column=s=>s.world[j];
      const actual=source.samples.slice(first,last).map(column);
      const target=reference.slice(first,last).map(column);
      const delta=residual(actual,target);
      need(delta.maxAbs<1e-8,'comparison-'+link.left+'-'+name);
      summary[name]=delta;
    }
    bySlot[link.left]=summary;
  }
  const shift=await transfer(source,reference);
  need(before===hashRows(rows) && hashRows(source.keys)===source.report.keySha256 &&
    hashRows(source.samples.slice(571).map(s=>s.world))===source.report.sampleSha256,'track-change');
  return {reference,stats:{bySlot,shift,referenceSha256:before,referenceUnchanged:true}};
}

export async function compareLower(source,folder) {
  verify(source);
  need(folder,'source-dir');
  const raw=bytesFor('lower',folder);
  need(sha(raw)===pins.lowerSha256,'lower-pin');
  // First numerical decoding of the comparator side. No inverse or fit here.
  const {frames}=JSON.parse(raw);
  const leftHashes=Object.freeze(roles.map(r=>trackHash(frames.map(f=>f.bones_left[r.channel]))));
  const rows=frames.map(f=>links.map(r=>f.bones_left[r.channel]));
  const {reference,stats}=await compare(source,frames.map(clockOf),rows);
  const out=Object.freeze({scope:'same-producer-left-check',...stats});
  compared.set(out,{source,leftHashes,reference});
  return out;
}

export async function compareArchive(source,lower,kind,path) {
  verify(source);
  const witness=compared.get(lower);
  need(witness?.source===source,'comparison-source');
  need((kind==='c05' && !path) || (kind==='seek2' && path),'archive-kind');
  const {geometry}=await import('./geometry.mjs');
  const bytes=kind==='c05'?git('bdb796e4981658004197f34541ecdd5084b69aea',50581610):read(path,56131164);
  const input=await openArchive(bytes,kind,inflateRawSync);
  const data=await importReplay(T,input);
  try {
    const out={kind,archiveSha256:sha(bytes)};
    let reference=witness.reference;
    if (kind==='seek2') {
      for (const [j,r] of roles.entries()) {
        const hash=slot=>trackHash(data.frames.map(f=>f.matrices[slot]));
        need(hash(r.left)===witness.leftHashes[j] && hash(r.right)===pins.right[r.channel],
          'target-route-'+r.left);
      }
      const rows=data.frames.map(f=>links.map(r=>f.matrices[r.left]));
      const result=await compare(source,data.frames,rows);
      reference=result.reference;
      out.seek2={...result.stats,replaySha256:input.sourceHash};
    }
    out.geometry=geometry(input,data,source,reference);
    return out;
  } finally {
    data.dispose();
  }
}

async function run([mode,...args]) {
  need(['--source-only','--lower','--c05','--seek2'].includes(mode),'mode');
  function path() {
    const v=args.shift();
    need(v && !v.startsWith('--'),'path');
    return resolve(v);
  }
  const target=mode==='--seek2'?path():null;
  need(args.shift()==='--drive','drive-required');
  const drive=path();
  need(args.shift()==='--source-dir','source-dir');
  const folder=path();
  const paths=[drive,folder,resolve(folder,'squat_frames_glideBs3par.json')];
  if (target) paths.push(target);
  need(!args.length && new Set(paths).size===paths.length,'paths');
  const source=await forecast(drive,folder);
  const out={source:source.report,reportSha256:source.reportSha256,lower:null,archive:null,seek2BKeys:0};
  if (mode==='--source-only') return out;
  console.error(JSON.stringify({stage:'forecast-frozen',reportSha256:source.reportSha256,
    keySha256:source.report.keySha256,sampleSha256:source.report.sampleSha256}));
  out.controls=localControls(source);
  out.lower=await compareLower(source,folder);
  if (mode==='--c05' || target) {
    out.archive=await compareArchive(source,out.lower,target?'seek2':'c05',target);
    if (target) out.seek2BKeys=out.archive.seek2.bySlot[25].keys.count;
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
