// For the private QA delta only. Run beside MANIFEST.json in the extracted
// package. Read the previous 6/160 preview as bytes, never execute its HTML.
import {createHash} from 'node:crypto';
import {lstatSync,mkdirSync,readFileSync,writeFileSync} from 'node:fs';
import {join,resolve} from 'node:path';

const sha=b=>createHash('sha256').update(b).digest('hex');
function check(ok,code) {if (!ok) throw new Error(code);}
function bytes(path) {
  check(lstatSync(path,{throwIfNoEntry:false})?.isFile(),'missing-file');
  return readFileSync(path);
}
function match(b,item) {
  const blob=createHash('sha1').update('blob '+b.length+'\0').update(b).digest('hex');
  check(b.length===item.bytes && sha(b)===item.sha256 && blob===item.blob,'identity');
}

function prepare(folder) {
  check(folder && process.argv.length===3,'six-folder-required');
  const six=resolve(folder), root=import.meta.dirname, run=join(root,'RUN');
  const manifest=JSON.parse(bytes(join(root,'MANIFEST.json')));
  check(manifest.base==='386ad96dde3f9a5cde181a6230133991792050b6' &&
    /^[a-f0-9]{40}$/.test(manifest.commit) && manifest.code.length===23 &&
    new Set(manifest.code.map(r=>r.path)).size===23,'manifest');
  check(lstatSync(run).isDirectory(),'run-folder');
  for (const file of manifest.code) {
    check(/^(experiments\/engine-01-a-[a-z-]+|motion-core)\/[a-z-]+\.mjs$/.test(file.path),'path');
    match(bytes(join(run,file.path)),file);
  }
  const html=bytes(join(six,'preview.html'));
  check(sha(html)==='aae1b29109012aa48c4b3c7a62ffdeb713a32fc0015db7cf16f13cbb9a72f909','html-identity');
  check(sha(bytes(join(six,'six.profile')))==='cd73ee5a4ffd4d2b7182da9562262db782c85347d55a51aac92ece10c31c64c0','profile-identity');
  const {imports}=JSON.parse(html.toString('utf8').split('<script type="importmap">')[1].split('</script>')[0]);
  function embedded(key) {
    const prefix='data:text/javascript;base64,';
    check(imports[key].startsWith(prefix),'module');
    return Buffer.from(imports[key].slice(prefix.length),'base64');
  }
  const raw=JSON.parse(embedded('rigfiles.mjs').toString('utf8').match(/^const raw=(\{[^;]*\});/)[1]);
  const reuse={
    'opensim-lab/vendor/three-anatomy.mjs':embedded('three'),
    'opensim-lab/vendor/THREE-MIT-LICENSE.txt':bytes(join(six,'THREE-MIT-LICENSE.txt')),
    'unified-rig/pelvis-block.json':Buffer.from(raw.weld,'base64'),
    'unified-rig/topology.json':Buffer.from(raw.topology,'base64')
  };
  for (const [name,b] of Object.entries(reuse)) match(b,manifest.reuse.find(r=>r.path===name));
  // Fixed destinations under RUN only. Repeating this step can verify but
  // cannot overwrite a previously prepared file, original preview or profile.
  for (const [name,b] of Object.entries(reuse)) {
    let path=run;
    for (const part of name.split('/').slice(0,-1)) {
      path=join(path,part);
      if (!lstatSync(path,{throwIfNoEntry:false})) mkdirSync(path);
      check(lstatSync(path).isDirectory(),'output-dir');
    }
    path=join(run,name);
    if (!lstatSync(path,{throwIfNoEntry:false})) writeFileSync(path,b,{flag:'wx'});
    check(bytes(path).equals(b),'output-identity');
  }
  console.log(JSON.stringify({commit:manifest.commit,code:manifest.code.length,reused:4,seek2BKeys:0}));
}
try {prepare(process.argv[2]);}
catch (e) {
  const reason=/^[a-z-]+$/.test(e.message)?e.message:'preparation-failed';
  console.error(JSON.stringify({blocked:true,reason}));
  process.exitCode=1;
}
