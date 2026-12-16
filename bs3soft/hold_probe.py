"""Compare B-s3soft + LP2 near the hold. Emit only scalar discrepancies and clock evidence."""
import argparse
from hashlib import sha256
import io
import json
from pathlib import Path
import zipfile

import numpy as np

from . import hold_browser as hb
from . import runtime_probe as rp
from c07s.lp2_preflight import check

PROBE = 'a652f02c7fdf3d6f2aadd7255c127cbabe277ce6'
CHANNELS = ('pelvisDropMm', 'kneeFlexDeg', 'trunkDeg', 'pelvisPitchDeg', 'lumbarFlexDeg', 'patellaFlexDeg')
MARKS = ('leftHand', 'rightHand', 'leftShoulder', 'rightShoulder', 'S1', 'L1', 'midHip127')
ANGLES = ('lumbar', 'pelvis', 'leftArm', 'rightArm')


def maxima(rows):
    return {k: max(x[k] for x in rows) for k in rows[0]}


def error(a, b, marker):
    """Compare all 160 world matrices and all 160*159 ordered distinct body pairs."""
    def norms(delta):
        return float(abs(delta[..., :3, :3]).max()), float(np.linalg.norm(delta[..., :3, 3], axis=-1).max()*1000)

    def relative(m):
        return np.linalg.inv(m)[:, None] @ m[None, :]

    w, v = rp.matrices(a['matrices']), rp.matrices(b['matrices'])
    linear, shift = norms(w-v)
    rel_linear, rel_shift = norms((relative(w)-relative(v))[~np.eye(len(w), dtype=bool)])
    mm, deg = rp.changes(marker(w), marker(v))
    ch = np.abs(np.asarray(a['channels']) - b['channels'])
    return dict(worldLinear=linear, worldMm=shift, relativeLinear=rel_linear, relativeMm=rel_shift,
                markerMm=max(mm.values()), angleDeg=max(map(abs, deg.values())),
                depthMm=float(ch[0]), displayAngleDeg=float(ch[1:].max()),
                differentLabels=sum(x != y for x, y in zip(a['formatted'], b['formatted'], strict=True)))


def aligned(d):
    # Roundoff checks internal to this diagnostic only.
    return (d['differentLabels'] == 0 and max(d['worldLinear'], d['relativeLinear']) < 1e-11
            and max(d.values()) < 1e-8)


def reference(frames, sample, eased):
    """Expected scalar blend from actual observed playhead. No world matrices reconstructed."""
    t = sample['t']
    i = max(j for j, f in enumerate(frames) if f['t'] <= t)
    check(sample['i'] == i, 'wrong active key')
    f, g = frames[i], frames[min(i+1, len(frames)-1)]
    start = f.get('holdUntil', f['t'])
    u = (t-start)/(g['t']-start) if t > start else 0.
    phase = u
    if eased and i in (239, 240):
        phase = u + u*u*(1-u) if i == 239 else u*u*(2-u)
    expected = [f[k]+(g[k]-f[k])*phase for k in CHANNELS]
    check(sample['channels'] == expected, 'dependent channels out of phase')
    return u, phase


def check_run(samples, stamps, frames, eased, marker):
    check([s['ms'] for s in samples] == stamps, 'tick schedule')
    live = {s['ms']: s for s in samples}
    pos = {ms: marker(rp.matrices(s['matrices'])) for ms, s in live.items()}
    secs = {ms: s['t'] for ms, s in live.items()}
    keys = []
    for ms, s in live.items():
        check(s['t'] == ms/1000 and s['playing'] == (ms < 4500), 'clock or final button state')
        check(s['camera'] == samples[0]['camera'], 'camera moved during controlled playback')
        reference(frames, s, eased)
        f = frames[s['i']]
        if s['t'] == f['t']:
            check(f['matrices'] == s['matrices'], 'exported key changed')
            keys.append(s['i'])
    check(keys == [0, 238, 239, 240, 241, 242, 480], 'key coverage')
    held = [s for s in samples if 2 <= s['t'] <= 2.5]
    check(len(held) == 9 + 2*len(hb.FINE_MS) and all(s['i'] == 240 and s['matrices'] == frames[240]['matrices']
          and s['channels'] == live[2000]['channels'] and s['formatted'] == live[2000]['formatted']
          for s in held), 'hold not constant')
    check(max(max(rp.changes(pos[2000], pos[s['ms']])[0].values()) for s in held) == 0,
          'registered hold marker moved')
    edges, full = [], []
    for h in rp.STEPS_MS + hb.FINE_MS:
        for a, b in [(2000, 2000+h), (2500-h, 2500)]:
            inside = rp.rates(a, b, pos, secs)
            check(not any(inside['mmPerS'].values()) and not any(inside['degPerS'].values()), 'hold rate')
        for a, b in [(2000-h, 2000), (2500, 2500+h)]:
            rate = rp.rates(a, b, pos, secs)
            if h in rp.STEPS_MS:
                full.append(rate)
            m, n = (rp.matrices(live[x]['matrices']) for x in (a, b))
            changed, tracked, _, shift = rp.matrix_deltas(m, n)
            check(changed > 0 and tracked > 0, 'missing exterior movement')
            edges.append([h, 'in' if b == 2000 else 'out', rate['actualDtS'], changed, tracked,
                          round(shift/rate['actualDtS'], 9), *[rate['mmPerS'][k] for k in MARKS],
                          *[rate['degPerS'][k] for k in ANGLES]])
    if not eased:
        previous = json.loads(Path(__file__).with_name('runtime_report.json').read_text())
        check(previous['zipSha256'] == rp.ZIP and
              full == [row[k] for row in previous['edges'] for k in ('approach','departure')],
              'baseline edge rates differ from the original probe')
    return live, edges


