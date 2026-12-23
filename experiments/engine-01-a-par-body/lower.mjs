// Import the unchanged modules delivered with d9d4400e. This is the dependency
// boundary of its offline qa.mjs, without running a UI or a comparison CLI.
import {registerHooks} from 'node:module';
import {lstatSync,readFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {need} from '../engine-01-a-thorax/thorax.mjs';
import {sha} from '../engine-01-a-upper-integration/profile.mjs';

export function read(file,size,hash) {
  const meta=lstatSync(file,{throwIfNoEntry:false});
  need(meta?.isFile() && meta.size===size,'file-size');
  const raw=readFileSync(file);
  need(raw.length===size && (!hash || sha(raw)===hash),'file-digest');
  return raw;
}

const prefix='data:text/javascript;base64,';
async function dependencies(dir) {
  need(lstatSync(dir,{throwIfNoEntry:false})?.isDirectory(),'leg-directory');
  const html=read(resolve(dir,'preview.html'),1501338,
    'f218bedb687b26c19e0a97f74a60a37980ff129389b61444d2f29366035abae7').toString();
  const cli=read(resolve(dir,'qa.mjs'),23047,
    'f6c8eae28414ea4a71699ee0c7d661328299eda8e503907fb8ff50b4a33bb0f7').toString();
  const {imports}=JSON.parse(html.split('<script type="importmap">')[1].split('</script>')[0]);
  for (const name of ['input.mjs','inputs.mjs','producer.mjs']) {
    const chunks=cli.split("imports['"+name+"']='");
    need(chunks.length===2 && !Object.hasOwn(imports,name),'producer-dependency');
    imports[name]=chunks[1].split("'")[0];
  }
  const urls=new Set(Object.values(imports));
  need([...urls].every(url=>url.startsWith(prefix)) &&
    sha(Buffer.from(imports.three.slice(prefix.length),'base64'))===
      '100a695a1f790c119eb782ba37f86ff3fa5aefedda4dfec4b601973b14ba5f66','leg-modules');
  const hook=registerHooks({resolve(name,ctx,next) {
    if (urls.has(ctx.parentURL) && Object.hasOwn(imports,name))
      return {url:imports[name],shortCircuit:true};
    return next(name,ctx);
  }});
  try {
    return await Promise.all(['legs.mjs','producer.mjs','legs-format.mjs','leg-roles.mjs']
      .map(k=>import(imports[k])));
  } finally { hook.deregister(); }
}

const issued=new WeakSet();
export function verifiedLower(source) {
  need(issued.has(source),'lower-source');
  source.checkProfile(source.drive);
}

export async function prepareLower(dir,path) {
  const [legs,producer,format,roles]=await dependencies(dir);
  const {header,offset,start,proof}=format;
  need(proof.producer==='52660aa992b9c9d488b968d9b26e6b4e219cdadf' &&
    proof.lowerBlob==='643b9b0ca99fe01cfcf00577054637bb0aa9ea2f' &&
    proof.lowerSha256==='faeaa581dd84ad8caebdfa7d514c1320e2cf4888076027dd8aaae10220191443' &&
    proof.core==='63a1954bfad0e5ec25b329adfa90b109fb534c81' &&
    proof.axes==='+X forward,+Y up,+Z right' && proof.units==='m' && proof.layout==='column-major',
    'leg-provenance');
  const raw=read(resolve(dir,'legs45.profile'),946256,
    'b42471e606dcbcd92d4ad8ba3df2599700cdd6b7d96a7eb0760ed7c9fecda4de');
  // Same producer guard as the released 45 CLI. Reads only the authenticated
  // lower export, masks its left rows and checks the right factors and clock.
  const {bytes}=await producer.projection(path,raw.subarray(header.length,offset));
  need(bytes.equals(raw.subarray(start)),'lower-projection');
  const drive=await legs.projectProfile(raw);
  legs.checkProfile(drive);
  need(drive.source==='0d1c08dcf3c8336d208c1f86a9765bcae836d5d010bd748915b2c0ac83069388' &&
    drive.binding==='42826b0931a8107caaef2a198bcf0706f061fc2b785ed8910512d80f9f58eb1d' &&
    await roles.checkRoles()===proof.table,'leg-binding');
  const source=Object.freeze({drive,slots:legs.slots,checkProfile:legs.checkProfile,
    proof,added:roles.added});
  issued.add(source);
  return source;
}
