"""Matched native Play sessions using the unchanged cadence observer."""
from cadence import (PROBE, Quiet, BUILD, ZIP, MANIFEST, HERE, pinned, io, json,
                     platform, sys, tempfile, time, zipfile, partial, ThreadingHTTPServer,
                     Path, Thread, sync_playwright)
from cadence_report import summarize

WAIT=25000
# Observe completion of the initial synchronous show(0), never intercept GL.
WATCH="""(()=>{
 const observer=new MutationObserver(()=>{
   if(typeof getCtReplayState!=='function')return;
   const s=getCtReplayState();
   if(s.drawCalls>0){
     performance.mark('initial-submit');
     console.log('cadence '+JSON.stringify(['initial',performance.now(),s.drawCalls,s.triangles]));
     observer.disconnect();
   }
 });
 observer.observe(document,{subtree:true,childList:true});
})()"""
INFO="""()=>{
 const s=getCtReplayState(), nav=performance.getEntriesByType('navigation')[0];
 return {loadMs:nav.loadEventEnd,domMs:nav.domContentLoadedEventEnd,
    initialSubmittedMs:performance.getEntriesByName('initial-submit')[0]?.startTime,
    nowMs:performance.now(),index:s.index,t:s.playbackTime,playing:s.playing,
    width:innerWidth,height:innerHeight,visibility:document.visibilityState};
}"""

def run(archive,root,mode):
    raw=pinned(archive,ZIP)
    pinned(HERE/'manifest.json',MANIFEST)
    clock=time.monotonic()
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
        with zipfile.ZipFile(io.BytesIO(raw)) as z:z.extractall(tmp)
        server=ThreadingHTTPServer(('127.0.0.1',0),partial(Quiet,directory=tmp))
        Thread(target=server.serve_forever,daemon=True).start()
        origin=f'http://127.0.0.1:{server.server_port}/'
        b=pw.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox','--use-angle=swiftshader','--enable-unsafe-swiftshader'])
        page=b.new_page(viewport={'width':480,'height':480})
        page.route('**/*',lambda r:r.continue_() if r.request.url.startswith(origin) else r.abort())
        page.add_init_script(WATCH)
        def log(row):
            events.append(row)
            print(json.dumps([round((time.monotonic()-clock)*1000,3),row]),file=journal,flush=True)
        def receive(msg):
            if msg.text.startswith('cadence '):log(json.loads(msg.text[8:]))
        page.on('console',receive)
        cdp=page.context.new_cdp_session(page)
        def collect(msg):
            for e in msg['value']:
                n=e['name']
                if n in ('c07s-click','c07s-end','initial-submit','DrawFrame','DirectRenderer::DrawFrame',
                         'Display::FrameDisplayed','FireAnimationFrame','SkiaRenderer::SwapBuffers'):
                    trace.append((n,e['ts'],e.get('dur'),e['pid'],e['tid'],e['ph']))
        cdp.on('Tracing.dataCollected',collect)
        cdp.on('Tracing.tracingComplete',lambda msg:done.append(True))
        for phase in (['cold','repeat'] if mode=='pair' else [mode]):
            events,trace,done=[],[],[]
            with (root/(phase+'.jsonl')).open('x') as journal:
                log(['start',phase])
                cdp.send('Tracing.start',{'categories':'blink.user_timing,devtools.timeline,disabled-by-default-devtools.timeline.frame,benchmark','transferMode':'ReportEvents'})
                if phase=='repeat':
                    page.locator('#standing').click(timeout=60000)
                else:
                    page.goto(origin+'index.html',timeout=90000)
                    page.wait_for_function("typeof getCtReplayState==='function'",timeout=90000)
                ready=page.evaluate(INFO)
                log(['ready',ready])
                assert ready['index']==0 and ready['t']==0 and not ready['playing']
                if phase in ('repeat','settled'):page.wait_for_timeout(WAIT)
                # Additional cold control: avoid synchronizing getParameter before Play.
                if phase=='immediate':
                    query=PROBE[PROBE.index(' const play='):PROBE.index(' const emit=')]
                    probe=PROBE.replace(query,"const play=document.querySelector('#play'), canvas=document.querySelector('canvas'), info={};\n")
                else:
                    probe=PROBE
                info=page.evaluate(probe,True)
                log(['config',BUILD,ZIP,phase,platform.system(),platform.machine(),b.version,info])
                log(['pre',page.evaluate(INFO)])
                page.locator('#play').click(timeout=60000)
                until=time.monotonic()+90
                while not any(r[0]=='end' for r in events) and time.monotonic()<until:
                    page.wait_for_timeout(100)
                if not any(r[0]=='end' for r in events):
                    log(['timeout'])
                    return
                log(['markers',page.evaluate("""()=>performance.getEntriesByName('c07s-click').at(-1).startTime""")])
                page.wait_for_timeout(1200)
                cdp.send('Tracing.end')
                until=time.monotonic()+15
                while not done and time.monotonic()<until:page.wait_for_timeout(100)
                log(['trace',bool(done),trace])
                if phase=='immediate':
                    info=page.evaluate('()=>{'+query+'return info;}')
                    log(['config',BUILD,ZIP,phase,platform.system(),platform.machine(),b.version,info])
        b.close()
        server.shutdown()

if __name__=='__main__':
    archive,folder,mode=sys.argv[1:]
    assert mode in ('pair','settled','immediate')
    root=Path(folder)
    root.mkdir()
    run(Path(archive),root,mode)
