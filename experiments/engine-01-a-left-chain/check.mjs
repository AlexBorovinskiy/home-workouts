// The CLI resolves the optional archive path but cannot stat it until the forecast is sealed.
import {resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
import {inflateRawSync} from 'node:zlib';
import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import {openArchive} from '../engine-01-a-offline-player/archive.mjs';
import {importReplay} from '../engine-01-a-offline-player/importer.mjs';
import {weldBindings} from '../engine-01-a-offline-player/weld.mjs';
import {bytesFor,read,sha} from '../engine-01-a-left-hip/input.mjs';
import {need} from '../engine-01-a-left-hip/basis.mjs';
import {residual,trackHash} from '../engine-01-a-left-knee/left.mjs';
import {forecast,verify} from './chain.mjs';
import {groups,sample,samePose,slots} from './timeline.mjs';

async function compare(chain,clock,rows,ids) {
  const ref = await sample(clock,rows);
  need(ref.every((r,i)=>samePose(r.pose,chain.samples[i].pose)),'comparison-time');
  const bySlot = {};
  for (const [j,id] of ids.entries()) {
    const k = slots.indexOf(id);
    const actual = chain.samples.map(x=>x.world[k]), expected = ref.map(x=>x.world[j]);
    const out = {referenceSha256:trackHash(rows.map(r=>r[j]))};
    for (const [kind,[start,end]] of Object.entries(groups)) {
      const result = residual(actual.slice(start,end),expected.slice(start,end));
      need(result.maxAbs<1e-8,'comparison-'+id+'-'+kind); // existing arithmetic diagnostic
      out[kind] = result;
    }
    bySlot[id] = out;
  }
  return bySlot;
}

export async function compareLower(chain,folder) {
  verify(chain);
  const {frames} = JSON.parse(bytesFor('lower',folder));
  const clock = frames.map(k=>({t:k.t,phase:k.direction,pelvisDropMm:k.pelvis_drop_mm,holdUntil:k.hold_until}));
  return compare(chain,clock,frames.map(k=>[k.bones_left.femur,k.bones_left.tibia]),[40,21]);
}

export async function compareB(chain,path) {
  verify(chain);
  const input = await openArchive(read(path,56131164),'seek2',inflateRawSync);
  const data = await importReplay(T,input);
  try {
    await weldBindings(input,data); // 107/127/128, including full identities and live position hashes
    for (const [slot,bone,group,count,hash] of [
      [40,'femur','femur',652212,'352a01ffe97b437100e22a3fdacc6c93e501325a40396102a7f866e9da4d6803'],
      [21,'tibia','lower',459408,'f9f9b8213a5195a748bad9d21c5779297ded1d3ff774cd0a83aa502157054821']
    ]) {
      const m = input.meshes[slot], obj = data.objects[slot], g = obj.geometry;
      const p = g.getAttribute('position'), a = p.array;
      need(m.id===bone+'-l' && m.geometry===bone && m.group===group && m.mirrorZ===true &&
        obj.name===m.id && obj===data.scene.children[slot] && g.userData.localReflectionZ===true &&
        g.getIndex()===null && p.itemSize===3 && p.count===count && a instanceof Float32Array &&
        sha(new Uint8Array(a.buffer,a.byteOffset,a.byteLength))===hash,'slot-'+slot);
    }
    const rows = data.frames.map(k=>slots.map(i=>k.matrices[i]));
    return {replaySha256:input.sourceHash,sceneSha256:data.initial.sha256,
      bySlot:await compare(chain,data.frames,rows,slots)};
  } finally {
    data.dispose();
  }
}

async function run([mode,...args]) {
  need(['--source-only','--lower','--seek2'].includes(mode),'mode');
  function path() {
    const value = args.shift();
    need(value && !value.startsWith('--'),'path');
    return resolve(value);
  }
  const target = mode==='--seek2'?path():null;
  need(args.shift()==='--profile','profile-required');
  const profile = path();
  need(args.shift()==='--source-dir','source-dir');
  const folder = path();
  need(args.length===0 && profile!==folder && (!target || ![profile,folder,
    resolve(folder,'squat_frames_glideBs3par.json'),resolve(folder,'squat_frames_v5d_r5.json')].includes(target)),
    'arguments');
  const chain = await forecast(profile,folder);
  const out = {source:chain.report,reportSha256:chain.reportSha256,lower:null,seek2:null,seek2BKeys:0};
  if (mode==='--source-only') return out;
  console.error(JSON.stringify({stage:'forecast-frozen',reportSha256:chain.reportSha256,
    keySha256:chain.report.keySha256,sampleSha256:chain.report.sampleSha256}));
  out.lower = await compareLower(chain,folder);
  if (target) {
    out.seek2 = await compareB(chain,target);
    for (const id of [40,21]) {
      need(out.seek2.bySlot[id].referenceSha256===out.lower[id].referenceSha256,'lower-binding-'+id);
    }
    out.seek2BKeys = out.seek2.bySlot[21].keys.count;
  }
  return out;
}

if (process.argv[1] && pathToFileURL(process.argv[1]).href===import.meta.url) {
  try {
    console.log(JSON.stringify(await run(process.argv.slice(2))));
  } catch (e) {
    const reason = /^[a-z0-9-]{1,60}$/.test(e.message)?e.message:'unavailable-input';
    console.error(JSON.stringify({blocked:true,reason,verdict:null}));
    process.exitCode=1;
  }
}
