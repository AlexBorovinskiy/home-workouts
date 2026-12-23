// Code-only delta over the existing 23/160 distribution. Resolve only
// the pinned offline module map. Do not execute the HTML or its UI script.
import {registerHooks} from 'node:module';
import {lstatSync,readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {join} from 'node:path';

const paths=new Map([
  ['../../opensim-lab/vendor/three-anatomy.mjs','three'],
  ['../../motion-core/kinematics.mjs','kinematics.mjs'],
  ['../engine-01-a-left-hip/basis.mjs','basis.mjs'],
  ['../engine-01-a-left-knee/left.mjs','left.mjs'],
  ['../engine-01-a-23-preview/distal.mjs','distal.mjs'],
  ['../engine-01-a-nine-preview/nine-format.mjs','nine-format.mjs'],
  ['../engine-01-a-left-preview/chain-view.mjs','chain-view.mjs'],
  ['../engine-01-a-offline-player/archive.mjs','archive.mjs'],
  ['../engine-01-a-offline-player/importer.mjs','importer.mjs']
]);

async function main([flag,dir,...args]) {
  if (flag!=='--preview' || !dir || dir.startsWith('--') || args[2]==='--c05') {
    throw Error('package-arguments');
  }
  const path=join(dir,'preview.html');
  const stat=lstatSync(path,{throwIfNoEntry:false});
  if (!stat?.isFile() || stat.size!==1383969) throw Error('preview-size');
  const bytes=readFileSync(path);
  if (createHash('sha256').update(bytes).digest('hex')!==
    'a89e23c9b93af601f967cbba24a1a91ff1db09765799be45997018f358b6f930') {
    throw Error('preview-identity');
  }
  const text=bytes.toString('utf8').split('<script type="importmap">')[1].split('</script>')[0];
  const {imports}=JSON.parse(text);
  if (![...paths.values()].every(key=>Object.hasOwn(imports,key)) ||
    !Object.values(imports).every(s=>s.startsWith('data:text/javascript;base64,'))) {
    throw Error('preview-modules');
  }
  const hook=registerHooks({
    resolve(spec,context,next) {
      const key=paths.get(spec)??spec;
      if (Object.hasOwn(imports,key)) return {url:imports[key],shortCircuit:true};
      if (!spec.startsWith('node:') && !spec.startsWith('./')) throw Error('preview-modules');
      return next(spec,context);
    }
  });
  try {
    const {run}=await import('./cli.mjs');
    await run(['--drive',join(dir,'nine.profile'),...args]);
  } finally {hook.deregister();}
}

try {await main(process.argv.slice(2));}
catch (e) {
  const reason=/^(?:package|preview)-[a-z]+$/.test(e?.message??'')?e.message:'bundle-or-runtime';
  console.error(JSON.stringify({blocked:true,stage:'package',reason,verdict:null}));
  process.exitCode=1;
}
