// Local entry. Only the three source projections are needed to freeze the forecast.
import {createHash} from 'node:crypto';
import {lstatSync,readFileSync,writeSync} from 'node:fs';
import {resolve} from 'node:path';
import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import {worldPlayback,worldSampler} from '../engine-01-a-offline-player/importer.mjs';
import {clockDigest} from '../engine-01-a-offline-player/archive.mjs';
import {need} from '../engine-01-a-thorax/thorax.mjs';
import {createForearmSource,SLOTS} from './forearm.mjs';
import {controls,diff,mm} from './controls.mjs';

const pins = {
  '../engine-01-a-shoulder-source/shoulder.mjs':'1e277baed4a4e4a38134487b904c26056993e42d14c2a590308869960bb9f952',
  '../engine-01-a-thorax/thorax.mjs':'ba12bdf74620d70e1f2aaf8c038a651ab47e2bf4286263621be5e64831ceaf17',
  '../engine-01-a-offline-player/archive.mjs':'64a908b5290715dbe87f3d6559a663e13ca5dd916b83e333b576790192abb8f0',
  '../engine-01-a-offline-player/importer.mjs':'3c52c974d92d147df28d64621563199cda345bdc5764d309b9ca1e705f11d9af',
  '../../motion-core/kinematics.mjs':'a5f3b7394efb4d3a91ca58b4060ab7b768ec623483bf53b103f3715d6759442b',
  '../../opensim-lab/vendor/three-anatomy.mjs':'100a695a1f790c119eb782ba37f86ff3fa5aefedda4dfec4b601973b14ba5f66'
};
const PAR_SHA = 'd7bbda7e7f5c13cee52cf670ec9ba0e657feba956e6c377d794a8bc01c08d662';
const sha = value => createHash('sha256').update(value).digest('hex');
const emit = row => writeSync(1,JSON.stringify(row)+'\n');

function options(args) {
  need((args.length === 7 && args[6] === '--source-only' ||
    args.length === 8 && args[6] === '--par-replay') &&
    args[0] === '--projection' && args[2] === '--upper' && args[4] === '--forearm','arguments');
  const paths = args.filter((_,i)=>i%2).map(path=>{
    need(path && !path.startsWith('--'),'path');
    return resolve(path);
  });
  need(new Set(paths).size === paths.length,'duplicate-path');
  return paths;
}

function read(path,length,code) {
  const stat = lstatSync(path,{throwIfNoEntry:false});
  need(stat?.isFile() && stat.size === length,code);
  const bytes = readFileSync(path);
  need(bytes.length === length,code);
  return bytes;
}

function hashMatrices(matrices) {
  const hash = createHash('sha256'), bytes = Buffer.alloc(128);
  for (const m of matrices) {
    for (const [i,x] of m.elements.entries()) bytes.writeDoubleLE(x,8*i);
    hash.update(bytes);
  }
  return hash.digest('hex');
}
const fingerprint = rows => hashMatrices(rows.flatMap(r=>SLOTS.map(k=>r.world[k])));
const identical = (a,b) => SLOTS.every(k=>a.world[k].elements.every((x,i)=>Object.is(x,b.world[k].elements[i])));

function forecast(source,upper,forearm) {
  const {clock,sample} = source;
  const keys = Object.freeze(clock.map(({t})=>sample(t)));
  const midpoints = Object.freeze(clock.slice(1).map(({t},i)=>sample((clock[i].t+t)/2)));
  const probes = Object.freeze([1.999999,2.000001,2.25,2.499999,2.5,2.500001,2.55,
    (2.5+clock[286].t)/2].map(t=>sample(t)));
  need(keys.length === 571 && keys.every((f,i)=>f.time === clock[i].t && f.mode === 'key' &&
    f.index === i && f.u === 0 && f.held === (i === 285)),'key-clock');
  need(midpoints.every((f,i)=>f.index === i && Math.abs(f.u-(i===285 ? 0 : .5))<1e-10) &&
    probes.at(-1).index === 285 && Math.abs(probes.at(-1).u-.5)<1e-10,'midpoint');
  const bottom=keys[285], first=keys[286];
  need(bottom.time === 2 && clock[285].holdUntil === 2.5 && keys.at(-1).time === 4.5 &&
    identical(keys[0],keys.at(-1)) && !identical(bottom,first),'return');
  for (const row of [...midpoints,...probes]) {
    const held = row.time>=2 && row.time<=2.5;
    need(held === row.held && held === identical(row,bottom) &&
      row.mode === (held?'hold':'world-interpolation'),'hold');
    if (row.time>2.5 && row.time<first.time) {
      need(row.index === 285 && row.u === (row.time-2.5)/(first.time-2.5),'release');
    }
  }
  const naive = worldSampler(T)(new T.Matrix4(),bottom.world[43].elements,
    first.world[43].elements,.25/(first.time-2));
  const ignoredHoldMm = mm(naive,bottom.world[43]);
  need(ignoredHoldMm>0,'no-hold-control');
  const groups = Object.freeze({keys,midpoints,probes});
  const rows = Object.values(groups).flat();
  // A deterministic non-monotone full permutation as well as reverse traversal.
  const forward = [...rows].sort((a,b)=>a.time-b.time), mixed = [...forward];
  for (let i=mixed.length-1,seed=129; i>0; i--) {
    seed = (Math.imul(1664525,seed)+1013904223)>>>0;
    const j = seed%(i+1);
    [mixed[i],mixed[j]]=[mixed[j],mixed[i]];
  }
  const orders=Object.freeze([forward,[...forward].reverse(),mixed].map(Object.freeze));
  for (const row of orders.flat()) {
    const pose = sample(row.time);
    need(pose.time === row.time && pose.index === row.index && pose.mode === row.mode &&
      pose.u === row.u && pose.held === row.held && pose.depth===row.depth && identical(pose,row),'seek-order');
  }
  const checks = controls(source,keys,upper,forearm);
  const receipt = Object.freeze({stage:'forecast-frozen',scope:source.scope,status:source.status,
    provenance:source.provenance,slots:SLOTS,keys:keys.length,midpoints:midpoints.length,probes:probes.length,
    held:rows.filter(r=>r.held).length,seekOrders:orders.length,seekSamples:orders.length*rows.length,
    keySha256:fingerprint(keys),deepSha256:fingerprint([bottom]),
    forecastSha256:fingerprint(rows),controls:{...checks,ignoredHoldMm},
    registeredFK:0,intermediateFK:0,seek2BKeys:0,targetRead:false});
  return {groups,orders,receipt};
}

