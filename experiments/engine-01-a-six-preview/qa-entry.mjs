// Packaged Node 22.16+ runner. Load the exact embedded viewer modules from
// the verified HTML, without extracting files or executing its UI entry point.
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {registerHooks} from 'node:module';

async function start() {
  const page=readFileSync(new URL('preview.html',import.meta.url));
  if (createHash('sha256').update(page).digest('hex')!=='HTML_PIN') throw Error();
  const data=page.toString('utf8').split('<script type="importmap">')[1].split('</script>')[0];
  const {imports}=JSON.parse(data);
  imports['controls.mjs']='CONTROLS_DATA_URL';
  if (!Object.values(imports).every(url=>url.startsWith('data:text/javascript;base64,'))) throw Error();
  const hook=registerHooks({
    resolve(name,context,next) {
      if (Object.hasOwn(imports,name)) return {url:imports[name],shortCircuit:true};
      return next(name,context);
    }
  });
  try {await import('CLI_DATA_URL');}
  finally {hook.deregister();}
}
try {await start();}
catch {
  console.error(JSON.stringify({blocked:true,reason:'bundle-or-runtime',verdict:null}));
  process.exitCode=1;
}
