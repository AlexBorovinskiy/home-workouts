"""Reduce scalar journals from warm.py. Missing end/trace is not a zero."""
import json,sys
from pathlib import Path
from cadence_report import summarize

def reduce(path):
    r=summarize(path)
    rows={}
    for line in path.read_text().splitlines():
        try:
            host,event=json.loads(line)
        except json.JSONDecodeError:
            break
        rows[event[0]]=event[1:]
    phase=rows.get('start',[path.stem])[0]
    r['phase']=phase
    if 'ready' in rows:
        ready=rows['ready'][0]
        r['initialState']={k:ready[k] for k in ('width','height','visibility','index','t','playing')}
        r['navigationMs']={k:round(ready[k],3) for k in ('loadMs','domMs','initialSubmittedMs','nowMs') if k in ready}
        if 'initial' in rows:r['initialCallsAndTriangles']=rows['initial'][1:]
        if 'pre' in rows:
            r['readyToProbeInstalledMs']=round(rows['pre'][0]['nowMs']-ready['nowMs'],3)
        if 'markers' in rows:
            click=rows['markers'][0]
            r['navigationMs']['click']=round(click,3)
            r['readyToClickMs']=round(click-ready['nowMs'],3)
            r['probeInstalledToClickMs']=round(click-rows['pre'][0]['nowMs'],3)
            r['loadToClickMs']=round(click-ready['loadMs'],3)
    if 'trace' in rows:
        trace=rows['trace'][1]
        marks={n:t for n,t,*_ in trace if n.startswith('c07s-') or n=='initial-submit'}
        if 'c07s-click' in marks:
            ref=marks['c07s-click']
            r['beforeClickMs']={}
            for name in ('DrawFrame','DirectRenderer::DrawFrame','Display::FrameDisplayed','initial-submit'):
                # Include only the interval after the initial scene submission
                # (or reset readiness), not the loading page's own composites.
                origin=marks.get('initial-submit',ref-1000*r.get('readyToClickMs',0))
                r['beforeClickMs'][name]=sorted((t-ref)/1000 for n,t,*_ in trace if n==name and origin<=t<ref)
    return r

if __name__=='__main__':
    result=[]
    for folder in map(Path,sys.argv[1:]):
        for phase in ('cold','repeat','settled','immediate'):
            path=folder/(phase+'.jsonl')
            if path.exists():result.append(reduce(path))
    print(json.dumps(result,indent=1,allow_nan=False))
