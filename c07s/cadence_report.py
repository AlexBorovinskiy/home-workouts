"""Summarize event journals, including runs interrupted by the outer timeout."""
from pathlib import Path
import json,sys,statistics,math

def dist(values):
    if not values:return None
    v=sorted(values)
    return dict(count=len(v),minimum=v[0],median=statistics.median(v),
                p95=v[math.ceil(.95*len(v))-1],maximum=v[-1])

def summarize(path):
    entries=[]
    for line in Path(path).read_text().splitlines():
        try:entries.append(json.loads(line))
        except json.JSONDecodeError:break
    def group(kind):return [r for _,r in entries if r[0]==kind]
    one={r[0]:r for _,r in entries}
    host={r[0]:t for t,r in entries}
    report=dict(config=one.get('config',[])[1:],completed='end' in one,contextLost='contextLost' in one)
    if 'click' not in one:return report
    report.update(trustedClick=one['click'][2],armedMs=one.get('armed',[None,None])[1])
    if 'end' in one:
        report.update(clickToEndMs=one['end'][1],hostReceiptDeltaMs=round(host['end']-host['click'],3),
                      endPlaybackTime=one['final'][3])
    updates=group('update')
    raf=group('raf')
    report['observerRafCount']=len(raf)
    if raf:
        report['rafWallGapsMs']=dist([round(b[1]-a[1],3) for a,b in zip(raf,raf[1:])])
    if updates:
        report['updates']=[[round(r[1],3),r[3],r[4],r[5],r[6],r[7]] for r in updates]
        report['observerRaf']=[[round(r[1],3),round(r[2],3),r[3]] for r in raf]
        report['progressSteps']=len(updates)
        report['firstUpdateMs']=round(updates[0][1],3)
        report['lastUpdateMs']=round(updates[-1][1],3)
        gaps=[(round(b[1]-a[1],3),round(b[3]-a[3],7),a[3],b[3],max(0,b[4]-a[4]-1))
              for a,b in zip([['start',0,None,0,0]]+updates,updates)]
        report['wallStepsMs']=dist([g[0] for g in gaps])
        report['simulationStepsS']=dist([g[1] for g in gaps])
        report['longestWallStep']=max(gaps)
        report['largestTimeJump']=max(gaps,key=lambda g:g[1])
        report['skippedInteriorKeys']=sum(g[4] for g in gaps)
        report['windowCounts']={f'{a}-{b}':sum(a<=r[3]<=b for r in updates)
                                for a,b in [(.75,.77),(1.8,2),(2,2.5),(2.5,2.7),(3.73,3.75)]}
        report['holdRafSamples']=sum(2<=r[3]<=2.5 for r in raf)
    if 'trace' in one:
        _,complete,tr=one['trace']
        report['traceComplete']=complete
        marks={n:t for n,t,*_ in tr if n.startswith('c07s-')}
        if 'c07s-click' in marks:
            start=marks['c07s-click']
            end=marks.get('c07s-end',float('inf'))
            kinds=['FireAnimationFrame','DrawFrame','DirectRenderer::DrawFrame','SkiaRenderer::SwapBuffers',
                   'AnimationFrame::Presentation','Display::FrameDisplayed','FramePresented']
            for label,inside in [('duringClickToEnd',True),('afterEnd',False)]:
                report[label]={n:sorted((t-start)/1000 for name,t,*_ in tr
                                    if name==n and t>=start and (t<=end)==inside) for n in kinds}
            display=report['duringClickToEnd']['Display::FrameDisplayed']
            report['displayGapsMs']=dist([round(b-a,3) for a,b in zip(display,display[1:])])
            if 'c07s-end' in marks:report['traceDurationMs']=(end-start)/1000
    return report

if __name__=='__main__':
    print(json.dumps([summarize(p) for p in sys.argv[1:]],indent=1,allow_nan=False))
