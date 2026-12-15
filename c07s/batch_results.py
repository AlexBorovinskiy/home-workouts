"""Reduce render_batch journals to scalar evidence, including interrupted runs."""
import argparse
import json
from pathlib import Path

from pose_summary import ms, read
from render_batch import BUILD, ZIP, MANIFEST, VIEWER, PLAN


def events(path):
    rows = {}
    for line in path.read_text().splitlines():
        try:
            _, row = json.loads(line)
        except json.JSONDecodeError:
            break
        if row[0] in ('arm', 'counts', 'checks'):
            rows[row[0]] = row[1:]
    return rows


def single_submission(action, through, total):
    """Bottom has one total submission. For Play cover click through first pose."""
    return bool(through) and through[0] == 1 and (action == 'play' or total == 1)


def summarize(path, pair, arm, order, action):
    result = dict(pair=pair, arm=arm, order=order, action=action, complete=False)
    if not path.exists():
        return result, None
    aux = events(path)
    r = read(path)
    if 'arm' not in aux:
        return result, None
    common = dict(browser=r['browser'], platform=r['platform'], context=r['context'])
    result.update(viewerHash=aux['arm'][1], updates=r.get('updates', []))
    for key in ('trusted', 'readyToClickMs', 'handlerReturnMs', 'firstPoseMs', 'playStopMs',
                'hostPlayStopMs', 'holdUpdates', 'observationMs', 'traceComplete',
                'DrawFrame', 'SkiaRenderer::SwapBuffers', 'Display::FrameDisplayed',
                'stopToLastDisplayMs', 'end'):
        if key in r:
            result[key] = r[key]
    if 'rafMs' in r:
        result['rafIntervalsMs'] = r['rafMs']['intervals']
        result['rafGapsOver250Ms'] = r['rafMs']['gapsOver250Ms']
        result['timerTicksInsideGaps'] = r['timerTicksInsideRafGaps']
        if 'playStopMs' in r:
            # Clip long observer intervals at the button reset. These are
            # portions of the original gaps, not additional callbacks.
            stop = r['playStopMs']
            result['longGapPartsMs'] = [
                [ms(max(0, min(stop, b)-a)), ms(max(0, b-max(stop, a)))]
                for a, b, _ in result['rafGapsOver250Ms']
            ]
    if 'gpuSchedulerAtLeast1Ms' in r:
        result['longGpuSchedulerMs'] = [s for s in r['gpuSchedulerAtLeast1Ms'] if s[2] >= 250]
    if 'counts' not in aux or 'checks' not in aux:
        return result, common
    c = aux['counts'][0]
    calls = c['calls']
    through = c['throughUpdates']
    complete_calls = all(end is not None and end >= start for start, end, *_ in calls)
    first_tick = next((row[2] for row in calls if row[2] > 0), None)
    result['render'] = dict(
        click=c['clickCalls'], throughUpdates=through, helper=c['helpers'],
        renderer=len(calls), threeFrameDelta=c['threeFrames'], suppressed=c['skipped'],
        firstChangedTick=first_tick,
        atFirstChangedTick=sum(row[2] == first_tick for row in calls) if first_tick else None,
        singleSubmission=single_submission(action, through, len(calls)),
        calls=[[ms(a), ms(b) if b is not None else None, n, round(t, 9), i]
               for a, b, n, t, i in calls])
    result['ticks'] = [[ms(w), round(t, 9), i] for w, t, i in c['ticks']]
    result['holdTicks'] = sum(2 <= t <= 2.5 for _, t, _ in c['ticks']) if action == 'play' else None
    checks = aux['checks'][0]
    result['maxAbs'] = {stage: checks[stage] for stage in ('initial', 'first', 'final')}
    result['sizes'] = dict(matrixScalars=checks['matrixScalars'], **checks['sizes'])
    result['stateEqual'] = all(v == 0 for stage in ('initial', 'first', 'final')
                               for v in checks[stage].values())
    result['counterAgreement'] = (
        complete_calls and len(calls) == c['helpers'] == c['threeFrames'] > 0 and
        c['clickCalls'] == sum(row[2] == 0 for row in calls) and
        len(through) == len(result['updates']) > 0 and through[-1] == len(calls) and
        all(a < b for a, b in zip([0]+through, through)) and
        all([round(calls[n-1][3], 9), calls[n-1][4]] == update[1:3]
            for n, update in zip(through, result['updates'])))
    result['complete'] = bool(
        r['build'] == BUILD and r['zipSHA256'] == ZIP and r['complete'] and
        r['action'] == action and r['order'] == order and aux['arm'][0] == arm and
        r.get('trusted') and r.get('traceComplete') and r.get('Display::FrameDisplayed') and
        r.get('DrawFrame') and r['rafMs']['samples'] and
        r['end'] == ([240, 2, False, False] if action == 'bottom' else [480, 4.5, False, False]) and
        (action == 'bottom' or ('playStopMs' in r and c['ticks'])))
    return result, common


