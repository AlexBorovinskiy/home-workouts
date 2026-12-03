import assert from 'node:assert/strict';
import {readFile,writeFile} from 'node:fs/promises';
import {join} from 'node:path';
import {chromium} from 'playwright';

const [folder]=process.argv.slice(2);
const url='http://127.0.0.1/__ct_ankle_atlas';
const input=JSON.parse(await readFile(join(folder,'ct-ankle-atlas-track.json'),'utf8'));
const browser=await chromium.launch({headless:true,args:['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader']});
const page=await browser.newPage({viewport:{width:1180,height:890},offline:true});
const errors=[];
page.on('pageerror',error=>errors.push(error.message));
const state=()=>page.evaluate(()=>window.__ctAnkleAtlas.state());
try{
  await page.route(url,route=>route.fulfill({path:join(folder,'ct-ankle-atlas.html'),contentType:'text/html'}));
  await page.goto(url,{timeout:120_000});
  await page.waitForFunction(()=>window.__ctAnkleAtlas || !document.getElementById('error').hidden);
  assert(await page.locator('#error').isHidden(),await page.locator('#error').textContent());
  assert.equal((await state()).meshCount,4);
  const seek=page.locator('#seek');
  const right=input.sides.r.motions.ankle.frames;
  assert.deepEqual((await state()).matrices,right.find(frame=>frame.angle===0).matrices);
  await seek.press('End');
  assert.deepEqual((await state()).matrices,right.at(-1).matrices);
  assert.equal(await page.locator('#hits').innerText(),'0');
  await page.locator('[data-view="front"]').press('Space');
  const front=await state();
  await page.locator('[data-view="side"]').press('Space');
  const side=await state();
  assert.notDeepEqual(front.camera,side.camera);
  const canvas=await page.locator('#model').boundingBox();
  await page.mouse.move(canvas.x+canvas.width*.5,canvas.y+canvas.height*.52);
  await page.mouse.down();
  await page.mouse.move(canvas.x+canvas.width*.54,canvas.y+canvas.height*.58,{steps:5});
  await page.mouse.up();
  const free=await state();
  assert.equal(free.view,'free');
  assert.notDeepEqual(side.camera,free.camera);
  await page.locator('#axes').uncheck();
  assert.equal((await state()).axisVisible,false);
  await page.locator('#axes').check();
  assert.equal((await state()).axisVisible,true);
  await page.locator('[data-view="oblique"]').press('Space');
  await page.screenshot({path:join(folder,'ankle-atlas-right.png')});

  await page.locator('#side').selectOption('l');
  await page.locator('#joint').selectOption('subtalar');
  const left=input.sides.l.motions.subtalar.frames;
  assert.deepEqual((await state()).matrices,left.find(frame=>frame.angle===0).matrices);
  await seek.press('Home');
  assert.deepEqual((await state()).matrices,left[0].matrices);
  await page.locator('#play').press('Space');
  await page.waitForFunction(()=>window.__ctAnkleAtlas.state().index>2);
  await page.locator('#play').press('Space');
  assert.equal((await state()).playing,false);
  await page.locator('#reset').press('Space');
  assert.deepEqual((await state()).matrices,left.find(frame=>frame.angle===0).matrices);
  await seek.press('End');
  await page.locator('[data-view="oblique"]').press('Space');
  await page.screenshot({path:join(folder,'ankle-atlas-left-subtalar.png')});
  await page.setViewportSize({width:390,height:844});
  await page.waitForFunction(()=>document.querySelector('.stage').clientWidth<390);
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
  assert.deepEqual(errors,[]);
  await writeFile(join(folder,'browser-check.json'),JSON.stringify({
    checks:['offline WebGL','bilateral native meshes','quarter-degree endpoint matrices','preset camera and pointer orbit',
      'axis visibility','play, pause and donor zero','mobile width'],
  },null,2));
}finally{await browser.close();}
