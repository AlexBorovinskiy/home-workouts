import fs from 'node:fs/promises';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
import {createSoftContactPlayer} from './ct-soft-contact-player.mjs';

export async function checkSoftContactPlayer(browser,directory) {
  const page=await browser.newPage({viewport:{width:1170,height:940}});
  const playerUrl='http://127.0.0.1/__soft_contact_demo/';
  const errors=[];
  page.on('pageerror',error=>errors.push(error.message));
  try {
    await page.route(playerUrl+'*',route=>{
      const filename=new URL(route.request().url()).pathname.split('/').at(-1);
      if(!filename)return route.fulfill({path:path.join(directory,'soft-contact-stance.html')});
      return /^[a-z0-9-]+\.jpg$/.test(filename)?
        route.fulfill({path:path.join(directory,filename)}):route.abort();
    });
    await page.goto(playerUrl);
    await page.bringToFront();
    const imagesLoaded=()=>page.waitForFunction(()=>['bone','shell'].every(id=>{
      const image=document.getElementById(id);
      return image.complete&&image.naturalWidth>0;
    }));
    await imagesLoaded();
    await page.locator('#view').selectOption('sole');
    await page.locator('#mode').selectOption('unloaded');
    await imagesLoaded();
    if(!/unloaded-sole\.jpg$/.test(await page.locator('#shell').getAttribute('src'))||
        await page.locator('#values tr').count()!==6)throw Error('Incomplete soft-contact comparison controls');
    const play=page.getByRole('button',{name:'Показать фазы приседа'});
    await play.press('Space');
    await page.waitForFunction(()=>document.getElementById('pose').value==='squat-mid-descent');
    await page.getByRole('button',{name:'Пауза'}).press('Space');
    await page.locator('#pose').selectOption('squat-bottom');
    await page.locator('#view').selectOption('side');
    await imagesLoaded();
    await page.screenshot({path:path.join(directory,'browser-preview.jpg'),type:'jpeg'});
    const motion=page.getByRole('button',{name:'Показать пробный цикл'});
    if(await motion.isVisible()){
      await motion.press('Space');
      await page.waitForFunction(()=>document.getElementById('pose').value==='motion-return');
      await imagesLoaded();
    }
    await page.setViewportSize({width:390,height:844});
    if(await page.evaluate(()=>document.documentElement.scrollWidth>window.innerWidth))
      throw Error('Soft-contact demo overflows the mobile viewport');
    if(errors.length)throw Error('Soft-contact browser: '+errors.join('; '));
  } finally {
    await page.close();
  }
}

if(process.argv[1]&&pathToFileURL(path.resolve(process.argv[1])).href===import.meta.url){
  const [argument]=process.argv.slice(2);
  if(!argument)throw Error('Pass the directory containing the captured soft-contact report and JPEGs');
  const directory=path.resolve(argument);
  const report=JSON.parse(await fs.readFile(path.join(directory,'soft-contact-stance.json'),'utf8'));
  await fs.writeFile(path.join(directory,'soft-contact-stance.html'),createSoftContactPlayer(report));
  const {chromium}=await import('playwright');
  const browser=await chromium.launch({headless:true});
  try {await checkSoftContactPlayer(browser,directory);}
  finally {await browser.close();}
  console.log('Verified the recovered player with its actual captured CT poses.');
}
