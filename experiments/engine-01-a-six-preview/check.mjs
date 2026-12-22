// Same two-scene entry in a checkout or in the private package. No DOM or browser.
import {inflateRawSync} from 'node:zlib';
import {lstatSync,readFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {need} from '../engine-01-a-left-hip/basis.mjs';
import {projectProfile,size} from './six.mjs';
import {proof} from './format.mjs';
import {openDemo,openRecording} from './comparison.mjs';
import {audit} from './audit.mjs';
import {controls} from './controls.mjs';

function read(file,n) {
  const stat=lstatSync(file,{throwIfNoEntry:false});
  need(stat?.isFile() && stat.size===n,'file-or-size');
  const raw=readFileSync(file);
  need(raw.length===n,'file-size');
  return raw;
}

async function run(args) {
  let pair;
  if (args.length===1 && args[0]==='--controls') return controls();
  if (args.length===1 && args[0]==='--demo') {
    pair=await openDemo();
  } else {
    const [flag,path,mode,archive]=args;
    const file=s=>s && !s.startsWith('--');
    need(flag==='--drive' && file(path),'profile-required');
    need(args.length===2 || (args.length===4 && mode==='--seek2' &&
      file(archive) && resolve(archive)!==resolve(path)),'arguments');
    const drive=await projectProfile(read(path,size));
    const {frames,...hashes}=drive;
    const sealed={stage:'forecast-frozen',source:proof.source,mount:proof.mountSha256,
      ...hashes,calculatedKeys:frames.length*6,worldSamples:578*6,seek2BKeys:0,registeredFK:0};
    if (!archive) return sealed;
    console.error(JSON.stringify(sealed));
    pair=await openRecording(drive,()=>read(archive,56131164),inflateRawSync);
  }
  try {return await audit(pair);}
  finally {pair.dispose();}
}

try {
  console.log(JSON.stringify(await run(process.argv.slice(2))));
} catch (e) {
  console.error(JSON.stringify({blocked:true,verdict:null,
    reason:/^[a-z0-9-]{1,60}$/.test(e.message)?e.message:'input'}));
  process.exitCode=1;
}
