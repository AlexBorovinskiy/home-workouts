// Separate comparison boundaries. Neither source.mjs nor pair.mjs imports this file.
import {execFileSync} from 'node:child_process';
import {inflateRawSync} from 'node:zlib';
import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import {need} from '../engine-01-a-left-hip/basis.mjs';
import {openArchive,clockDigest} from '../engine-01-a-offline-player/archive.mjs';
import {importReplay} from '../engine-01-a-offline-player/importer.mjs';
import {verify,track,pins,sha,read,lowerBytes,clockOf} from './source.mjs';
import {player,sweep,residual} from './timeline.mjs';
import {consumer,checkView} from './consumer.mjs';

export const roles=Object.freeze([
  [19,'femur-r',false,652212,'8b9067fa2cc5728c3d445601e8a4db446d5841a1259ff97976b9d086e60b9593'],
  [20,'patella-r',false,44952,'eb9b4244bbf1b7f82ad7a4a9cf44fe1661a030bdaa920ec3bc2ca94b180ca1ee'],
  [40,'femur-l',true,652212,'352a01ffe97b437100e22a3fdacc6c93e501325a40396102a7f866e9da4d6803'],
  [41,'patella-l',true,44952,'48a2f5784f332901cab04e543f03d7e1dce6fc863c31873528eb17757d863b9c']
].map(([slot,id,mirrorZ,count,positionHash])=>Object.freeze({
  slot,id,geometry:id.slice(0,-2),mirrorZ,count,positionHash
})));

export function checkGeometry(input,data) {
  need(input.kind===data.kind && ['c05','seek2'].includes(input.kind),'shell-kind');
  const arrays=new Map();
  for (const {slot,id,geometry,mirrorZ,count,positionHash} of roles) {
    const row=input.meshes[slot], o=data.objects[slot], g=o.geometry, p=g.getAttribute('position');
    const a=p.array;
    need(row.id===id && row.geometry===geometry && row.group===geometry && row.mirrorZ===mirrorZ &&
      o.parent===data.scene && o===data.scene.children[slot] && o.name===id && o.isMesh && !o.matrixAutoUpdate &&
      g.userData.localReflectionZ===mirrorZ && p.itemSize===3 && p.count===count && !p.normalized &&
      g.getIndex()===null && a instanceof Float32Array && a.length===count*3 &&
      sha(new Uint8Array(a.buffer,a.byteOffset,a.byteLength))===positionHash,'geometry-'+slot);
    arrays.set(slot,a);
  }
  need(new Set([...arrays.values()].map(a=>a.buffer)).size===4,'geometry-alias');
  // Reflection flips Z. Winding is restored by exchanging triangle corners 2 and 3.
  for (const i of [19,20]) {
    const a=arrays.get(i), b=arrays.get(i+21);
    for (let n=0;n<a.length;n+=9) for (let j=0;j<9;j++) {
      const k=j<3?j:j<6?j+3:j-3;
      need(Object.is(b[n+j],j%3===2?-a[n+k]:a[n+k]),'winding-'+i);
    }
  }
  return {roles,uniqueBuffers:4,mirrorAndWinding:true};
}

function stats(source,rows40,rows41) {
  const computed40=sweep(source.clock,player(source.clock,source.parents));
  const parent=residual(computed40,rows40), child=residual(source.samples,rows41);
  for (const g of [parent,child]) need(Object.values(g).every(row=>row.maxAbs<1e-8),'pose-mismatch');
  // After comparison only. Try the actual recorded row on a disposable
  // consumer, including the two endpoints and all six held samples.
  const probe=consumer(source);
  let rejected=0;
  for (const ref of rows41) {
    const receipt=probe.seek(ref.hit.time);
    probe.view.matrix.fromArray(ref.world);
    try {probe.confirm(receipt);}
    catch (e) {
      if (e.message!=='second-writer') throw e;
      rejected++;
    }
  }
  need(rejected===1149,'accepted-reference-write');
  verify(source);
  return {parent40:parent,patella41:child,referenceWritesRejected:rejected};
}

export async function compareLower(source,path) {
  verify(source);
  // This is the only numerical decode of the lower comparator side.
  const {frames}=JSON.parse(lowerBytes(path));
  const clock=frames.map(clockOf);
  need(await clockDigest(clock)===source.report.pins.clock,'reference-clock');
  const columns=name=>frames.map(k=>k.bones_left[name]);
  const a=columns('femur'), b=columns('patella');
  const rows=keys=>sweep(clock,player(clock,keys));
  return {scope:'same-producer-lower',target40:track(a),target41:track(b),
    ...stats(source,rows(a),rows(b)),lowerKeys:571,seek2BKeys:0};
}

function readShell() {
  const blob='bdb796e4981658004197f34541ecdd5084b69aea';
  return execFileSync('git',['--no-lazy-fetch','--no-replace-objects','cat-file','blob',blob],
    {cwd:import.meta.dirname,stdio:['ignore','pipe','ignore'],maxBuffer:50581611});
}

export async function archive(source,kind,path) {
  verify(source);
  need((kind==='c05' && !path) || (kind==='seek2' && path),'archive-kind');
  const bytes=kind==='c05'?readShell():read(path,56131164);
  const input=await openArchive(bytes,kind,inflateRawSync);
  if (kind==='seek2') need(input.clockHash===pins.clock,'target-clock');
  const data=await importReplay(T,input);
  try {
    const out={scope:kind==='c05'?'c05-geometry-only':'exact-seek2-local-comparison',
      archive:sha(bytes),replay:input.sourceHash,geometry:checkGeometry(input,data),
      consumer:checkView(source,data.objects[41]),lowerKeys:0,seek2BKeys:0};
    if (kind==='seek2') {
      const column=slot=>data.frames.map(k=>k.matrices[slot]);
      need(track(column(19))===pins.right19 && track(column(20))===pins.right20,'right-source-route');
      const measured=i=>sweep(source.clock,t=>{
        const hit=data.playback.seek(t);
        return {hit,world:data.objects[i].matrix.toArray()};
      });
      Object.assign(out,{target40:track(column(40)),target41:track(column(41)),
        ...stats(source,measured(40),measured(41)),seek2BKeys:571});
    }
    need((await data.capture()).sha256===data.initial.sha256,'geometry-change');
    verify(source);
    return out;
  } finally {data.dispose();}
}