def paired_deltas(rows):
    # Match by action and position in the pair, independent of run chronology.
    for original_pair, batch_pair in ((1, 2), (4, 3)):
        for action in ('bottom', 'play'):
            a, b = [next(r for r in rows if r['pair'] == pair and r['action'] == action)
                    for pair in (original_pair, batch_pair)]
            label = 'Display::FrameDisplayed'
            delta = dict(originalPair=original_pair, batchPair=batch_pair, action=action,
                         order=a['order'],
                         throughFirst=b['render']['throughUpdates'][0]-a['render']['throughUpdates'][0],
                         totalCalls=b['render']['renderer']-a['render']['renderer'],
                         maxRafGapMs=ms(b['rafIntervalsMs']['maximum']-a['rafIntervalsMs']['maximum']),
                         firstDisplayMs=ms(b[label][0]-a[label][0]),
                         lastDisplayMs=ms(b[label][-1]-a[label][-1]))
            if action == 'play':
                delta['playStopMs'] = ms(b['playStopMs']-a['playStopMs'])
                delta['postStopMs'] = ms(b['stopToLastDisplayMs']-a['stopToLastDisplayMs'])
            yield delta


def report(root):
    rows, contexts = [], []
    for pair, (arm, first) in enumerate(PLAN, 1):
        actions = [first] if arm == 'extra' else [first, 'play' if first == 'bottom' else 'bottom']
        for order, action in enumerate(actions):
            row, env = summarize(root/str(pair)/(action+'.jsonl'), pair, arm, order, action)
            rows.append(row)
            if env is not None:
                contexts.append(env)
    same = len(contexts) == len(rows) and all(env == contexts[0] for env in contexts)
    data = dict(build=BUILD, zipSHA256=ZIP, manifestSHA256=MANIFEST, sourceViewerSHA256=VIEWER,
                environment=contexts[0] if contexts else None, matchedContext=same,
                complete=all(r['complete'] for r in rows), runs=rows)
    if data['complete']:
        if same and all(r['render']['throughUpdates'] for r in rows):
            data['batchMinusOriginal'] = list(paired_deltas(rows))
        data['stateEqual'] = all(r['stateEqual'] for r in rows)
        data['counterAgreement'] = all(r['counterAgreement'] for r in rows)
        data['batchSingleSubmission'] = all(r['render']['singleSubmission']
                                            for r in rows if r['arm'] == 'batch')
        extra = rows[-1]
        data['extraRenderDetected'] = (extra['counterAgreement'] and extra['stateEqual'] and
                                       extra['render']['renderer'] == 2 and
                                       not extra['render']['singleSubmission'])
    return data


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder', type=Path)
    data = report(p.parse_args().folder)
    print(json.dumps(data, allow_nan=False, indent=1))
    if not data['complete']:
        raise SystemExit(2)