async function compare(path,source,groups,orders) {
  const raw = read(path,22173151,'par-file');
  need(sha(raw) === PAR_SHA,'par-identity');
  const str = raw.toString('utf8'), prefix='window.CT_REPLAY = ';
  need(str.startsWith(prefix) && str.endsWith(';\n'),'par-container');
  const par = JSON.parse(str.slice(prefix.length,-2));
  const table = par.meshes.map(({geometry,group,id,mirrorZ})=>({geometry,group,id,mirrorZ}));
  need(par.schema === 'claude-v5d-ct-replay-v1' && par.modelRevision === source.provenance.modelRevision &&
    par.sourceCommit === source.provenance.lp2 && par.inputProvenance.lp_rows === 'candidate' &&
    table.length === 160 && sha(JSON.stringify(table)) === source.provenance.table &&
    par.inputProvenance.schedule === 'arms_forward_ramp' &&
    par.inputProvenance.ramp.commit === source.provenance.ramp &&
    par.inputProvenance.ramp.blob === source.provenance.rampBlob &&
    SLOTS.every(k=>table[k].id === source.records[k].mesh.id && table[k].group === source.records[k].mesh.group &&
      table[k].geometry === source.records[k].mesh.geometry && table[k].mirrorZ === source.records[k].mesh.mirrorZ) &&
    await clockDigest(par.frames) === source.provenance.clock,'par-binding');
  const objects = SLOTS.map(()=>({matrix:new T.Matrix4()}));
  const frames = par.frames.map(f=>({...f,matrices:SLOTS.map(k=>f.matrices[k])}));
  const playback = worldPlayback(T,objects,frames);
  const results={};
  for (const [label,rows] of Object.entries(groups)) {
    let maxAbs=0,maxOriginMm=0;
    const byGroup={};
    for (const row of rows) {
      const pose = playback.seek(row.time);
      need(pose.index === row.index && pose.held === row.held && pose.u === row.u &&
        pose.depth === row.depth && pose.time === row.time,'par-time');
      for (const [j,k] of SLOTS.entries()) {
        const abs=diff(row.world[k],objects[j].matrix), origin=mm(row.world[k],objects[j].matrix);
        maxAbs = Math.max(maxAbs,abs);
        maxOriginMm = Math.max(maxOriginMm,origin);
        const {side,mesh,ray} = source.records[k];
        const group=side+'-'+(mesh.group==='arm'?'forearm':ray===null?'wrist':'rays');
        byGroup[group]=Math.max(byGroup[group] ?? 0,abs);
      }
    }
    // Same numeric guards as the pinned thorax/check.mjs.
    need(maxAbs < 1e-11 && maxOriginMm < 1e-8,'par-difference');
    results[label]={times:rows.length,matrices:rows.length*SLOTS.length,maxAbs,maxOriginMm,byGroup};
  }
  for (const rows of orders) {
    for (const row of rows) {
      const pose=playback.seek(row.time);
      need(pose.index===row.index && pose.u===row.u && pose.held===row.held &&
        pose.depth===row.depth && pose.time===row.time &&
        SLOTS.every((k,j)=>diff(row.world[k],objects[j].matrix)<1e-11 &&
          mm(row.world[k],objects[j].matrix)<1e-8),'par-seek');
    }
  }
  return {sha256:PAR_SHA,results,seekSamples:orders.reduce((n,rows)=>n+rows.length,0)};
}

async function main(args) {
  const [projection,supplement,attachments,target] = options(args);
  for (const [path,pin] of Object.entries(pins)) {
    need(sha(readFileSync(new URL(path,import.meta.url))) === pin,'dependency');
  }
  const input = read(projection,234176,'projection-file'), upper = read(supplement,95388,'upper-file');
  const forearm = read(attachments,55830,'forearm-file');
  const source = await createForearmSource(input,upper,forearm);
  need(JSON.parse(input).parSha === PAR_SHA,'par-pin');
  const {groups,orders,receipt} = forecast(source,upper,forearm);
  // Synchronous receipt before even stat'ing the optional reference.
  emit(receipt);
  const reference = target ? await compare(target,source,groups,orders) : null;
  need(fingerprint(Object.values(groups).flat()) === receipt.forecastSha256,'forecast-changed');
  emit({stage:'complete',forecastSha256:receipt.forecastSha256,reference,seek2BKeys:0});
}

try {
  await main(process.argv.slice(2));
} catch (e) {
  const reason = /^[a-z0-9-]{1,48}$/.test(e.message) ? e.message : 'invalid-input';
  console.error(JSON.stringify({blocked:true,reason,seek2BKeys:0}));
  process.exitCode=1;
}
