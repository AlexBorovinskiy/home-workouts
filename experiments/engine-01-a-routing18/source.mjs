// Laboratory input. No target name, path, decoder, UI or substitute bank.
import {constants,inflateRawSync} from 'node:zlib';
import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import {prepare,sizes,sha} from '../engine-01-a-upper-integration/profile.mjs';
import {coupledMap} from '../engine-01-a-upper-integration/channels.mjs';
import {prepareLower,read} from '../engine-01-a-par-body/lower.mjs';
import {join,route} from '../engine-01-a-par-body/join.mjs';
import {openBank} from '../engine-01-a-par-body/bank.mjs';
import {motion} from '../engine-01-a-par-body/feed.mjs';
import {descriptors,freeze,instant,need,sourcePins} from '../engine-01-a-par-body/contract.mjs';

// Only the name table, never a pose. The byte offsets are for ONE pinned ZIP.
// Its DEFLATE stream for replay-data.js starts at 250573. Stop at the table,
// before "frames", and require the original table bytes and the 160 role IDs.
async function names(file) {
  const zip=read(file,50581610,'c9816dfa919a3dffd022f50e900dceaae0d17e3b44b516fa79b94fb80781cea6');
  const prefix=inflateRawSync(zip.subarray(250573,250573+2510),{
    finishFlush:constants.Z_SYNC_FLUSH,maxOutputLength:23213
  });
  const table=prefix.subarray(154,23205);
  need(sha(table)==='0de1642be13f2b250f4b4bc254e544b05799622f5b011cbd8d9968adabe6fdc3','c05-table');
  return descriptors(JSON.parse(table.toString('utf8')));
}

const bound=new WeakSet();
export function checkSource(s) {
  need(bound.has(s),'source-only');
}

export async function fromSources(paths) {
  need(arguments.length===1 && paths.length===7 && new Set(paths).size===7,'source-paths');
  const top=await prepare(...sizes.map((n,i)=>read(paths[i],n,sourcePins.projections[i])));
  const legs=await prepareLower(paths[4],paths[5]);
  const bank=await openBank(await join(top,legs));
  const map=coupledMap(top);
  need(map.active===false && bank.receipt.targetRead===false,'source-scope');
  const columns=route(legs.slots,top.entries.map(e=>e.slot));
  const table=await names(paths[6]);
  const objects=freeze(table.map(({id})=>{
    const o=new T.Object3D();
    o.name=id;
    o.matrixAutoUpdate=false;
    return o;
  }));
  const driver=await motion(bank,objects);
  // Snapshot only the verified feed's live outputs. The laboratory consumer
  // never receives a mutable reference to the writer or its work matrices.
  function sample(t) {
    const hit=driver.seek(t);
    driver.verify(hit);
    const world=freeze(objects.map(o=>freeze(o.matrixWorld.toArray())));
    return freeze({hit,world});
  }
  const keys=freeze(bank.frames.map((f,i)=>{
    const {hit,world}=sample(f.t);
    need(hit.index===i && hit.time===f.t && hit.u===0 && hit.held===(i===285),'feed-time');
    need(world.every((m,k)=>m.every((x,n)=>Object.is(x,f.matrices[k][n]))),'feed-key');
    return freeze({...instant(f),matrices:world});
  }));
  const base=freeze({keys,columns,map,sample,receipt:bank.receipt});
  bound.add(base);
  return base;
}