def ui_checks(ui, original, variant, frames, marker):
    # Compare real button/slider actions with controlled ticks, including reverse phase matching.
    residuals = []
    roundtrip = []
    for name, s in ui.items():
        reference(frames, s, name[0] == 'B')
        check(s['playing'] is False, 'unexpected playback during AB review')
        if name != 'Bkey':
            check(s['camera'] == ui['Ain']['camera'], 'camera changed on variant switch')
    for side in ('in', 'out'):
        a, b = ui['A'+side], ui['B'+side]
        phase, back = ui['A'+side+'Phase'], ui['B'+side+'Back']
        check(a['t'] == b['t'] and phase['t'] != b['t'], 'comparison modes')
        err = error(a, b, marker)
        check(err['markerMm'] > 0 and err['relativeMm'] > 0, 'missing equal-clock contrast')
        residuals += [error(a, original[a['t']*1000], marker), error(b, variant[b['t']*1000], marker),
                      error(b, phase, marker), error(b, back, marker)]
        roundtrip.append(abs(back['t']-b['t']))
    for name, ms in [('Amid', 2250), ('Bmid', 2250), ('Bhome', frames[239]['t']*1000),
                     ('Bend', frames[241]['t']*1000), ('Bkey', 2000)]:
        check(ui[name]['t'] == ms/1000, 'UI seek time')
        residuals.append(error(ui[name], original[ms], marker))
    check(aligned(maxima(residuals)) and max(roundtrip) < 1e-12, 'interactive AB mismatch')
    return dict(actionsObserved=len(ui), maxRoundTripS=max(roundtrip), maxError=maxima(residuals))


def endpoint_check(run, key, frames, marker):
    """Separate representable-time residuals from the nonzero-width secants."""
    control = run['B']['endpoint']
    check(control['moving'] == 130 and control['minDot'] > .9995, 'unexpected SLERP branch')
    rebuilt = dict(key, matrices=control['matrices'])
    rows = []
    for mode in ('A', 'B'):
        for event, ms, edge, i in zip(run[mode]['rim'], hb.RIM_MS, (2, 2.5), (239, 240), strict=True):
            check(event['ms'] == ms and event['t'] == ms/1000 and event['t'] != edge and
                  event['i'] == i, 'resolution probe rounded into the hold')
            _, phase = reference(frames, event, mode == 'B')
            direct = error(event, key, marker)
            recomposed = error(event, rebuilt, marker)
            mm, deg = rp.changes(marker(rp.matrices(key['matrices'])), marker(rp.matrices(event['matrices'])))
            rows.append([mode, event['t'], phase, direct['worldLinear'], direct['markerMm'],
                         mm['leftHand'], mm['rightHand'], deg['lumbar'], recomposed['worldLinear'],
                         recomposed['markerMm']])
    return dict(extraTicksPerPlayer=2, moving=control['moving'], minAbsQuaternionDot=control['minDot'],
                normalizedRoundTripVsKey=error(rebuilt, key, marker),
                columns=['mode','actualSeconds','phaseFromClock','vsKeyLinear','vsKeyMarkerMm',
                         'vsKeyLeftHandMm','vsKeyRightHandMm','vsKeyLumbarDeg',
                         'vsRoundTripLinear','vsRoundTripMarkerMm'], rows=rows)


