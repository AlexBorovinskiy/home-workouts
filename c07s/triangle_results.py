"""Validate all four completed native-click journals before emitting public scalars."""
import json
import sys
from pathlib import Path

from triangle_cost import BUILD, DISPLAY, HERE, MANIFEST, PLAN, TARGET, VIEWER, WAIT, ZIP, ms, read, require


def summarize(path, n, arm):
    events = {}
    for line in path.read_text().splitlines():
        _, (name, *values) = json.loads(line)
        if name != 'clocks':
            require(name not in events, 'Duplicate '+name)
            events[name] = values
    require(events['complete'] == [arm, 200, 17], 'Order or entry')
    r = read(path)
    require(r['build'] == BUILD and r['zipSHA256'] == ZIP and r['manual'] and r['order'] == n
            and r['action'] == 'bottom' and r['trusted'] and r['end'] == [240,2,False,False]
            and r['readyToClickMs'] >= WAIT and r['observationMs'] >= WAIT
            and r['traceComplete'] and r['DrawFrame'] and r[DISPLAY] and r['rafMs']['samples'],
            'Missing timing, entry or trace')
    ref = next(x for x in json.loads((HERE/'pose-play-results.json').read_text())
               if x['manual'] and x['action'] == 'bottom')
    common = {k:r[k] for k in ('context','browser','platform')}
    require(common == {k:ref[k] for k in common}, 'Context mismatch')
    d, checks = events['draw'][0], events['checks'][0]
    require(d['restored'] and (d['changed'],d['triangles']) == TARGET[arm]
            and d['renders'] == d['frameDelta'] == 1 and d['draws'] == 161 and d['lines'] == 50,
            'Draw or restoration mismatch')
    require(not any(checks['maxAbs'].values()) and checks['poseValues'] == 2560
            and not r.get('playStopMs') and len(r['updates']) == 1, 'State or action count')
    update = r['updates'][0]
    target = ref['updates'][0].copy()
    target[5] = d['triangles']
    require(update[1:] == target[1:] and events['final'][1:] == events['update'][1:],
            'Unexpected UI result')
    common.update(controls=checks, bottomDepthMm=update[3])
    row = dict(run=n, arm=arm, **d, trusted=r['trusted'], traceComplete=r['traceComplete'],
               readyToClickMs=r['readyToClickMs'], handlerMs=r['handlerReturnMs'],
               poseUpdateMs=update[0], observationMs=r['observationMs'],
               firstRafMs=r['rafMs']['first'], rafIntervalsMs=r['rafMs']['intervals'],
               gapsOver250Ms=r['rafMs']['gapsOver250Ms'],
               longSchedulerMs=[s for s in r['gpuSchedulerAtLeast1Ms'] if s[2]>=250],
               overlapPct=r['rafGapGpuTaskOverlapPct'], drawFrameMs=r['DrawFrame'],
               displayEventMs=r[DISPLAY])
    return common, row


def report(root):
    marker = root/'complete'
    require(marker.is_file() and marker.read_text().strip()==PLAN, 'Incomplete ABBA')
    trials = [summarize(root/f'{i}.jsonl', i, arm) for i,arm in enumerate(PLAN,1)]
    common = trials[0][0]
    require(all(ctx == common for ctx,_ in trials), 'Unmatched controls')
    rows = [r for _,r in trials]
    changes = []
    for a,b in [(rows[0],rows[1]), (rows[3],rows[2])]:
        x,y = [r['rafIntervalsMs']['maximum'] for r in (a,b)]
        changes.append(dict(A=a['run'], B=b['run'], maxGapMs=ms(y-x), maxGapPct=ms(100*(y/x-1)),
                            lastDisplayMs=ms(b['displayEventMs'][-1]-a['displayEventMs'][-1])))
    return dict(build=BUILD, zipSHA256=ZIP, manifestSHA256=MANIFEST, viewerSHA256=VIEWER,
                order=PLAN, matched=True, shared=common, runs=rows, BminusA=changes)


if __name__ == '__main__':
    try:
        print(json.dumps(report(Path(sys.argv[1])), allow_nan=False, indent=1))
    except (OSError, ValueError, KeyError, IndexError, TypeError, SystemExit) as e:
        raise SystemExit(f'BLOCKED — {e}') from e
