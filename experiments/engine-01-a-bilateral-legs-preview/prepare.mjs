// Checkout-only reconstruction of the compact input. No recording path.
import {readFileSync,writeFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {Matrix4} from '../../opensim-lab/vendor/three-anatomy.mjs';
import {need,inverse,error} from '../engine-01-a-left-hip/basis.mjs';
import {read,sha} from '../engine-01-a-left-hip/input.mjs';
import {atlas,attachment} from '../engine-01-a-left-fibula/source.mjs';
import {header,proof,size,profileSha} from './legs-format.mjs';
import {projection} from './producer.mjs';
import {projectProfile} from './legs.mjs';

function fixedMount(path) {
  const source=new URL('../engine-01-a-left-fibula/source.mjs',import.meta.url);
  need(sha(readFileSync(source))==='4a6a3b8269bb0e342ba6a2d146ff7b4d6f319bdab9e9d52b65c75ca9a9088b35',
    'atlas-reader');
  const raw=read(path,atlas.bytes);
  // Reuse the checked donor identity, placement and equality proof only.
  // Read the RIGHT records directly. No left attachment is passed through.
  const cert=attachment(raw);
  need(atlas.commit===proof.atlas && atlas.blob===proof.atlasBlob && atlas.sha256===proof.atlasSha256 &&
    cert.placementSha256===proof.placement && cert.equalDonorRecords,'atlas-source');
  const [t,f]=JSON.parse(raw).sides.r.motions.ankle.frames.find(k=>k.angle===0).matrices;
  const I=new Matrix4();
  need(t.every((x,j)=>Object.is(x,f[j])) &&
    error(inverse(new Matrix4().fromArray(t)).multiply(new Matrix4().fromArray(f)),I)<1e-12,
    'right-mount');
  // Cancel identical columns exactly, without baking inverse round-off.
  const bytes=Buffer.from(new Float64Array(I.elements).buffer);
  need(sha(bytes)===proof.mount,'mount-identity');
  return bytes;
}

try {
  const args=process.argv.slice(2);
  const [a,prior,b,atlasPath,c,lower,d,out]=args;
  const paths=[prior,atlasPath,lower,out];
  need(args.length===8 && a==='--previous' && b==='--atlas' && c==='--lower' && d==='--out' &&
    paths.every(p=>p && !p.startsWith('--')) && new Set(paths.map(p=>resolve(p))).size===4,'arguments');
  const previous=read(prior,proof.previousSize), mount=fixedMount(atlasPath);
  const {bytes,variation,fixedResidual}=await projection(lower,previous);
  const raw=Buffer.concat([Buffer.from(header),previous,mount,bytes]);
  need(raw.length===size && sha(raw)===profileSha,'profile-layout');
  const drive=await projectProfile(raw);
  writeFileSync(out,raw,{flag:'wx',mode:0o600});
  need(read(out,size).equals(raw),'profile-readback');
  console.log(JSON.stringify({size,sha:drive.sha,keys:drive.keys,samples:drive.samples,
    oldKeys:drive.oldKeys,oldSamples:drive.oldSamples,addedKeys:drive.addedKeys,
    addedSamples:drive.addedSamples,variation,fixedResidual,seek2BKeys:0}));
} catch (e) {
  console.error(JSON.stringify({blocked:true,reason:/^[a-z0-9-]{1,48}$/.test(e.message)?e.message:'input-or-output'}));
  process.exitCode=1;
}
