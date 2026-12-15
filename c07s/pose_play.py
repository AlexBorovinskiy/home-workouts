"""Warmed trusted single-pose and Play actions, same page, native clocks."""
import argparse
import io
import json
import platform
import tempfile
import time
import zipfile
from collections import Counter
from functools import partial
from pathlib import Path
from threading import Thread
from http.server import ThreadingHTTPServer

from playwright.sync_api import sync_playwright
from cadence import Quiet
from warm import INFO, WAIT
from repro import BUILD, ZIP, MANIFEST, HERE, pinned

# Native observers. No substitution for viewer code, rAF, timers, GL or Three methods.
WATCH = """id => {
  const button=document.getElementById(id), counter=document.getElementById('counter');
  let live=false, start, raf, timer, frames=[], beats=[];
  const emit=data=>console.log('pose-play '+JSON.stringify(data));
  const ms=()=>performance.now()-start;
  function note(kind){
    const time=ms(), s=getCtReplayState();
    emit([kind,time,s.playbackTime,s.index,s.depthMm,s.drawCalls,s.triangles,s.playing]);
  }
  const updates=new MutationObserver(()=>{if(live)note('update')});
  const labels=new MutationObserver(()=>{
    if(live && id==='play')emit([button.textContent==='Пауза'?'armed':'stop',ms()]);
  });
  updates.observe(counter,{childList:true});
  labels.observe(button,{childList:true});
  function flush(){
    if(frames.length || beats.length)emit(['clocks',frames,beats]);
    frames=[]; beats=[];
  }
  function observe(stamp){
    if(!live)return;
    const wall=ms();
    frames.push([wall,stamp-start]);
    if(frames.length>=60)flush();
    raf=requestAnimationFrame(observe);
  }
  function capture(ev){
    start=performance.now(); live=true;
    performance.mark('pose-start');
    emit(['click',start,ev.isTrusted]);
    timer=setInterval(()=>{
      beats.push(ms());
      if(beats.length>=10)flush();
    },100);
  }
  function after(){
    performance.mark('pose-handler-return');
    emit(['handlerReturn',ms()]);
    raf=requestAnimationFrame(observe);
  }
  button.addEventListener('click',capture,{capture:true,once:true,passive:true});
  button.addEventListener('click',after,{once:true,passive:true});
  return ()=>{
    if(live){
      live=false; cancelAnimationFrame(raf); clearInterval(timer);
      flush(); note('final');
    }
    updates.disconnect(); labels.disconnect();
  };
}"""

CONTEXT="""() => {
 const canvas=document.querySelector('canvas'), gl=canvas.getContext('webgl2');
 const ext=gl.getExtension('WEBGL_debug_renderer_info'), s=getCtReplayState();
 return {renderer:ext&&gl.getParameter(ext.UNMASKED_RENDERER_WEBGL),
   version:gl.getParameter(gl.VERSION),buffer:[gl.drawingBufferWidth,gl.drawingBufferHeight],
   context:gl.getContextAttributes(),view:s.activeView,visible:document.visibilityState,
   viewport:[innerWidth,innerHeight],dpr:devicePixelRatio};
}"""

TRACE_CATEGORIES = ('blink.user_timing,devtools.timeline,disabled-by-default-devtools.timeline.frame,'
                    'benchmark,gpu,disabled-by-default-gpu.service,toplevel')
KEEP = {'pose-start','pose-handler-return','DrawFrame','DirectRenderer::DrawFrame',
        'SkiaRenderer::SwapBuffers','Display::FrameDisplayed','FireAnimationFrame',
        'AnimationFrame::Presentation','FramePresented','EventDispatch','RunTask','ThreadControllerImpl::RunTask'}