def summarize(path, run):
    raw = rp.archive_bytes(path)
    inputs = rp.build.select()
    verified = rp.build.verify(path, inputs)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        data = rp.payload(z)
        check(sha256(hb.ab.patch(z.read('viewer.js'))).hexdigest() == run['viewer'], 'variant mismatch')
    frames = data['frames']
    check(verified['diagnosticSha256'] == rp.ZIP and not any(
        k in f for f in frames for k in ('hipL', 'hipR', 'shoulderL', 'shoulderR',
                                        'visualTrunkDeg', 'visualLumbarFlexDeg')), 'unsupported channels')
    legs, arms, lp, geom = inputs.tables()
    marker = rp.registration(data, geom)
    stamps, tests, pairs = hb.plan(frames)
    a, rates_a = check_run(run['A']['samples'], stamps, frames, False, marker)
    b, rates_b = check_run(run['B']['samples'], tests, frames, True, marker)
    ui = ui_checks(run['B']['ui'], a, b, frames, marker)
    keys, phase, clock, rows, others = [], [], [], [], []
    for ms in tests:
        s = b[ms]
        i = s['i']
        check(a[ms]['camera'] == s['camera'], 'camera mismatch')
        if frames[i]['t'] == s['t']:
            target = rp.landmarks(legs['frames'][i], lp[i], geom)
            angles = dict(pelvis=lp[i]['pelvis_pitch_deg'], lumbar=lp[i]['lumbar_flex_deg'],
                          leftArm=arms[i]['shoulder_flexion_deg'], rightArm=arms[i]['shoulder_flexion_deg'])
            mm, deg = rp.changes(({k: p for k, (_, p) in target.items()}, angles),
                                 marker(rp.matrices(s['matrices'])))
            check(max(mm.values()) < 1e-5, 'registered key marker mismatch')
            keys.append([i, s['t'], max(mm.values()), max(map(abs, deg.values()))])
        if pairs[ms] == ms:
            check(s == a[ms], 'difference in unmodified interval or key')
            others.append(s['t'])
            continue
        matched = a[pairs[ms]]
        u, alpha = reference(frames, s, True)
        _, actual = reference(frames, matched, False)
        check(matched['i'] == i and abs(alpha-actual) < 1e-12, 'phase clock mismatch')
        d = error(s, matched, marker)
        c = error(s, a[ms], marker)
        check(aligned(d) and not aligned(c), 'phase preservation or equal-clock control failed')
        phase.append(d)
        clock.append(c)
        rows.append([s['t'], matched['t'], i, abs(alpha-actual), c['markerMm'], c['relativeMm']])
    check(len(phase) == 16+2*len(hb.FINE_MS) and len(others) == 17+2*len(hb.FINE_MS), 'paired coverage')
    check(all(rates_b[i][6] > rates_b[i+2][6] for i in range(4)), 'no hand rate convergence')

    # Counterexample made only from in-memory readbacks. Keep the left capitate on A time.
    mid = (frames[239]['t']+2)*500
    mixed = dict(b[mid], matrices=list(b[mid]['matrices']))
    mixed['matrices'][45] = a[mid]['matrices'][45]
    split = error(mixed, a[pairs[mid]], marker)
    check(not aligned(split) and split['relativeMm'] > 0 and split['markerMm'] > 0, 'missed split phase')
    check(run['A']['renderer'] == run['B']['renderer'] and run['A']['resources'] == run['B']['resources'],
          'browser asymmetry')
    return dict(build=rp.BASE, baselineProbe=PROBE, archiveSha256=rp.ZIP,
                originalViewerSha256=rp.build.VIEWER, experimentalViewerSha256=run['viewer'],
                browser=dict(version=run['chromium'], renderer=run['A']['renderer'], entry=rp.ENTRY,
                             mode='trusted Play, controlled tick ms, Playwright local routing',
                             localResourcesEach=run['A']['resources'], externalPageRequests=0),
                schedule=dict(unchangedKeys=verified['keys'], sha256=verified['clockSha256'],
                              liveExactKeyColumns=['index','actualSeconds','maxMarkerMm','maxAngleDeg'],
                              liveExactKeysBoth=keys, equalMatricesPerKey=160,
                              liveSamplesA=len(a), liveSamplesB=len(b), sameOutsideAndKeysS=others),
                hold=dict(observedSeconds=[b[t]['t'] for t in tests if 2000 <= t <= 2500],
                          equalMatrices=160, maxInsideMarkerMmPerS=0, maxInsideAngleDegPerS=0),
                extraResolutionStepsMs=hb.FINE_MS,
                edgeColumns=['hMs','side','actualDtS','changedOf160','changedTrackedOf12',
                             'maxTrackedTranslationMmPerS', *[k+'MmPerS' for k in MARKS],
                             *[k+'DegPerS' for k in ANGLES]], edgeA=rates_a, edgeB=rates_b,
                matched=dict(pairs=len(rows), orderedRelativePerPair=160*159, registeredMarkers=13,
                             angles=4, scalarInputs=list(CHANNELS), maxError=maxima(phase),
                             maxSameClockDifference=maxima(clock),
                             maxAbsClockShiftMs=max(abs(x-y)*1000 for x,y,*_ in rows),
                             columns=['actualBSeconds','matchedASeconds','index','absPhaseError',
                                      'sameTimeMaxMarkerMm','sameTimeMaxRelativeMm'], rows=rows),
                interactive=ui, negativeSplitCapitate=split,
                numericalLimit=endpoint_check(run, b[2000], frames, marker))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('zip', type=Path)
    parser.add_argument('--chromium', default='/usr/bin/chromium')
    args = parser.parse_args()
    print(json.dumps(summarize(args.zip, hb.observe(args.zip, args.chromium)), allow_nan=False, indent=2))


if __name__ == '__main__':
    main()
