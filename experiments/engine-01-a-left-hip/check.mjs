// A local comparison. No writes or network access. Archives are opened only after sealing.
import {inflateRawSync} from 'node:zlib';
import {resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import {clockDigest,openArchive} from '../engine-01-a-offline-player/archive.mjs';
import {importReplay} from '../engine-01-a-offline-player/importer.mjs';
import {weldBindings} from '../engine-01-a-offline-player/weld.mjs';
import {CLOCK,bytesFor,git,read,sha} from './input.mjs';
import {error,need,originMm} from './basis.mjs';
import {forecast,playback,verify} from './source.mjs';

const matrix = row=>new T.Matrix4().fromArray(row);
function residual(a,b) {
  need(a.length>0 && a.length===b.length,'target-size');
  let maxAbs=0,maxOriginMm=0;
  for (const [i,m] of a.entries()) {
    maxAbs = Math.max(maxAbs,error(m,b[i]));
    maxOriginMm = Math.max(maxOriginMm,originMm(m,b[i]));
  }
  need(Number.isFinite(maxOriginMm) && maxAbs<1e-8,'comparison-mismatch');
  return {count:a.length,maxAbs,maxOriginMm};
}
async function compare(locked,clock,children) {
  need(await clockDigest(clock)===CLOCK,'target-clock');
  const samples = playback(clock,children);
  return {keys:residual(locked.children,children),
    midpoints:residual(locked.samples.slice(0,570),samples.slice(0,570)),
    probes:residual(locked.samples.slice(570),samples.slice(570))};
}

export async function lowerCheck(locked,folder) {
  verify(locked);
  const frames = JSON.parse(bytesFor('lower',folder)).frames;
  const clock = frames.map(f=>({t:f.t,phase:f.direction,pelvisDropMm:f.pelvis_drop_mm,holdUntil:f.hold_until}));
  return compare(locked,clock,frames.map(f=>matrix(f.bones_left.femur)));
}

export async function archiveCheck(locked,kind,path) {
  verify(locked);
  need((kind==='c05' && path===null) || (kind==='seek2' && path),'archive-mode');
  const bytes = path ? read(path,56131164) : git('bdb796e4981658004197f34541ecdd5084b69aea',50581610);
  const input = await openArchive(bytes,kind,inflateRawSync);
  const data = await importReplay(T,input);
  try {
    await weldBindings(input,data); // full IDs and actual buffers of 107, 127, 128
    for (const [slot,side,pin] of [
      [19,'r','8b9067fa2cc5728c3d445601e8a4db446d5841a1259ff97976b9d086e60b9593'],
      [40,'l','352a01ffe97b437100e22a3fdacc6c93e501325a40396102a7f866e9da4d6803']
    ]) {
      const m = input.meshes[slot], mesh = data.objects[slot], g = mesh.geometry;
      const p = g.getAttribute('position'), a = p.array;
      need(m.id==='femur-'+side && m.geometry==='femur' && m.group==='femur' && m.mirrorZ===(side==='l') &&
        mesh.name===m.id && mesh===data.scene.children[slot] && g.userData.localReflectionZ===m.mirrorZ &&
        g.getIndex()===null && p.count===652212 && p.itemSize===3 && a instanceof Float32Array &&
        sha(new Uint8Array(a.buffer,a.byteOffset,a.byteLength))===pin,'child-binding');
    }
    const {frames} = data;
    if (kind==='c05') {
      const {right,left,F,G} = locked.reference;
      need(frames.length===337 && frames[0].t===0 && frames[0].pelvisDropMm===0,'c05-reference');
      return {kind,replay:input.sourceHash,referenceOnly:residual([right.world,left.world,F,G],
        [128,127,19,40].map(i=>matrix(frames[0].matrices[i])))};
    }
    return {kind,replay:input.sourceHash,
      parents:residual(locked.rows.flatMap(r=>[r.p.world,r.q.world]),
        frames.flatMap(f=>[matrix(f.matrices[128]),matrix(f.matrices[127])])),
      child:await compare(locked,frames,frames.map(f=>matrix(f.matrices[40])))};
  } finally {
    data.dispose();
  }
}

function options([mode,...args]) {
  need(['--source-only','--lower','--c05','--seek2'].includes(mode),'mode');
  function path() {
    const p = args.shift();
    need(p && !p.startsWith('--'),'path');
    return resolve(p);
  }
  const target = mode==='--seek2'?path():null;
  const src = args.shift();
  need(src==='--profile' || src==='--git','source-mode');
  let profile=null,folder=null;
  if (src==='--profile') {
    profile = path();
    need(args.shift()==='--source-dir','source-dir');
    folder = path();
    need(profile!==target && profile!==folder && folder!==target,'paths');
  }
  need(args.length===0,'arguments');
  return {mode,target,profile,folder};
}

async function main(args) {
  const {mode,target,profile,folder} = options(args);
  const locked = await forecast(profile,folder);
  const out = {source:locked.report,reportSha256:locked.reportSha256,
    origin:profile?'verified-profile':'original-git',bothPlacedRecordsRead:!profile,
    lower:null,archive:null,seek2BKeys:0};
  if (mode==='--source-only') return out;
  console.error(JSON.stringify({stage:'forecast-frozen',reportSha256:locked.reportSha256,
    childSha256:locked.report.hashes.childSha256}));
  out.lower = await lowerCheck(locked,folder);
  if (mode==='--c05') out.archive = await archiveCheck(locked,'c05',null);
  if (mode==='--seek2') {
    out.archive = await archiveCheck(locked,'seek2',target);
    out.seek2BKeys = out.archive.child.keys.count;
  }
  return out;
}

if (process.argv[1] && pathToFileURL(process.argv[1]).href===import.meta.url) {
  try {
    console.log(JSON.stringify(await main(process.argv.slice(2))));
  } catch (e) {
    const reason = /^[a-z0-9-]{1,55}$/.test(e.message) ? e.message : 'missing-or-invalid-input';
    console.error(JSON.stringify({blocked:true,reason,verdict:null}));
    process.exitCode = 1;
  }
}
