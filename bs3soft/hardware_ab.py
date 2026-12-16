"""One explicit mode of the exact private B-s3soft + LP2 A/B ZIP. Local headed Chrome only."""
import argparse
from bisect import bisect_right
import hashlib
import io
import json
import math
import os
from pathlib import Path
import platform
import sys
import zipfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'c07s'))
import hardware_runner as hw  # Unchanged c07s hardware gate, localhost route, observers and CDP.
from hardware_gate import Blocked, require

BUILD = '56f095c74a9af70a5d6ab3796c7ba8d635734cc8'
ADAPTER = 'db4d44f232530da61d390a6ef22261e0165674df'
ZIP = '5af02516d1e3a4566272c5bb545b92b227893de697d6c4c78bb4b1b2f9495f56'
REPLAY = 'bd0ed3a9191d32a681f2f06d1601d30298e33baa5cd34bdc0d8ae79f27dd25d0'
VIEWER = 'c9aaaccd60165ca0505f3034a27efa1a44dfe29f25fa7c58046bf3322abd0dec'
EDGES = (1.912775928478405, 2., 2.5, 2.587224071521595)
PANEL = (HERE / 'ab_watch.js').read_text(encoding='utf-8')
END = {'play': [480, 4.5, False], 'bottom': [240, 2, False]}
START = [0, 0, False]


def validate_keys(frames):
    times = [r['t'] for r in frames]
    holds = [(i, r['holdUntil']) for i, r in enumerate(frames) if 'holdUntil' in r]
    require(len(times) == 481 and times[0] == 0 and times[-1] == 4.5
            and all(a < b for a, b in zip(times, times[1:]))
            and times[239:242] == [EDGES[0], EDGES[1], EDGES[3]]
            and holds == [(240, EDGES[2])], 'unexpected-keys-or-hold')
    return times


def verify_archive(z):
    require(len(z.namelist()) == len(set(z.namelist())) == 20 and len(hw.Local(z).files) == 17,
            'unexpected-archive-layout')
    replay = z.read('replay-data.js')
    require(hashlib.sha256(replay).hexdigest() == REPLAY, 'replay-sha256-mismatch')
    require(hashlib.sha256(z.read('viewer.js')).hexdigest() == VIEWER, 'viewer-sha256-mismatch')
    data = json.loads(replay[replay.index(b'{'):replay.rindex(b'}')+1])
    require(len(data['meshes']) == 160 and data['inputProvenance']['variant'] == 'B-s3soft + LP2 diagnostic',
            'unexpected-replay')
    return validate_keys(data['frames'])


def ordered(values):
    return (all(type(t) in (int, float) and math.isfinite(t) and t >= 0 for t in values)
            and all(a <= b for a, b in zip(values, values[1:])))


def check_observations(result, panel, times, action):
    """Validate each stream independently. Missing the entire hold is a reportable outcome."""
    ticks, updates, raf = panel['ticks'], result['updates'], result['raf']
    play = action == 'play'
    require(result['complete'] and result['action'] == action and result['trustedClick']
            and result['cdpMs']['complete'] and ticks and updates and raf, 'incomplete-observation')
    require(panel['ok'], 'mode-input-view-or-panel-changed')
    for rows, offset in ((ticks, 1), (updates, 1), (raf, 2)):
        require(ordered([r[0] for r in rows]) and ordered([r[offset] for r in rows])
                and all(t <= 4.5 and i == bisect_right(times, t)-1
                        for t, i in (r[offset:offset+2] for r in rows)), 'invalid-clock-or-index')
    end = END[action]
    require(ticks[-1][1:3] == updates[-1][1:3] == [end[1], end[0]]
            and raf[-1][2:] == [end[1], end[0]], 'incomplete-return')
    require(all(type(row[3]) is bool for row in ticks), 'invalid-pose-sample')
    # The first native rAF timestamp can predate the click within the same refresh.
    require(all(math.isfinite(r[1]) for r in raf)
            and all(a[1] <= b[1] for a, b in zip(raf, raf[1:]))
            and result['observationEndMs'] >= updates[-1][0],
            'incomplete-clock-window')
    left, enter, leave, right = EDGES
    # Different samples can lead to the same pose. show() updates the counter
    # on a new key/phase, even when matrices equal the previous observation.
    previous, expected = (0, 0), []
    for _, t, i, moved in ticks:
        position = (i, enter if enter <= t <= leave else t)
        if position != previous:
            expected.append([t, i])
        else:
            require(not moved, 'pose-changed-at-fixed-phase')
        previous = position
    require(expected == [r[1:3] for r in updates], 'counter-stream-mismatch')
    changed = [r for r in ticks if r[3]]
    hold = [r for r in ticks if enter <= r[1] <= leave]
    if play:
        require(ordered([result['handlerReturnMs'], result['buttonResetMs'], result['observationEndMs']])
                and ordered([result['armedMs'], result['buttonResetMs']]), 'incomplete-button')
        require(any(r[1] < 4.5 for r in changed), 'no-intermediate-pose')
        reset = result['buttonResetMs']
        active = [r[0] for r in raf if r[0] <= reset]
        result.update(rafUntilResetMs=hw.spacing(active),
                      lastRafToResetMs=hw.ms(reset-active[-1]) if active else None)
    else:
        require(len(ticks) == len(changed) == 1 and result['buttonResetMs'] is None
                and result['armedMs'] is None,
                'unexpected-bottom-action')
    result.update(panelTicks=[[hw.ms(w), t, i, change] for w, t, i, change in ticks],
                  poseChanges=len(changed), lastPoseChangeMs=hw.ms(changed[-1][0]),
                  poseChangeMs=hw.spacing([hw.ms(r[0]) for r in changed]),
                  holdPanelTicks=len(hold) if play else None,
                  holdPoseChanges=sum(r[3] for r in hold) if play else None,
                  holdPanelSpanMs=hw.ms(hold[-1][0]-hold[0][0]) if len(hold) > 1 else None,
                  edgeInteriorTicks=[sum(left < r[1] < enter for r in ticks),
                                     sum(leave < r[1] < right for r in ticks)] if play else None)
    # This time comes from #counter. Keep its meaning separate from a matrix change.
    result['lastCounterUpdateMs'] = result.pop('lastPoseUpdateMs')


