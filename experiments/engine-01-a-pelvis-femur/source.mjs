// Opt-in Node integration. No player import path and no parameter for B or a world track.
import {execFileSync} from 'node:child_process';
import {lstatSync, readFileSync} from 'node:fs';
import {resolve} from 'node:path';
import * as T from '../../opensim-lab/vendor/three-anatomy.mjs';
import {clockDigest, digest} from '../engine-01-a-offline-player/archive.mjs';
import {worldPlayback} from '../engine-01-a-offline-player/importer.mjs';
import {profileSource} from '../engine-01-a-offline-player/sacrum.mjs';
import {donorLink, need} from './body.mjs';

const pins = {
  './bridge.py':'6c0d9f1858636d1ee568ffd2d87b61afd941475c8a6ddc8d385b631835445799',
  '../engine-01-a-c05-witness/donor.py':'bb6d8d741a0194527d4bf2360a8891fd4deb8e2cedb72b62738b33a7d642fff2',
  '../engine-01-a-c05-witness/witness.py':'5919d3f6c8d4e13b12f08f89bbf780e0b15ef0b285a0043d078aa852cbb0ae1d',
  '../engine-01-a-buffer-binding/binding.py':'e616fd382aba9006b6c28f8449faa26b0bfa9fd25dc6019f03cdef016adddc85',
  '../engine-01-a-offline-player/sacrum.mjs':'f5078417ed8c23a812b665907e6befff1da21546cc4bdb7e2e1041ab8d795171',
  '../engine-01-a-offline-player/weld.mjs':'392dcfc485b1513c14e153ffe91f25a49a5a1f13f8195aacd7455cd65cc0290d',
  '../engine-01-a-offline-player/importer.mjs':'3c52c974d92d147df28d64621563199cda345bdc5764d309b9ca1e705f11d9af',
  '../engine-01-a-offline-player/archive.mjs':'64a908b5290715dbe87f3d6559a663e13ca5dd916b83e333b576790192abb8f0',
  '../engine-01-a-offline-player/rigfiles.mjs':'00fc10afcd7f42fc0aa30846cffc8f1816a4ad4596ce4f06e18e303040247737',
  '../../motion-core/kinematics.mjs':'a5f3b7394efb4d3a91ca58b4060ab7b768ec623483bf53b103f3715d6759442b',
  '../../opensim-lab/vendor/three-anatomy.mjs':'100a695a1f790c119eb782ba37f86ff3fa5aefedda4dfec4b601973b14ba5f66'
};
const clocks = {
  synthetic:'c3b12972dacccee7ee48d89213d8459abfd3295ffd2db92bba4a150be78178e4',
  producer:'b77da7556469667d4b1221ef7d1b88c0cb2758b0534754010e0dd5ed893dfeb3'
};

export const boundary = Object.freeze({status:'unregistered', sampling:'exact-keys-only', root:'UNKNOWN', N128:'UNKNOWN',
  parent19:'UNKNOWN', anatomicalFrame:'UNKNOWN', registeredFK:0, intermediateFK:0,
  seek2Archives:0, renderedMeshes:0, verdict:null});

const pipe = "import runpy,sys;sys.stdout.buffer.write(runpy.run_path('bridge.py')['pipe'](*sys.argv[1:]))";

async function checkPins() {
  for (const [path,hash] of Object.entries(pins)) {
    need(await digest(readFileSync(new URL(path,import.meta.url))) === hash, 'dependency-version');
  }
}

function readBridge(mode, directory, paths=[], input) {
  let raw;
  try {
    const args = ['-I','-B','-c',pipe,mode,directory ? resolve(directory) : '', ...paths.map(p=>resolve(p))];
    raw = execFileSync('python3', args, {cwd:import.meta.dirname, input,
      stdio:['pipe','pipe','pipe'], maxBuffer:1<<20, timeout:60000});
  } catch (err) {
    const code = err.stderr?.toString().trim();
    throw new Error(/^[a-z0-9-]{1,48}$/.test(code ?? '') ? code : 'bridge-unavailable');
  }
  return JSON.parse(raw);
}

function link(data, synthetic) {
  const {pelvisRest, femurRest, p, f, c, ct} = data;
  need(ct === (synthetic ? 'synthetic' :
    '99ac7d7d833c44c13928aac85d27ff9295f8c6a5bcc0a31202019290ab5d2cbc'), 'ct-source');
  return donorLink({parent:'pelvis', child:'femur_r', side:'r', units:'m',
    axes:'+X forward,+Y up,+Z right', layout:'column-major', pelvisRest, femurRest, p, f, c});
}

