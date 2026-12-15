"""Reduce the bounded local journals. Never export the raw CDP event lists."""
import json
import sys
from pathlib import Path
from cadence_report import dist


def ms(x):
    return round(x,3)


def spacing(times):
    spans=[(ms(a),ms(b),ms(b-a)) for a,b in zip([0]+times,times)]
    return dict(samples=len(times),first=ms(times[0]) if times else None,
                last=ms(times[-1]) if times else None,
                intervals=dist([x[2] for x in spans]),
                gapsOver250Ms=[s for s in spans if s[2]>250])


def coverage(gap, tasks):
    """Fraction of an observer gap coincident with the union of long scheduler spans."""
    start, end, duration = gap
    covered = 0
    for a, b, _ in tasks:
        covered += max(0, min(end, b) - max(start, a))
        start = max(start, b)
    return round(100 * covered / duration, 1)


def read(path):
    entries=[]
    for line in path.read_text().splitlines():
        try:
            entries.append(json.loads(line))
        except json.JSONDecodeError:
            break
    def group(kind):
        return [r[1:] for _,r in entries if r[0]==kind]
    meta={r[0]:r[1:] for _,r in entries}
    host={r[0]:t for t,r in entries}
    if 'start' not in meta:
        return {'complete':False}
    build,sha,manual,order,action,system,machine,browser=meta['start']
    result=dict(action=action,order=order,manual=manual,complete='end' in meta,
                build=build,zipSHA256=sha,browser=browser,platform=[system,machine],
                context=meta.get('context',[None])[0])
    if 'click' not in meta:
        return result
    click,trusted=meta['click']
    result.update(trusted=trusted,readyToClickMs=ms(click-meta['ready'][0]),
                  requestToClickMs=ms(click-meta['request'][0]),
                  handlerReturnMs=ms(meta['handlerReturn'][0]) if 'handlerReturn' in meta else None)
    updates=group('update')
    result['updates']=[[ms(t),round(sim,9),i,round(d,6),calls,tri,playing]
                       for t,sim,i,d,calls,tri,playing in updates]
    result['holdUpdates']=sum(2<=r[1]<=2.5 for r in updates) if action=='play' else None
    result['firstPoseMs']=ms(updates[0][0]) if updates else None
    result['lastPoseMs']=ms(updates[-1][0]) if updates else None
    if 'armed' in meta:
        result['playArmedMs']=ms(meta['armed'][0])
    if 'stop' in meta:
        result['playStopMs']=ms(meta['stop'][0])
        result['hostPlayStopMs']=ms(host['stop']-host['click'])
    frames=[x[0] for batch,_ in group('clocks') for x in batch]
    ticks=[x for _,batch in group('clocks') for x in batch]
    result['rafMs']=spacing(frames)
    result['timerMs']=spacing(ticks)
    result['timerTicksInsideRafGaps']=[
        sum(begin<ms(tick)<end for tick in ticks)
        for begin,end,_ in result['rafMs']['gapsOver250Ms']
    ]
    if 'final' in meta:
        end=meta['final'][0]
        result['observationMs']=ms(end)
        result['rafTailMs']=ms(end-frames[-1]) if frames else None
        result['timerTailMs']=ms(end-ticks[-1]) if ticks else None
    if 'end' in meta:
        result['end']=meta['end']
    if 'trace' not in meta:
        return result
    trace=meta['trace'][0]
    complete,names,_=meta['traceInfo']
    marks={n:t for n,t,*_ in trace if n in ('pose-start','pose-handler-return')}
    result['traceComplete']=complete
    if 'pose-start' not in marks:
        return result
    zero=marks['pose-start']
    if 'pose-handler-return' in marks:
        result['traceHandlerMs']=ms((marks['pose-handler-return']-zero)/1000)
    def spans(label, thread, minimum=0):
        return sorted([ms((t-zero)/1000),ms((t+d-zero)/1000),ms(d/1000)]
                      for n,t,d,tid,phase in trace
                      if n==label and phase=='X' and t+d>=zero and d>=1000*minimum
                      and names.get(str(tid))==thread)
    result['clickDispatchMs']=spans('EventDispatch','CrRendererMain')
    result['mainTasksAtLeast10Ms']=spans('ThreadControllerImpl::RunTask','CrRendererMain',10)
    result['mainAnimationCallbackDurationsMs']=dist(
        [d for _,_,d in spans('FireAnimationFrame','CrRendererMain')])
    gpu=spans('Scheduler::RunTask','CrGpuMain',1)
    result['gpuSchedulerAtLeast1Ms']=gpu
    result['webGLAtLeast1Ms']=spans('WebGL','CrGpuMain',1)
    long_tasks=[row for row in gpu if row[2]>=250]
    result['gpuSchedulerAtLeast250Ms']=len(long_tasks)
    result['rafGapGpuTaskOverlapPct']=[coverage(gap,long_tasks)
                                      for gap in result['rafMs']['gapsOver250Ms']]
    for name in ['DrawFrame','DirectRenderer::DrawFrame','SkiaRenderer::SwapBuffers','Display::FrameDisplayed']:
        result[name]=sorted(ms((t-zero)/1000) for n,t,*_ in trace if n==name and t>=zero)
    display=result['Display::FrameDisplayed']
    if display and 'playStopMs' in result:
        result['stopToLastDisplayMs']=ms(display[-1]-result['playStopMs'])
    return result


def report(folders):
    for pair,folder in enumerate(folders,1):
        records=[read(p) for p in folder.glob('*.jsonl')]
        for record in sorted(records,key=lambda r:r.get('order',2)):
            yield dict(pair=pair,**record)


if __name__=='__main__':
    print(json.dumps(list(report(map(Path,sys.argv[1:]))),allow_nan=False,indent=1))