def observe(page, action, mode, times):
    watch = page.evaluate_handle(PANEL, dict(mode=mode, action=action, edges=EDGES))
    try:
        require(watch.evaluate('fn => fn(false)'), 'panel-or-visibility-before-click')
        result = hw.measure(page, action)
        panel = watch.evaluate('fn => fn(true)')
        check_observations(result, panel, times, action)
        return result
    finally:
        watch.dispose()


def session(browser, z, local, mode, times, emit):
    context = browser.new_context(viewport={'width': 480, 'height': 480}, device_scale_factor=1,
                                  service_workers='block', accept_downloads=False)
    try:
        route = hw.Local(z)
        context.route('**/*', route.serve)
        faults = []
        def reject_socket(ws):
            faults.append('socket')
            ws.close()
        context.route_web_socket('**/*', reject_socket)
        page = context.new_page()
        page.on('pageerror', lambda _: faults.append('error'))
        context.on('page', lambda _: faults.append('new-page'))
        cdp = browser.new_browser_cdp_session()
        response = page.goto(hw.ENTRY, timeout=90000)
        require(response and response.status == 200 and response.body() == z.read('index.html')
                and route.seen == set(route.files.values()), 'incomplete-local-entry')
        guard = page.evaluate_handle(hw.GUARD)

        def inspect(expected):
            require(not faults and hw.adapters() == local, 'page-or-local-adapters-changed')
            device, state = hw.snapshot(page, cdp, local, guard, route)
            require(page.evaluate(PANEL, dict(mode=expected, edges=EDGES)), 'wrong-mode-or-state')
            return device, state

        baseline, state = inspect('A')
        require(state == START, 'unexpected-start')
        page.locator('#ab-' + mode.lower()).click(timeout=15000)
        require(inspect(mode) == (baseline, START), 'device-or-mode-selection-failed')
        (_, device), ctx = baseline
        emit(dict(status='preflight', browser=browser.version, system=platform.system(), device=device,
                  buffer=ctx['buffer'], view=ctx['view'], context=ctx['context']))
        for n, action in enumerate(('play', 'play', 'bottom'), 1):
            if n > 1:
                page.locator('#standing').click(timeout=15000)
            # A centered Play button alone can leave the top of the canvas out of view.
            page.locator('#viewport').evaluate("c => c.scrollIntoView({block:'start',behavior:'instant'})")
            page.locator('#' + action).scroll_into_view_if_needed(timeout=15000)
            page.wait_for_timeout(2000)
            require(inspect(mode) == (baseline, START), 'device-or-start-changed')
            emit(dict(status='observing', number=n, action=action))
            result = observe(page, action, mode, times)
            same, end = inspect(mode)
            require(same == baseline and end == END[action], 'device-or-end-changed')
            emit(dict(status='sample', number=n, end=end, **result))
    finally:
        context.close()


def run(path, mode, emit):
    require(mode in ('A', 'B'), 'explicit-mode-required')
    try:
        raw = hw.pinned(path, ZIP)
    except SystemExit:
        raise Blocked('zip-sha256-mismatch') from None
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        times = verify_archive(archive)
        require(hw.WATCH.count(hw.ROW) == 1, 'observer-version')
        emit(dict(status='verified-input', build=BUILD, adapter=ADAPTER, zipSha256=ZIP,
                  viewerSha256=VIEWER, replaySha256=REPLAY, keys=len(times), edges=EDGES))
        local = hw.adapters()
        require(local, 'no-supported-local-display-adapter')
        with hw.sync_playwright() as pw:
            browser = pw.chromium.launch(**hw.LAUNCH)
            try:
                session(browser, archive, local, mode, times, emit)
            finally:
                browser.close()
    emit(dict(status='complete', actions=3))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--mode', required=True, choices=['A', 'B'], action='append')
    parser.add_argument('zip', type=Path)
    parser.add_argument('new_jsonl', type=Path)
    args = parser.parse_args(argv)
    if len(args.mode) != 1:
        parser.error('select exactly one mode per run')
    mode = args.mode[0]
    try:
        fd = os.open(args.new_jsonl, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except OSError:
        print('BLOCKED cannot-create-new-report', file=sys.stderr)
        return 2
    with os.fdopen(fd, 'w', encoding='utf-8') as out:
        def emit(row):
            print(json.dumps(dict(mode=mode, **row), allow_nan=False,
                             separators=(',', ':')), file=out, flush=True)
        try:
            run(args.zip, mode, emit)
        except Exception as exc:
            reason = str(exc) if isinstance(exc, Blocked) else type(exc).__name__
            emit(dict(status='BLOCKED', reason=reason))
            print('BLOCKED', reason, file=sys.stderr)
            return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
