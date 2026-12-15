"""Native Play timing. Run in the isolated environment described in QA_REPRO.md."""
import io, json, platform, sys, tempfile, time, zipfile
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from playwright.sync_api import sync_playwright
from repro import BUILD, ZIP, MANIFEST, HERE, pinned

PROBE = """detailed => {
 const play=document.querySelector('#play'), canvas=document.querySelector('canvas');
 const gl=canvas.getContext('webgl2'), ext=gl.getExtension('WEBGL_debug_renderer_info');
 const info={renderer:ext&&gl.getParameter(ext.UNMASKED_RENDERER_WEBGL),
             version:gl.getParameter(gl.VERSION),buffer:[gl.drawingBufferWidth,gl.drawingBufferHeight],
             context:gl.getContextAttributes(),visibility:document.visibilityState};
 const emit=a=>console.log('cadence '+JSON.stringify(a));
 let start, running=false, changed=0;
 const elapsed=()=>performance.now()-start;
 const sample=(kind,stamp=null)=>{
   const wall=elapsed(), s=getCtReplayState();
   emit([kind,wall,stamp,s.playbackTime,s.index,s.depthMm,s.drawCalls,s.triangles,changed,s.playing]);
   return s;
 };
 function observer(stamp){
   const s=sample('raf',stamp-start);
   if(s.playing) requestAnimationFrame(observer);
 }
 if(detailed) new MutationObserver(records=>{
   if(!running)return;
   changed+=records.length;
   sample('update');
 }).observe(document.querySelector('#counter'),{childList:true});
 new MutationObserver(()=>{
   if(!running)return;
   if(play.textContent==='Пауза'){emit(['armed',elapsed()]);return;}
   const wall=elapsed();
   performance.mark('c07s-end');
   running=false;
   sample('final');
   emit(['end',wall]);
 }).observe(play,{childList:true});
 play.addEventListener('click',ev=>{
   start=performance.now(); running=true;
   performance.mark('c07s-click');
   emit(['click',0,ev.isTrusted]);
 },{capture:true,once:true});
 // Viewer registered its click listener first. This listener queues an
 // independent native callback after the viewer's own callback.
 if(detailed) play.addEventListener('click',()=>requestAnimationFrame(observer),{once:true});
 canvas.addEventListener('webglcontextlost',()=>emit(['contextLost',elapsed()]));
 return info;
}"""

class Quiet(SimpleHTTPRequestHandler):
    def log_message(self,*args): pass

def run(archive,mode,dest):
    detailed=mode!="base"
    raw=pinned(archive,ZIP)
    pinned(HERE/'manifest.json',MANIFEST)
    start=time.monotonic()
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw, dest.open('x') as journal:
        def log(row):
            print(json.dumps([round((time.monotonic()-start)*1000,3),row]),file=journal,flush=True)
        with zipfile.ZipFile(io.BytesIO(raw)) as z:z.extractall(tmp)
        server=ThreadingHTTPServer(('127.0.0.1',0),partial(Quiet,directory=tmp))
        Thread(target=server.serve_forever,daemon=True).start()
        origin=f'http://127.0.0.1:{server.server_port}/'
        browser=pw.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox','--use-angle=swiftshader','--enable-unsafe-swiftshader'])
        page=browser.new_page(viewport={'width':480,'height':480})
        page.route('**/*',lambda r:r.continue_() if r.request.url.startswith(origin) else r.abort())
        page.goto(origin+'index.html',timeout=90000)
        page.wait_for_function("typeof getCtReplayState==='function'",timeout=90000)
        info=page.evaluate(PROBE,detailed)
        log(['config',BUILD,ZIP,mode,platform.system(),platform.machine(),browser.version,info])
        events=[]
        def receive(msg):
            if msg.text.startswith('cadence '):
                row=json.loads(msg.text[8:])
                events.append(row)
                log(row)
        page.on('console',receive)
        if detailed:
            cdp=page.context.new_cdp_session(page)
            trace=[]
            done=[]
            def collect(msg):
                for e in msg['value']:
                    n=e['name']
                    if n.startswith('c07s-') or any(s in n for s in ('DrawFrame','AnimationFrame','Present','SwapBuffers','CompositeLayers','Commit','FrameDisplayed')):
                        trace.append((n,e['ts'],e.get('dur'),e['pid'],e['tid'],e['ph']))
            cdp.on('Tracing.dataCollected',collect)
            cdp.on('Tracing.tracingComplete',lambda msg:done.append(True))
            cdp.send('Tracing.start',{'categories':'blink.user_timing,devtools.timeline,disabled-by-default-devtools.timeline.frame,benchmark','transferMode':'ReportEvents'})
        log(['clickRequested'])
        page.locator('#play').click(timeout=90000)
        until=time.monotonic()+90
        while not any(r[0]=='end' for r in events) and time.monotonic()<until:
            page.wait_for_timeout(100)
        log(['ended' if any(r[0]=='end' for r in events) else 'timeout'])
        if detailed:
            page.wait_for_timeout(25000 if mode=="tail" else 1200)
            cdp.send('Tracing.end')
            until=time.monotonic()+15
            while not done and time.monotonic()<until:page.wait_for_timeout(100)
            log(['trace',bool(done),trace])
        browser.close()
        server.shutdown()
if __name__=='__main__':
    assert sys.argv[2] in ("base","record","tail")
    run(Path(sys.argv[1]),sys.argv[2],Path(sys.argv[3]))
