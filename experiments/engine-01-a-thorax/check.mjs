// Local diagnostic entry. The reference reader is invoked only after the entire forecast.
import {execFileSync} from 'node:child_process';
import {createHash} from 'node:crypto';
import {lstatSync,readFileSync} from 'node:fs';
import {resolve} from 'node:path';
import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import {clockDigest, digest} from '../engine-01-a-offline-player/archive.mjs';
import {worldPlayback, worldSampler} from '../engine-01-a-offline-player/importer.mjs';
import {CHEST, CLOCK_SHA, PATH, SLOTS, SOURCE_SHA, createThoraxSource, need} from './thorax.mjs';

const pins = {
  './source.py':'83028c6f42c9448f95fe96362a7ab0ba16f3ca7faa8224dd6af113dee30ec314',
  '../engine-01-a-c05-witness/witness.py':'5919d3f6c8d4e13b12f08f89bbf780e0b15ef0b285a0043d078aa852cbb0ae1d',
  '../engine-01-a-offline-player/archive.mjs':'64a908b5290715dbe87f3d6559a663e13ca5dd916b83e333b576790192abb8f0',
  '../engine-01-a-offline-player/importer.mjs':'3c52c974d92d147df28d64621563199cda345bdc5764d309b9ca1e705f11d9af',
  '../../motion-core/kinematics.mjs':'a5f3b7394efb4d3a91ca58b4060ab7b768ec623483bf53b103f3715d6759442b',
  '../../opensim-lab/vendor/three-anatomy.mjs':'100a695a1f790c119eb782ba37f86ff3fa5aefedda4dfec4b601973b14ba5f66'
};

function options([mode,...args]) {
  need(['--source-only','--par-replay'].includes(mode), 'mode');
  const path = () => {
    const value = args.shift();
    need(value && !value.startsWith('--'),'path');
    return resolve(value);
  };
  const replay = mode === '--par-replay' ? path() : null;
  let directory = '';
  if (args[0] === '--source-dir') {
    args.shift();
    directory = path();
  }
  need(!args.length,'arguments');
  return {directory,replay};
}

async function load(directory) {
  for (const [path,sha] of Object.entries(pins)) {
    need(await digest(readFileSync(new URL(path,import.meta.url))) === sha,'dependency');
  }
  try {
    const entry = "import runpy,sys;runpy.run_path('source.py')['pipe'](sys.argv[1])";
    return execFileSync('python3',['-I','-B','-c',entry,directory],{cwd:import.meta.dirname,
      timeout:60000, maxBuffer:1<<20, stdio:['ignore','pipe','pipe']});
  } catch (error) {
    const reason = error.stderr?.toString().trim();
    throw new Error(/^[a-zA-Z0-9-]{1,48}$/.test(reason ?? '') ? reason : 'source-unavailable');
  }
}

const origin = m => new T.Vector3().setFromMatrixPosition(m);
const mm = (a,b) => 1000 * origin(a).distanceTo(origin(b));
const difference = (m,n) => Math.max(...m.elements.map((v,k)=>Math.abs(v-n.elements[k])));
const identical = (a,b) => SLOTS.every(i=>a.world[i].equals(b.world[i]));

function controls(input, keys, midpoints, probes) {
  const c = i => new T.Matrix4().fromArray(input.placement[i].world);
  const s1mount = c(107).invert().multiply(c(111));
  const offsets = PATH.slice(1).map((s,i)=>origin(c(PATH[i]).invert().multiply(c(s))));
  const localShiftMm = offsets.map(()=>0);
  let wrongParentMm = 0, frozenOffsetsMm = 0, directMaxAbs = 0;
  for (const [i,frame] of keys.entries()) {
    const lumbar = frame.anchor.clone(), t12 = frame.world[111];
    for (const [j,k] of PATH.slice(1).entries()) {
      const local = frame.locals[k];
      localShiftMm[j] = Math.max(localShiftMm[j],1000*origin(local).distanceTo(offsets[j]));
      lumbar.multiply(local.clone().setPosition(offsets[j]));
    }
    frozenOffsetsMm = Math.max(frozenOffsetsMm,mm(lumbar,t12));
    wrongParentMm = Math.max(wrongParentMm,mm(frame.anchor.clone().multiply(s1mount),t12));
    const {reference:r,drive} = input, row = drive[i];
    const direct = new T.Matrix4().makeTranslation(...row.l1,0)
      .multiply(new T.Matrix4().makeRotationZ(T.MathUtils.degToRad(r.up-row.up)))
      .multiply(new T.Matrix4().makeTranslation(-r.l1[0],-r.l1[1],0)).multiply(c(111));
    directMaxAbs = Math.max(directMaxAbs,difference(direct,t12));
  }
  need(directMaxAbs < 1e-11 && wrongParentMm > 0 && frozenOffsetsMm > 0,'chain-control');
  const bottom = keys[285], first = keys[286], start = bottom.time, end = first.time;
  need(bottom.held && bottom.index === 285 && start === 2 && end > 2.5 &&
    identical(keys[0],keys.at(-1)) && !identical(bottom,first),'return');
  for (const q of probes) {
    const held = q.time >= 2 && q.time <= 2.5;
    need(q.held === held && identical(q,bottom) === held,'hold-control');
    if (q.time > 2.5) need(q.index === 285 && Math.abs(q.u-(q.time-2.5)/(end-2.5)) < 1e-14,'release');
  }
  const naive = worldSampler(T)(new T.Matrix4(),bottom.world[111].elements,first.world[111].elements,
    (2.25-start)/(end-start));
  const ignoredHoldMm = mm(naive,bottom.world[111]);
  need(ignoredHoldMm > 0,'hold-insensitive');
  // At free times a held mount evaluated on interpolated T12 is a different operation.
  const mounts = CHEST.filter(k=>k!==111).map(k=>[k,c(111).invert().multiply(c(k))]);
  let rigidBetweenMm = 0;
  for (const row of [...midpoints,...probes]) {
    for (const [k,mount] of mounts) {
      const attached = row.world[111].clone().multiply(mount);
      rigidBetweenMm = Math.max(rigidBetweenMm,mm(attached,row.world[k]));
    }
  }
  need(rigidBetweenMm > 1e-9,'rigid-between-keys');
  return {wrongParentMm,frozenOffsetsMm,ignoredHoldMm,rigidBetweenMm,localShiftMm,directMaxAbs};
}

