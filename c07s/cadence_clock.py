"""Blank-page scheduling reference only. No ZIP, WebGL, viewer or simulation."""
from playwright.sync_api import sync_playwright
from cadence_report import dist
import json

with sync_playwright() as p:
    b=p.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox','--use-angle=swiftshader','--enable-unsafe-swiftshader'])
    page=b.new_page(viewport={'width':480,'height':480})
    stamps=page.evaluate("""()=>new Promise(resolve=>{
       const times=[], start=performance.now();
       function tick(){
         const elapsed=performance.now()-start;
         times.push(elapsed);
         if(elapsed<4500) requestAnimationFrame(tick); else resolve(times)
       }
       requestAnimationFrame(tick);
    })""")
    print(json.dumps(dict(control='blank page native rAF only',browser=b.version,
                          callbacks=len(stamps),elapsedMs=stamps[-1],
                          gapsMs=dist([round(y-x,3) for x,y in zip(stamps,stamps[1:])])),indent=2))
    b.close()
