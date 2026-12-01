import {chromium} from 'playwright';
import fs from 'node:fs/promises';
import path from 'node:path';
import {ankleImageName} from './ct-ankle-audit.mjs';

const dir=path.resolve(process.argv[2]??'qa-results/ct-ankle/ankle');
const report=JSON.parse(await fs.readFile(path.join(dir,'ct-ankle.json'),'utf8'));
const html='ct-ankle.html';
const names=[html];
for (const [side,row] of Object.entries(report.sides))
  for (const [joint,motion] of Object.entries(row.motions)) {
    if (motion.neutralError>1e-6||motion.maxIndependenceError>1e-6)
      throw Error('CT articulation changed its stationary joints: '+side+'/'+joint);
    for(let i=0;i<motion.rendered.length;i++)
      for(const view of ['side','front'])for(const version of ['before','after'])
        names.push(ankleImageName(side,joint,view,version,i));
  }
await Promise.all(names.map(name=>fs.access(path.join(dir,name))));
const allowed=new Set(names);
const browser=await chromium.launch();
try {
  const page=await browser.newPage({viewport:{width:1150,height:900}});
  const base='http://ct-ankle.local/';
  await page.route(base+'**', route=>{
    const name=new URL(route.request().url()).pathname.slice(1)||html;
    return allowed.has(name)?route.fulfill({path:path.join(dir,name)}):route.fulfill({status:404});
  });
  await page.goto(base);
  for(const side of ['r','l'])for(const joint of ['ankle','subtalar']){
    await page.locator('#side').selectOption(side);
    await page.locator('#joint').selectOption(joint);
    await page.locator('#zero').click();
    if(!(await page.locator('#angle').textContent()).startsWith('0°'))throw Error('Incorrect neutral control');
    await page.locator('#view').selectOption('front');
    await page.locator('#seek').evaluate(slider=>{
      slider.value=slider.max;
      slider.dispatchEvent(new Event('input'));
    });
    await page.waitForFunction(prefix=>['before','after'].every(version=>{
      const image=document.getElementById(version);
      return image.complete&&image.naturalWidth>0&&image.src.split('/').at(-1).startsWith(prefix);
    }), 'ankle-'+side+'-'+joint+'-front-');
  }
  const original=await page.locator('#seek').inputValue();
  await page.locator('#play').click();
  await page.waitForFunction(value=>document.getElementById('seek').value!==value,original);
  await page.locator('#play').click();
  await page.setViewportSize({width:390,height:844});
  if(!await page.locator('#seek').isVisible())throw Error('Ankle timeline is inaccessible on mobile');
  await page.screenshot({path:path.join(dir,'ct-ankle-mobile.png')});
  await fs.writeFile(path.join(dir,'browser-check.json'),JSON.stringify({
    images:names.length-1,browser:'Chromium',
    checked:['both sides','independent joints','zero','angle scrub','synchronized views','play/pause','mobile'],
  },null,2));
} finally {
  await browser.close();
}