export async function publicCheck(directory) {
  await checkPins();
  const data = readBridge('public',directory);
  link(data,false); // Validate the CT points in the donor bind. Never request a time or pose.
  const clock = await clockDigest(data.clock);
  need(clock === clocks.producer, 'clock');
  return {...boundary, scope:'public-donor-only', ctLiteralAndLocals:true, originalCTReportRehashed:false,
    clock, clockRows:data.clock.length,
    computedKeys:0, required:['verified-subset-profile','author-factors','approved-body-map']};
}

// Only this isolated synthetic oracle may contain expected poses.
export async function syntheticOracle(directory) {
  await checkPins();
  return readBridge('oracle',directory);
}

function validArgs(options) {
  const {mode,adapterDir} = options;
  need(mode === 'producer' || mode === 'synthetic', 'mode');
  const args = mode === 'producer' ? ['profile','factors','sourceDir'] : [];
  if (adapterDir !== undefined) args.push('adapterDir');
  for (const name of args) need(typeof options[name] === 'string' && options[name].length, 'missing-' + name.toLowerCase());
  need(Object.getPrototypeOf(options) === Object.prototype && Reflect.ownKeys(options).length === args.length+1 &&
    ['mode',...args].every(k=>Object.hasOwn(options,k)), 'competing-source');
}

export async function createHipSource(options) {
  need(arguments.length === 1 && options, 'one-source');
  validArgs(options);
  const {mode,adapterDir,profile,factors,sourceDir} = options;
  await checkPins();
  const demo = mode === 'synthetic';
  let upstream, data;
  if (demo) {
    data = readBridge(mode,adapterDir);
  } else {
    const stat = lstatSync(profile,{throwIfNoEntry:false});
    need(stat?.isFile() && stat.size === 95275, 'profile-file');
    const bytes = readFileSync(profile);
    upstream = await profileSource('seek2',bytes);
    need(upstream.provenance.scope === 'verified-subset' && upstream.sequence === 'pronation', 'pelvis-source');
    // Exact, original second line. Preserve Python number spelling for the producer clock check.
    data = readBridge(mode,adapterDir,[factors,sourceDir],bytes.subarray(bytes.indexOf(10)+1));
  }
  const {clock,rotation,centers,sideChange,syntheticParent} = data;
  const stamp = await clockDigest(clock);
  need(stamp === clocks[mode] && clock.length === 571 && clock[285].holdUntil === 2.5 &&
    [rotation,centers,sideChange].every(group=>group.length === clock.length), 'clock');
  need(demo ? syntheticParent?.length === clock.length :
    !Object.hasOwn(data,'syntheticParent') && await clockDigest(upstream.clock) === stamp, 'parent-source');
  const compose = link(data,demo);
  // Same hold-aware lookup as the real profile, without any world rows.
  const timeline = demo ? worldPlayback(T,[],clock) : null;
  const times = Object.freeze(clock.map(row=>row.t));
  const indices = new Map(times.map((t,i)=>[t,i]));
  const samples = new WeakMap(), solutions = new WeakMap();

  function sample(time) {
    need(arguments.length === 1, 'competing-source');
    need(Number.isFinite(time) && time >= 0 && time <= times.at(-1), 'time-range');
    // No nearest key or held-key aliases. Only the lower producer's exact times.
    const index = indices.get(time);
    need(index !== undefined, 'not-exact-key');
    const frame = demo ? {pose:timeline.seek(time)} : upstream.sample(time);
    const {pose} = frame;
    need(pose.time === time && pose.index === index && pose.held === (index === 285) &&
      pose.u === 0 && pose.depth === clock[index].pelvisDropMm, 'parent-clock');
    const pelvisWorld = demo ? new T.Matrix4().fromArray(syntheticParent[index]) :
      upstream.solve(frame,time).pelvis; // actual body, never slot 127/128
    const key = Object.freeze({index,time,held:pose.held});
    samples.set(key,{pelvisWorld, rotation:rotation[index], sideChange:sideChange[index], center:centers[index]});
    return key;
  }

  function solve(key, time) {
    need(arguments.length === 2 && samples.has(key), 'unissued-source');
    need(key.time === time, 'time-desync');
    const solution = Object.freeze({key,...compose(samples.get(key))});
    solutions.set(solution,key);
    return solution;
  }

  function verify(solution, key, time) {
    need(arguments.length === 3 && samples.has(key) && solutions.get(solution) === key &&
      key.time === time, 'pose-substitution');
    return solution;
  }

  return Object.freeze({...boundary, mode, times, clock:stamp, sample, solve, verify});
}
