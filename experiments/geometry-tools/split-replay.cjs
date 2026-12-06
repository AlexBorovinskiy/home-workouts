// Offline classic-script splitter; no fetch, no module imports in generated page.
// Run: node split-replay.cjs INPUT_DIR OUTPUT_DIR
const fs=require('node:fs'), path=require('node:path'), assert=require('node:assert/strict');
function split(payload) {
 const {geometry,...meta}=payload;
 assert(Array.isArray(geometry)&&geometry.length);
 assert.equal(new Set(geometry.map(g=>g.id)).size,geometry.length);
 const scripts=geometry.map((g,i)=>({name:'geometry-'+i+'.js',source:'window.CT_REPLAY.geometry.push('+JSON.stringify(g)+');\n'}));
 return [{name:'replay-meta.js',source:'window.CT_REPLAY='+JSON.stringify({...meta,geometry:[]})+';\n'},...scripts];
}
function htmlPatch(html,scripts) {
 const tag='<script defer src="replay-data.js"></script>';
 assert.equal(html.split(tag).length,2);
 return html.replace(tag,scripts.map(s=>'<script defer src="'+s.name+'"></script>').join('\n'));
}
function test(){
 const vm=require('node:vm');
 const payload={schema:'claude-v5d-ct-replay-v1',geometry:[{id:'a',positionsF32LE:'AAAA',positionCount:3},{id:'b',indicesU32LE:'BBBB'}],frames:[{t:0},{t:2,holdUntil:2.5},{t:3}]};
 const scripts=split(payload), ctx={window:{}};
 scripts.forEach(s=>vm.runInNewContext(s.source,ctx));
 assert.deepEqual(JSON.parse(JSON.stringify(ctx.window.CT_REPLAY)),payload);
 const html=htmlPatch('<script defer src="three-offline.js"></script><script defer src="replay-data.js"></script><script defer src="viewer.js"></script>',scripts);
 assert(html.indexOf('geometry-1.js')<html.indexOf('viewer.js'));
 assert.throws(()=>split({...payload,geometry:[payload.geometry[0],payload.geometry[0]]}));
 assert.throws(()=>htmlPatch('',scripts));
 console.log('PASS synthetic roundtrip, ordering, duplicate and missing tag controls');
}
if(require.main===module){
 if(process.argv[2]==='--test') test();
 else {
 const [input,output]=process.argv.slice(2);
 assert(input&&output&&path.resolve(input)!==path.resolve(output));
 assert(!fs.existsSync(output),'output must not exist');
 const raw=fs.readFileSync(path.join(input,'replay-data.js'),'utf8');
 const match=/^window\.CT_REPLAY\s*=\s*([\s\S]+);\s*$/.exec(raw); assert(match);
 const scripts=split(JSON.parse(match[1]));
 const html=htmlPatch(fs.readFileSync(path.join(input,'index.html'),'utf8'),scripts);
 fs.cpSync(input,output,{recursive:true});
 fs.unlinkSync(path.join(output,'replay-data.js'));
 for(const s of scripts) fs.writeFileSync(path.join(output,s.name),s.source,{flag:'wx'});
 fs.writeFileSync(path.join(output,'index.html'),html);
 console.log(JSON.stringify({originalBytes:Buffer.byteLength(raw),largestScriptBytes:Math.max(...scripts.map(s=>Buffer.byteLength(s.source))),totalScriptBytes:scripts.reduce((n,s)=>n+Buffer.byteLength(s.source),0),files:scripts.length}));
 }
}
module.exports={split,htmlPatch};