class Recorder:
    def __init__(self, page):
        self.cdp=page.context.new_cdp_session(page)
        self.cdp.on('Tracing.dataCollected', self.collect)
        self.cdp.on('Tracing.tracingComplete', lambda msg:self.done.append(True))
        self.page=page

    def collect(self, msg):
        for e in msg['value']:
            n=e['name']
            if n=='thread_name':
                self.names[e['tid']]=e.get('args',{}).get('name','')
            gpu='gpu' in e.get('cat','')
            if gpu:
                self.counts[n]+=1
            dur=e.get('dur',0)
            if n=='EventDispatch' and e.get('args',{}).get('data',{}).get('type')!='click':
                continue
            if n in ('RunTask','ThreadControllerImpl::RunTask') and dur<10000:
                continue
            if n in KEEP or (gpu and dur>=1000):
                self.events.append((n,e['ts'],dur,e['tid'],e['ph']))

    def start(self):
        self.done=[]
        self.events=[]
        self.names={}
        self.counts=Counter()
        self.cdp.send('Tracing.start',{'categories':TRACE_CATEGORIES,'transferMode':'ReportEvents'})

    def end(self,log):
        self.cdp.send('Tracing.end')
        deadline=time.monotonic()+20
        while not self.done and time.monotonic()<deadline:
            self.page.wait_for_timeout(100)
        log(['traceInfo',bool(self.done),self.names,self.counts.most_common(24)])
        log(['trace',self.events])


def run(args):
    raw=pinned(args.zip,ZIP)
    pinned(HERE/'manifest.json',MANIFEST)
    args.folder.mkdir()
    start=time.monotonic()
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            z.extractall(tmp)
        server=ThreadingHTTPServer(('127.0.0.1',0),partial(Quiet,directory=tmp))
        Thread(target=server.serve_forever,daemon=True).start()
        origin=f'http://127.0.0.1:{server.server_port}/'
        b=pw.chromium.launch(
            executable_path='/usr/bin/chromium',
            args=['--no-sandbox','--use-angle=swiftshader','--enable-unsafe-swiftshader'],
        )
        page=b.new_page(viewport={'width':480,'height':480})
        page.route('**/*',lambda r:r.continue_() if r.request.url.startswith(origin) else r.abort())
        page.goto(origin+'index.html',timeout=90000)
        page.wait_for_function("typeof getCtReplayState==='function'",timeout=90000)
        def log(row):
            print(json.dumps([round((time.monotonic()-start)*1000,3),row]),file=journal,flush=True)
        def receive(msg):
            if msg.text.startswith('pose-play '):
                log(json.loads(msg.text[10:]))
        page.on('console',receive)
        recorder=Recorder(page)
        actions=['bottom','play'] if args.first=='bottom' else ['play','bottom']
        # Settle the standing camera and put controls in view, identical for both arms.
        for order,action in enumerate(actions):
            with (args.folder/(action+'.jsonl')).open('x') as journal:
                log(['start',BUILD,ZIP,args.manual,order,action,platform.system(),platform.machine(),b.version])
                if order:
                    page.locator('#standing').click(timeout=60000)
                elif args.manual:
                    # Real pointer click, no drag. Orbit controls clear activeView.
                    before=page.evaluate("getCtReplayState().camera")
                    page.locator('canvas').click(position={'x':24,'y':55},timeout=60000)
                    assert before==page.evaluate("getCtReplayState().camera")
                page.locator('#play').scroll_into_view_if_needed()
                ready=page.evaluate(INFO)
                assert ready['index']==0 and ready['t']==0 and not ready['playing']
                log(['ready',ready['nowMs']])
                page.wait_for_timeout(WAIT)
                ctx=page.evaluate(CONTEXT)
                log(['context',ctx])
                assert ctx['view']==(None if args.manual else 'oblique')
                assert ctx['buffer']==[446,308] and ctx['visible']=='visible'
                end=page.evaluate_handle(WATCH,action)
                recorder.start()
                log(['request',page.evaluate('performance.now()')])
                page.locator('#'+action).click(timeout=60000)
                # Same post-click window for both actions; no GL calls during observation.
                page.wait_for_timeout(25000)
                end.evaluate('fn=>fn()')
                end.dispose()
                recorder.end(log)
                s=page.evaluate("()=>{let s=getCtReplayState();return [s.index,s.playbackTime,s.playing,document.querySelector('canvas').getContext('webgl2').isContextLost()]}")
                log(['end',*s])
                assert s==([240,2,False,False] if action=='bottom' else [480,4.5,False,False])
        b.close()
        server.shutdown()


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('zip',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('first',choices=['bottom','play'])
    p.add_argument('--manual',action='store_true')
    run(p.parse_args())