function predict(source,input) {
  const {clock} = source;
  function sample(time) {
    const row = source.sample(time);
    need(row.time === time,'time-desync');
    return row;
  }
  const keys = clock.map(({t})=>sample(t));
  const midpoints = clock.slice(1).map(({t},i)=>sample((t+clock[i].t)/2));
  const probes = [1.999999,2.000001,2.25,2.499999,2.5,2.500001,2.55,(2.5+clock[286].t)/2].map(t=>sample(t));
  need(keys.every((f,i)=>f.mode==='key' && f.index===i) &&
    midpoints.every((f,i)=>f.index===i && Math.abs(f.u-(i===285 ? 0 : .5))<1e-10),'key-clock');
  const sha = createHash('sha256');
  need(new Uint8Array(new Uint16Array([1]).buffer)[0]===1,'endian');
  for (const f of keys) for (const k of SLOTS) sha.update(new Float64Array(f.world[k].elements));
  return {groups:{keys,midpoints,probes},keySha256:sha.digest('hex'),controls:controls(input,keys,midpoints,probes)};
}

async function compare(path,sha,source,groups) {
  const file = lstatSync(path,{throwIfNoEntry:false});
  need(file?.isFile() && file.size === 22173151,'par-file');
  const raw = readFileSync(path), prefix = 'window.CT_REPLAY = ';
  need(await digest(raw) === sha,'par-identity');
  const text = raw.toString('utf8');
  need(text.startsWith(prefix) && text.endsWith(';\n'),'par-container');
  const target = JSON.parse(text.slice(prefix.length,-2));
  need(target.sourceCommit === source.provenance.lp2 && target.inputProvenance.lp_rows === 'candidate' &&
    SLOTS.every(i=>target.meshes[i].id === source.ids[i]) &&
    await clockDigest(target.frames) === CLOCK_SHA,'par-binding');
  const objects = SLOTS.map(()=>({matrix:new T.Matrix4()}));
  const frames = target.frames.map(f=>({...f,matrices:SLOTS.map(k=>f.matrices[k])}));
  const transport = worldPlayback(T,objects,frames);
  const results = {};
  for (const [label,rows] of Object.entries(groups)) {
    let maxAbs=0, maxOriginMm=0, t12MaxAbs=0, t12MaxOriginMm=0;
    for (const row of rows) {
      const pose = transport.seek(row.time);
      need(pose.held === row.held && pose.index === row.index && pose.u === row.u,'par-time');
      for (const [j,k] of SLOTS.entries()) {
        const expected = objects[j].matrix, computed = row.world[k];
        const error = difference(expected,computed), shift = mm(expected,computed);
        maxAbs = Math.max(maxAbs,error);
        maxOriginMm = Math.max(maxOriginMm,shift);
        if (k === 111) {
          t12MaxAbs = Math.max(t12MaxAbs,error);
          t12MaxOriginMm = Math.max(t12MaxOriginMm,shift);
        }
      }
    }
    need(maxAbs < 1e-11 && maxOriginMm < 1e-8,'par-difference');
    results[label] = {times:rows.length,thorax:rows.length*CHEST.length,lumbar:rows.length*5,
      maxAbs,maxOriginMm,t12MaxAbs,t12MaxOriginMm};
  }
  return {sha256:sha,results};
}

async function main(args) {
  const {directory,replay} = options(args);
  const bytes = await load(directory);
  const source = await createThoraxSource(bytes);
  const input = JSON.parse(bytes);
  const {groups,keySha256,controls} = predict(source,input);
  const reference = replay ? await compare(replay,input.parSha,source,groups) : null;
  return {scope:source.scope,status:source.status,sourceSha256:SOURCE_SHA,clock:CLOCK_SHA,
    builder:input.builder, lp2:input.lp2, c05:input.c05, r5:input.r5, keySha256,
    keys:groups.keys.length, midpoints:groups.midpoints.length, probes:groups.probes.length,
    thoraxSlots:CHEST.length, lumbarSlots:5, shoulderSlots:0, controls, reference,
    registeredFK:source.registeredFK,intermediateFK:source.intermediateFK,seek2BKeys:source.seek2BKeys,
    missing:'shoulder01.coupled/1 frames[].delta.{T,L1,L2,L3,L4,L5}'};
}

try {
  console.log(JSON.stringify(await main(process.argv.slice(2))));
} catch (error) {
  const reason = /^[a-zA-Z0-9-]{1,48}$/.test(error.message) ? error.message : 'invalid-input';
  console.error(JSON.stringify({blocked:true,reason,seek2BKeys:0,registeredFK:0}));
  process.exitCode = 1;
}
