import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {mkdir,readFile,writeFile} from 'node:fs/promises';
import {join,resolve} from 'node:path';
import {chromium} from 'playwright';

const [atlasDir,bundlePath,outDir]=process.argv.slice(2);
assert(atlasDir&&bundlePath&&outDir,'Pass unpacked atlas folder, rendered script bundle and output folder');
const hash=value=>createHash('sha256').update(value).digest('hex');
const preview='89238d8e1c87b0c94fe23db3c7b277b44e0b4265';
const sourceCommit='a95cfbb52624b94b3d7b365146665fa5660944e3';
const [atlasHtml,trackText,sourceText,script]=await Promise.all([
  readFile(join(atlasDir,'ct-ankle-atlas.html'),'utf8'),
  readFile(join(atlasDir,'ct-ankle-atlas-track.json'),'utf8'),
  readFile(join(atlasDir,'source.json'),'utf8'),
  readFile(bundlePath,'utf8'),
]);
const source=JSON.parse(sourceText);
assert.equal(source.sourceCommit,sourceCommit);
assert.equal(hash(atlasHtml),source.htmlSha256);
assert.equal(hash(trackText),source.trackSha256);
const match=atlasHtml.match(/<script type="application\/json" id="atlas-data">([\s\S]*?)<\/script>/);
assert(match,'Missing native atlas payload');
const atlas=JSON.parse(match[1]);
const track=JSON.parse(trackText);
for(const [side,row] of Object.entries(atlas.sides)){
  for(const [index,mesh] of row.meshes.entries()){
    const data=Buffer.from(mesh.positionsF32LE,'base64');
    assert.equal(data.length,mesh.triangles*3*3*4);
    assert.equal(hash(data),mesh.positionsSha256);
    const {positionsF32LE,...info}=mesh;
    assert.deepEqual(info,track.sides[side].meshes[index]);
  }
  assert.deepEqual(row.motions,track.sides[side].motions);
  assert.deepEqual(row.axes,track.sides[side].axes);
}
await mkdir(outDir,{recursive:true});
const browser=await chromium.launch({
  headless:true,
  ...(process.env.CT_AXIS_CHROMIUM?{executablePath:process.env.CT_AXIS_CHROMIUM}:{}),
  args:['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader'],
});
const manifest={
  atlas:{previewCommit:preview,sourceCommit,htmlSha256:source.htmlSha256,trackSha256:source.trackSha256},
  protocol:'Orthographic projections of registered CT bone meshes; dynamic upstream axis transport uses exact talus deltas',
  units:'metres, +X anterior, +Y superior, +Z anatomical right',
  views:{front:'camera on +X',side:'camera on lateral side (+Z R, -Z L)',inferior:'camera on -Y with +X up'},
  renders:[],
};
const errors=[];
try{
  const page=await browser.newPage({viewport:{width:520,height:520},offline:true});
  page.on('pageerror',error=>errors.push(error.message));
  const url='http://127.0.0.1/__ct_axis_orthographic';
  await page.route(url,route=>route.fulfill({contentType:'text/html',body:
    '<!doctype html><meta charset="utf-8"><style>body{margin:0}canvas{display:block;width:520px;height:520px}</style>'+
    '<canvas id="model"></canvas><script id="atlas-data" type="application/json">'+match[1]+
    '</script><script>'+script.replaceAll('</script','<\\/script')+'</script>',
  }));
  await page.goto(url,{timeout:120_000});
  await page.waitForFunction(()=>window.renderCtAxisView);
  for(const side of ['r','l']){
    const row=atlas.sides[side];
    const endpoints=[
      ['donor-zero','ankle',0],
      ['ankle-min','ankle',row.motions.ankle.range[0]],
      ['ankle-max','ankle',row.motions.ankle.range[1]],
      ['subtalar-min','subtalar',row.motions.subtalar.range[0]],
      ['subtalar-max','subtalar',row.motions.subtalar.range[1]],
    ];
    for(const [poseId,joint,angleDeg] of endpoints)for(const view of Object.keys(manifest.views)){
      const rendered=await page.evaluate(args=>window.renderCtAxisView(...args),[side,joint,angleDeg,view]);
      const name=side+'-'+poseId+'-'+view+'.png';
      const png=await page.screenshot({path:join(outDir,name),timeout:60_000});
      manifest.renders.push({side,poseId,joint,angleDeg,view,file:name,sha256:hash(png),...rendered});
    }
  }
  assert.deepEqual(errors,[]);
}finally{
  await browser.close();
}
await writeFile(resolve(outDir,'source.json'),JSON.stringify(manifest,null,2)+'\n');
console.log('Verified native buffers, 30 orthographic CT mesh views and visible transported axes.');
