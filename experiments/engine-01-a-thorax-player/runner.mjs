// Resolve the same pinned offline modules as the real player. No network loader.
import {readFileSync} from 'node:fs';
import {registerHooks} from 'node:module';
try {
  const {imports}=JSON.parse(readFileSync(0,'utf8'));
  registerHooks({resolve(name,context,next){
    if(Object.hasOwn(imports,name)) return {url:imports[name],shortCircuit:true};
    return next(name,context);
  }});
  const {run}=await import('check.mjs');
  const result=await run(process.argv[2],process.argv.slice(3));
  console.log(JSON.stringify(result));
} catch(e) {
  const reason=/^[a-z0-9-]{1,64}$/.test(e.message)?e.message:'module-or-input';
  console.error(JSON.stringify({blocked:true,reason,verdict:null}));
  process.exitCode=1;
}
