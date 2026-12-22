// Isolated diagnostic. No archive can be opened until the source forecast and report are sealed.
import {execFileSync} from 'node:child_process';
import {lstatSync,readFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {inflateRawSync} from 'node:zlib';
import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import {clockDigest,openArchive} from '../engine-01-a-offline-player/archive.mjs';
import {importReplay} from '../engine-01-a-offline-player/importer.mjs';
import {preparePair} from '../engine-01-a-offline-player/knee.mjs';
import {LOWER,sourceForecast,compareTrack,mirror,need,residual,sha} from './left.mjs';
import {checkGeometry,checkSlots} from './geometry.mjs';

const pins = {
  '../engine-01-a-offline-player/knee.mjs':'692a17c2ee5140cf8390df3e0ee59308845c0af35a57370cab4d834c75d7129a',
  '../engine-01-a-offline-player/archive.mjs':'64a908b5290715dbe87f3d6559a663e13ca5dd916b83e333b576790192abb8f0',
  '../engine-01-a-offline-player/importer.mjs':'3c52c974d92d147df28d64621563199cda345bdc5764d309b9ca1e705f11d9af',
  '../../motion-core/kinematics.mjs':'a5f3b7394efb4d3a91ca58b4060ab7b768ec623483bf53b103f3715d6759442b',
  '../../opensim-lab/vendor/three-anatomy.mjs':'100a695a1f790c119eb782ba37f86ff3fa5aefedda4dfec4b601973b14ba5f66'
};

function git(oid,maxBuffer) {
  return execFileSync('git',['--no-lazy-fetch','--no-replace-objects','cat-file','blob',oid],
    {cwd:import.meta.dirname,stdio:['ignore','pipe','ignore'],maxBuffer});
}
function read(path,label,size) {
  const st = lstatSync(path,{throwIfNoEntry:false});
  need(st?.isFile(),label+'-file');
  need(size ? st.size===size : st.size>0 && st.size<=16*1024*1024,label+'-size');
  const b = readFileSync(path);
  need(b.length===st.size,label+'-size');
  return b;
}
function options([mode,...args]) {
  need(['--source-only','--c05','--seek2'].includes(mode),'mode');
  const path = () => {
    const v = args.shift();
    need(v && !v.startsWith('--'),'path');
    return resolve(v);
  };
  const target = mode==='--seek2' ? path() : null;
  const src = args.shift();
  need(src==='--lower' || src==='--git','lower-mode');
  const lower = src==='--lower' ? path() : null;
  let donors = null;
  if (target && args[0]==='--right-check') {
    args.shift();
    donors = [path(),path()];
  }
  const paths = [target,lower,...(donors??[])].filter(Boolean);
  need(args.length===0 && new Set(paths).size===paths.length,'arguments');
  return {mode,lower,target,donors};
}

// Optional QA cross-check only. preparePair authenticates B and the donors itself.
// Its right link is Δ_R(t) × bind_R. Neither this check nor B can update the forecast.
async function checkRight(input,data,lower,paths,locked) {
  const pair = await preparePair(input,data,{lower,track:read(paths[0],'track'),knee:read(paths[1],'knee')});
  need(pair.parent===19 && pair.child===0 && pair.parentId==='femur-r' && pair.childId==='tibia-r' &&
    pair.deltas.length===571 && await clockDigest(pair.rows)===locked.report.clock,'right-contract');
  const bind = new T.Matrix4().fromArray(pair.bind);
  const mirrored = pair.deltas.map(d=>mirror(new T.Matrix4().fromArray(d).multiply(bind)).toArray());
  return residual(locked.forecast.keys.map(k=>k.local),mirrored);
}

async function main(args) {
  const {mode,lower,target,donors} = options(args);
  for (const [path,hash] of Object.entries(pins)) {
    need(sha(readFileSync(new URL(path,import.meta.url)))===hash,'dependency');
  }
  const raw = lower ? read(lower,'lower',2943105) : git(LOWER,3000000);
  const locked = await sourceForecast(raw);
  const out = {source:locked.report,reportSha256:locked.reportSha256,geometry:null,
    seek2BKeys:0,seek2Check:null,rightContractCheck:null};
  if (mode==='--source-only') return out;
  console.error(JSON.stringify({stage:'forecast-frozen',reportSha256:locked.reportSha256,
    childSha256:locked.report.hashes.childSha256}));
  const zip = target ? read(target,'seek2',56131164) : git('bdb796e4981658004197f34541ecdd5084b69aea',51000000);
  const input = await openArchive(zip,target?'seek2':'c05',inflateRawSync);
  checkSlots(input.meshes);
  const data = await importReplay(T,input);
  try {
    out.geometry = await checkGeometry(input,data,locked,raw);
    if (target) {
      const {parent,child,lowerCheck} = locked.report;
      const check = await compareTrack(locked.forecast,data.frames,
        data.frames.map(f=>f.matrices[parent]),data.frames.map(f=>f.matrices[child]));
      need(check.referenceSha256===lowerCheck.referenceSha256,'seek2-child-series');
      out.seek2Check = {replay:input.sourceHash,...check};
      out.seek2BKeys = check.keys.count;
      if (donors) out.rightContractCheck = await checkRight(input,data,raw,donors,locked);
    }
    return out;
  } finally {
    data.dispose();
  }
}
try {
  console.log(JSON.stringify(await main(process.argv.slice(2))));
} catch (e) {
  const reason = /^[a-z0-9-]{1,60}$/.test(e.message) ? e.message : 'missing-or-invalid-input';
  console.error(JSON.stringify({blocked:true,reason,verdict:null}));
  process.exitCode = 1;
}
