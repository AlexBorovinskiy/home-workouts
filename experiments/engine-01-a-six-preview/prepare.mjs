// Local source packaging only. No recording path, replay or precomputed child trajectory.
import {readFileSync,writeFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {Matrix4} from '../../opensim-lab/vendor/three-anatomy.mjs';
import {need,mul} from '../engine-01-a-left-hip/basis.mjs';
import {read,sha} from '../engine-01-a-left-hip/input.mjs';
import {attachment,atlas} from '../engine-01-a-left-fibula/source.mjs';
import {size as oldSize} from '../engine-01-a-left-preview/profile.mjs';
import {header,proof,profileSha,size} from './format.mjs';

export function pack(previous,track) {
  need(arguments.length===2 && previous && track,'source-inputs');
  need(sha(readFileSync(new URL('../engine-01-a-left-fibula/source.mjs',import.meta.url)))===
    '4a6a3b8269bb0e342ba6a2d146ff7b4d6f319bdab9e9d52b65c75ca9a9088b35','mount-source');
  const drive=read(previous,oldSize);
  need(sha(drive)===proof.drive,'previous-drive');
  const mount=attachment(read(track,atlas.bytes));
  need(mount.atlas.blob===proof.atlasBlob && mount.atlas.sha256===proof.atlasSha256 &&
    mount.placementSha256===proof.placementSha256 && mount.equalDonorRecords===true &&
    mount.mountSha256===proof.mountSha256,'attachment-proof');
  // b6fe5262 proves cancellation of the two equal donor placements. Only
  // serialize that exact S I S if its bytes match the bind issued by attachment().
  const S=new Matrix4().makeScale(1,1,-1);
  const bind=Buffer.from(new Float64Array(mul(S,new Matrix4(),S).elements).buffer);
  need(sha(bind)===mount.mountSha256,'attachment-bytes');
  const output=Buffer.concat([Buffer.from(header),drive,bind]);
  need(output.length===size && sha(output)===profileSha,'projection');
  return output;
}

if (process.argv[1] && pathToFileURL(process.argv[1]).href===import.meta.url) {
  try {
    const [a,previous,b,atlas,c,file,...extra]=process.argv.slice(2);
    need(a==='--previous' && b==='--atlas' && c==='--out' && file && !extra.length,'arguments');
    const raw=pack(previous,atlas);
    writeFileSync(file,raw,{flag:'wx',mode:0o600});
    console.log(JSON.stringify({bytes:raw.length,sha256:sha(raw),archiveReads:0}));
  } catch (err) {
    console.error(JSON.stringify({blocked:true,reason:/^[a-z0-9-]+$/.test(err.message)?err.message:'input-or-output'}));
    process.exitCode=1;
  }
}
