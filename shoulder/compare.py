"""Match shoulder diagnostics on a depth path, separately for descent and ascent."""
import argparse
from bisect import bisect_left, bisect_right
import json
import math
from pathlib import Path
import subprocess
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))  # Also support python -I.
from phase_inputs import (ADAPTER, BASE, HERE, LOWER, PELVIS, SIDES, T, UNITS, Unknown,
                          check_units_and_sides, control_contract, matrices, need,
                          read_archive, read_contract, registration)

TARGETS = (250., 310., 325.)


def number(v):
    return type(v) in (int, float) and math.isfinite(v)


def schedule(frames):
    need(len(frames) >= 3, 'short-cycle')
    t = [f['t'] for f in frames]
    d = [f['pelvisDropMm'] for f in frames]
    need(all(number(v) for v in t+d) and t[0] == d[0] == d[-1] == 0
         and all(a < b for a, b in zip(t, t[1:])), 'invalid-key-clock-or-stance')
    p = d.index(max(d))
    need(0 < p < len(d)-1 and all(a < b if i < p else a > b
         for i, (a, b) in enumerate(zip(d, d[1:]))), 'nonunique-depth-or-direction')
    need(all(f['phase'] == ('descent' if i <= p else 'ascent')
             for i, f in enumerate(frames)), 'phase-label-mismatch')
    holds = [(i, f['holdUntil']) for i, f in enumerate(frames) if 'holdUntil' in f]
    hold = t[p] == 2 and holds == [(p, 2.5)] and t[p+1] > 2.5
    return dict(bottom=p, maxDepthMm=d[p], keys=len(d), hold2to2p5=hold, endS=t[-1])


def key_map(frames, bottom):
    """Stage plus exact exported depth. No nearest-key match or time alignment."""
    return {('bottom' if i == bottom else f['phase'], f['pelvisDropMm']): i
            for i, f in enumerate(frames)}


def lower_audit(ref, other, a, b):
    x, y = key_map(ref.frames, a['bottom']), key_map(other.frames, b['bottom'])
    need(len(x) == len(ref.frames) and len(y) == len(other.frames), 'duplicate-phase-key')
    hits = [k for k in x if k in y]
    u = ref.poses[[x[k] for k in hits]]
    v = other.poses[[y[k] for k in hits]]
    def changes(slots):
        changed = np.any(u[:, slots] != v[:, slots], axis=(2, 3))
        indices = np.flatnonzero(changed.any(axis=1))
        if not indices.size:
            return 0, None
        i = indices[0]
        k = hits[i]
        return int(indices.size), dict(stage=k[0], depthMm=k[1], controlKey=x[k], candidateKey=y[k],
                                       slots=[slots[j] for j in np.flatnonzero(changed[i])])

    (different, first), (pelvis, first_pelvis) = changes(LOWER), changes(PELVIS)
    return dict(commonKeys=len(hits), onlyControl=len(x)-len(hits), onlyCandidate=len(y)-len(hits),
                changedLowerKeys=different, changedPelvisOrSacrumKeys=pelvis,
                firstChangedLower=first, firstChangedPelvisOrSacrum=first_pelvis,
                sameLowerKeys=x.keys() == y.keys() and different == 0,
                samePelvisKeys=x.keys() == y.keys() and pelvis == 0,
                sameTimeAtCommonKeys=all(ref.frames[x[k]]['t'] == other.frames[y[k]]['t'] for k in hits),
                candidateLowerReturnExact=bool(np.array_equal(other.poses[0, LOWER], other.poses[-1, LOWER])))


def bracket(frames, timing, stage, depth):
    p = timing['bottom']
    if stage in ('standing', 'return', 'bottom'):
        i = {'standing': 0, 'return': len(frames)-1, 'bottom': p}[stage]
        return (i, i, 0.) if frames[i]['pelvisDropMm'] == depth else None
    need(stage in ('descent', 'ascent'), 'unknown-stage')
    if not 0 < depth < timing['maxDepthMm']:
        return None
    down = stage == 'descent'
    indices = range(p+1) if down else range(len(frames)-1, p-1, -1)
    depths = [frames[i]['pelvisDropMm'] for i in indices]
    j = bisect_left(depths, depth)
    if depths[j] == depth:
        return indices[j], indices[j], 0.
    i = indices[j-1] if down else indices[j]
    d0, d1 = (frames[k]['pelvisDropMm'] for k in (i, i+1))
    alpha = (depth-d0)/(d1-d0)
    need(0 < alpha < 1, 'undetermined-depth-fraction')
    return i, i+1, alpha


def plan(ref, candidate, a, b):
    stages = [('standing', 0.)] + [('descent', d) for d in TARGETS]
    stages += [('bottom', a['maxDepthMm'])] + [('ascent', d) for d in reversed(TARGETS)] + [('return', 0.)]
    return [(stage, depth, bracket(ref.frames, a, stage, depth),
             bracket(candidate.frames, b, stage, depth)) for stage, depth in stages]


def sample(replay, selections, scripts, mode, hips=None, *, times=None):
    """A null time requests a depth fraction. Explicit times run the forward viewer clock."""
    def source(i):
        f = replay.frames[i]
        return {k: f[k] for k in ('t', 'holdUntil', 'matrices') if k in f}
    jobs = [dict(key=i, alpha=alpha, frames=[source(i), source(j)]) for i, j, alpha in selections]
    if times is None:
        times = [None]*len(jobs)
    for job, at in zip(jobs, times, strict=True):
        if at is not None:
            need(number(at) and job['alpha'] is None, 'ambiguous-clock-request')
            job['atS'] = at
    clock = [{k: f[k] for k in ('t', 'holdUntil') if k in f} for f in replay.frames]
    payload = json.dumps(dict(**scripts, mode=mode, jobs=jobs, clock=clock), allow_nan=False)
    p = subprocess.run(['node', str(HERE / 'phase_trs.cjs')], input=payload, text=True,
                       capture_output=True, timeout=35)
    need(p.returncode == 0, 'pinned-trs-failed')
    poses, locations = [], []
    for (i, j, alpha), at, out in zip(selections, times, json.loads(p.stdout), strict=True):
        f, g = replay.frames[i], replay.frames[j]
        t = out['time']
        if at is not None:
            alpha = out['alpha']
            need(t == at and number(alpha) and 0 <= alpha <= 1 and 0 <= out['u'] <= 1,
                 'forward-clock-mismatch')
        exact = t == f['t'] or (at is not None and t == f.get('holdUntil'))
        value = f['pelvisDropMm']+(g['pelvisDropMm']-f['pelvisDropMm'])*alpha
        need(abs(out['phaseRoundTrip']-alpha) <= 1e-12 and
             (exact and alpha == 0 if i == j else f.get('holdUntil', f['t']) < t < g['t']), 'phase-clock')
        locations.append(dict(keys=[i, j], alpha=alpha, clockFraction=out['u'], modelTimeS=t, depthMm=value))
        poses.append(out['matrices'])
    m = matrices(poses)
    for pose, (i, j, _), loc in zip(m, selections, locations, strict=True):
        if i == j:
            need(np.array_equal(pose, replay.poses[i]), 'exact-key-mismatch')
        if hips:
            loc['maxPelvisMarkerDepthErrorMm'] = max(
                abs(1000*((replay.poses[0, slot]-pose[slot]) @ point)[1]-loc['depthMm'])
                for slot, point in hips.items())
    return list(zip(locations, m, strict=True))


def observe(m, side, marks):
    h, s, c, k = (m[i] for i in SIDES[side])
    si, ti = np.linalg.inv(s), np.linalg.inv(m[T])
    hs, st, ct, kt = si@h, ti@s, ti@c, ti@k
    points = dict(ghH_inS=hs@marks['ghH'], ghS_inT=st@marks['ghS'], acS_inT=st@marks['acS'],
                  scC_inT=ct@marks['scC'], acC_inT=ct@marks['acC'],
                  handWorld=k@marks['hand'], handInT=kt@marks['hand'])
    pairs = dict(GH_inS=points['ghH_inS']-marks['ghS'],
                 AC_inS=si@c@marks['acC']-marks['acS'], SC_inT=points['scC_inT']-marks['scT'])
    orientations = dict(H_inS=hs, S_inT=st, C_inT=ct, handBoneWorld=k, handBoneInT=kt)
    return points, pairs, orientations


def length(v):
    return float(np.linalg.norm(v[:3])*1000)


def difference(current, reference):
    delta = current-reference
    return dict(xyzMm=(1000*delta[:3]).tolist(), normMm=length(delta))


def angle(a, b):
    """Unsigned principal angle in degrees, with no fit to the other side."""
    if np.array_equal(a, b):
        return 0.
    r = a[:3, :3] @ np.linalg.inv(b[:3, :3])
    skew = [r[2, 1]-r[1, 2], r[0, 2]-r[2, 0], r[1, 0]-r[0, 1]]
    return math.degrees(math.atan2(np.linalg.norm(skew), np.trace(r)-1))


def changes(current, reference):
    p, _, r = current
    p0, _, r0 = reference
    return dict(displacement={k: difference(v, p0[k]) for k, v in p.items()},
                rotationDeg={k: angle(v, r0[k]) for k, v in r.items()})


def compare_side(ref, candidate, ref0, candidate0):
    def metrics(x, stance):
        return dict(pairResidualMm={k: length(v) for k, v in x[1].items()},
                    fromOwnStance=changes(x, stance))
    # Direct cross-build differences retain even a constant stance offset.
    return dict(control=metrics(ref, ref0), candidate=metrics(candidate, candidate0),
                candidateMinusControl=changes(candidate, ref),
                pairChange={k: difference(v, ref[1][k]) for k, v in candidate[1].items()})


def matched_rows(tasks, samples, markers):
    rows = []
    it = iter(samples)
    for stage, depth, one, two in tasks:
        row = dict(stage=stage, requestedDepthMm=depth)
        rows.append(row)
        if one is None or two is None:
            row.update(status='UNKNOWN', reason='different-bottom-depth' if stage == 'bottom'
                       else 'depth-not-interior-to-both-paths')
            continue
        (pa, ma), (pb, mb) = next(it)
        need(all(abs(loc['depthMm']-depth) < 1e-8 for loc in (pa, pb)), 'matched-depth-roundoff')
        u = {s: observe(ma, s, markers[s]) for s in SIDES}
        v = {s: observe(mb, s, markers[s]) for s in SIDES}
        if stage == 'standing':
            initial = (u, v)
        diff = mb[list(LOWER)]-ma[list(LOWER)]
        row.update(status='SAMPLED', control=pa, candidate=pb,
                   lowerExact=bool(not diff.any()), maxLowerLinearAbs=float(abs(diff[:, :3, :3]).max()),
                   maxLowerTranslationMm=float(np.linalg.norm(diff[:, :3, 3], axis=1).max()*1000),
                   sides={s: compare_side(u[s], v[s], initial[0][s], initial[1][s]) for s in SIDES})
    return rows


# SHOULDER-01, #7806718943. All indices below identify control events only.
# The extra shallow cuts are diagnostic samples, never thresholds.
WRIST_FRAMES = ('handWorld', 'handInT')
WRIST_WINDOWS = {
    'earlyDescent': ('downStart', 'downEnd'),
    'incoming': ('preHold', 'holdEntry'),
    'incomingNear': ('inHalf', 'holdEntry'),
    'holdOnly': ('holdEntry', 'holdExit'),
    'outgoingNear': ('holdExit', 'outHalf'),
    'outgoing': ('holdExit', 'postHold'),
    'lateAscent': ('upStart', 'upEnd'),
}


def wrist_targets(frames, timing):
    """Name, stage, control depth and optional reference clock (seconds).

    Half means halfway in depth for the phase comparison and halfway in time
    for the separate clock probes. There is no unique inverse clock on hold.
    """
    # 20→21 (~0.2268–0.2337 s) and its return (~4.2663–4.2732 s).
    # Read the full-precision endpoints rather than rounding the clock requests.
    p, last = timing['bottom'], len(frames)-1
    start, end = 20, 21

    def key(name, i):
        f = frames[i]
        return name, f['phase'], f['pelvisDropMm'], f['t']

    pre, post = key('preHold', p-1), key('postHold', p+1)
    d, enter, leave = timing['maxDepthMm'], frames[p]['t'], frames[p]['holdUntil']
    return [
        ('standing', 'standing', 0., None),
        ('down5', 'descent', 5., None),
        key('downStart', start), key('downEnd', end),
        ('down10', 'descent', 10., None), ('down25', 'descent', 25., None),
        pre, ('inHalf', 'descent', (pre[2]+d)/2, (pre[3]+enter)/2),
        ('holdEntry', 'holdEntry', d, enter), ('holdExit', 'holdExit', d, leave),
        ('outHalf', 'ascent', (post[2]+d)/2, (leave+post[3])/2), post,
        ('up25', 'ascent', 25., None), ('up10', 'ascent', 10., None),
        key('upStart', last-end), key('upEnd', last-start),
        ('up5', 'ascent', 5., None),
        ('return', 'return', 0., None),
    ]


def clock_bracket(frames, timing, stage, t):
    """Select support only. The pinned viewer supplies u and alpha at t."""
    p = timing['bottom']
    enter, leave = frames[p]['t'], frames[p]['holdUntil']
    if stage in ('holdEntry', 'holdExit'):
        edge = enter if stage == 'holdEntry' else leave
        return (p, p, None) if t == edge else None
    if not ((stage == 'descent' and 0 < t < enter) or
            (stage == 'ascent' and leave < t < timing['endS'])):
        return None
    i = bisect_right([f['t'] for f in frames], t)-1
    return i, i if frames[i]['t'] == t else i+1, None


def wrist_samples(data, timing, targets, scripts, mode, markers, hips):
    """Independently resolve each build. Keep unmatched observations absent."""
    jobs = {}
    for name, stage, depth, at in targets:
        clock = clock_bracket(data.frames, timing, stage, at) if at is not None else None
        if clock is not None:
            jobs['sameClock', name] = clock, at
        if stage in ('holdEntry', 'holdExit'):
            # The two named events are comparable in phase only at equal peaks.
            if depth == timing['maxDepthMm'] and clock is not None:
                jobs['matchedDepth', name] = clock, at
        else:
            support = bracket(data.frames, timing, stage, depth)
            if support is not None:
                jobs['matchedDepth', name] = support, None

    selections, times = zip(*jobs.values())
    values = sample(data, selections, scripts, mode, hips, times=times)
    result = {}
    for k, (loc, pose) in zip(jobs, values, strict=True):
        i, j = loc['keys']
        f, g = data.frames[i], data.frames[j]
        loc['supportS'] = ([f['t'], f.get('holdUntil', f['t'])] if i == j else
                           [f.get('holdUntil', f['t']), g['t']])
        loc['supportDepthMm'] = [f['pelvisDropMm'], g['pelvisDropMm']]
        points = {s: observe(pose, s, markers[s])[0] for s in SIDES}
        result[k] = loc, points
    return result


def wrist_delta(a, b, a0, b0):
    return dict(absoluteDelta=difference(b, a),
                controlFromStance=difference(a, a0), candidateFromStance=difference(b, b0),
                stanceRelativeDelta=difference(b-b0, a-a0))


def wrist_secant(data, method, start, end):
    (p, u), (q, v) = (data[method, name] for name in (start, end))
    dt = q['modelTimeS']-p['modelTimeS']
    need(dt > 0, 'nonpositive-wrist-interval')
    return dt, {s: {frame: (v[s][frame]-u[s][frame])[:3]*1000/dt
                    for frame in WRIST_FRAMES} for s in SIDES}


def wrist_block(method, targets, control, candidate):
    """Keep both clocks. Each secant divides by its own actual elapsed time."""
    a0, b0 = (d['matchedDepth', 'standing'][1] for d in (control, candidate))
    matched = method == 'matchedDepth'
    rows, windows = {}, {}
    for name, stage, depth, at in targets:
        if not matched and at is None:
            continue
        a, b = (d.get((method, name)) for d in (control, candidate))
        row = rows[name] = dict(stage=stage, control=a[0] if a else None,
                                candidate=b[0] if b else None)
        if matched:
            row['requestedDepthMm'] = depth
        else:
            row['requestedTimeS'] = at
        if a is None or b is None:
            reason = 'unsupported-depth-or-stage' if matched else 'unsupported-clock-or-stage'
            if matched and stage in ('holdEntry', 'holdExit'):
                reason = 'different-bottom-depth'
            row.update(status='UNKNOWN', reason=reason)
            continue
        if matched:
            need(all(abs(x[0]['depthMm']-depth) < 1e-8 for x in (a, b)), 'matched-depth-roundoff')
        row.update(status='SAMPLED', sides={
            s: {f: wrist_delta(a[1][s][f], b[1][s][f], a0[s][f], b0[s][f])
                for f in WRIST_FRAMES} for s in SIDES})

    for label, (start, end) in WRIST_WINDOWS.items():
        w = windows[label] = dict(start=start, end=end)
        if any(rows[n]['status'] != 'SAMPLED' for n in (start, end)):
            w.update(status='UNKNOWN', reason='missing-endpoint')
            continue
        da, va = wrist_secant(control, method, start, end)
        db, vb = wrist_secant(candidate, method, start, end)
        w.update(status='SAMPLED', controlDtS=da, candidateDtS=db, sides={
            s: {f: dict(control=va[s][f].tolist(), candidate=vb[s][f].tolist(),
                        candidateMinusControl=(vb[s][f]-va[s][f]).tolist())
                for f in WRIST_FRAMES} for s in SIDES})
    sampled = sum(x['status'] == 'SAMPLED' for x in rows.values())
    measured = sum(x['status'] == 'SAMPLED' for x in windows.values())
    return dict(coverage='COMPLETE' if sampled == len(rows) and measured == len(windows) else 'PARTIAL',
                supportedSamples=sampled, supportedSecants=measured,
                samples=rows, secantsXyzMmPerS=windows)


def wrist_report(ref, other, a, b, scripts, mode, markers, hips):
    """Opt-in diagnostics only. No change to claims or the original comparison."""
    targets = wrist_targets(ref.frames, a)
    samples = [wrist_samples(d, t, targets, scripts, mode, markers, hips)
               for d, t in ((ref, a), (other, b))]
    return dict(mode=mode, marker='Registered c05 control_95_5 virtual hand endpoint per capitate',
                frames=dict(handWorld=UNITS['axes'], handInT='local sternum XYZ at each sample'),
                sampling='Control events define targets. Half uses depth in matchedDepth and '
                         'time in sameClock. Hold entry and release are distinct events.',
                displacement='mm, candidate minus control, direct and after own stance subtraction',
                secants='Signed endpoint differences per model second in each frame. '
                        'Subtracting a constant stance leaves each secant unchanged.',
                scope='Offline proxy only. Same clock can differ in depth. '
                      'No instantaneous rates, Play timing or anatomical or physics assessment.',
                matchedDepth=wrist_block('matchedDepth', targets, *samples),
                sameClock=wrist_block('sameClock', targets, *samples))


def claim_status(observed, stated):
    if stated is not True:
        return 'NOT_CLAIMED'
    return 'PRESERVED' if observed else 'MISMATCH'


def compare(ref, other, pins, mode, scripts, markers, hips, report, *, wrist_diagnostics=False):
    need(mode == pins['mode'] and mode in ('A', 'B'), 'mode-mismatch')
    need(ref.hashes == other.hashes and ref.floor == other.floor, 'incompatible-geometry-entry-or-floor')
    a, b = schedule(ref.frames), schedule(other.frames)
    report.update(controlSchedule=a, candidateSchedule=b)
    checks = report['claims'] = {}
    declared = pins.get('claims', {})
    checks['hold2to2p5'] = claim_status(b['hold2to2p5'], declared.get('hold2to2p5'))
    # Contract of the exact interactive viewer. A nonmatching candidate would not mount.
    need(a['bottom'] == b['bottom'] == 240 and a['hold2to2p5'] and b['hold2to2p5'],
         'unsupported-ab-bottom-or-hold')
    report['pelvisDepthResidualMm'] = [check_units_and_sides(x, hips) for x in (ref, other)]
    report['lower'] = lower_audit(ref, other, a, b)
    for k in ('sameLowerKeys', 'samePelvisKeys'):
        checks[k] = claim_status(report['lower'][k], declared.get(k))
    tasks = plan(ref, other, a, b)
    pairs = [(x, y) for _, _, x, y in tasks if x is not None and y is not None]
    actual = [sample(d, seq, scripts, mode, hips) for d, seq in zip((ref, other), zip(*pairs), strict=True)]
    report['clockCheck'] = dict(heldAtS=[2., 2.25, 2.5], bottomKey=240, alpha=0.,
                                nextKey=241, path='pinned applySample, offline')
    rows = matched_rows(tasks, zip(*actual, strict=True), markers)
    report['samples'] = rows
    if wrist_diagnostics:
        report['wristDiagnostics'] = wrist_report(ref, other, a, b, scripts, mode, markers, hips)
    if any(r['status'] == 'UNKNOWN' for r in rows):
        raise Unknown('incomplete-depth-coverage')
    if 'MISMATCH' in checks.values():
        return 'CLAIM_MISMATCH'
    return 'COMPARED'


def execute(args, report):
    self_check = args.self_check
    need(self_check == (args.contract is None), 'supply-candidate-and-contract-together')
    fixed = control_contract(args.mode)
    pins = fixed if self_check else read_contract(args.contract, args.mode)
    ref, scripts = read_archive(args.control, fixed, control=True)
    identities = ref.sources if self_check else {}
    report.update(control=ref.sources, candidate=identities, selfCheck=self_check)
    try:
        other = ref if self_check else read_archive(args.candidate, pins, verified=identities)[0]
    finally:
        for name in ('zip', 'replay', 'viewer'):
            k = name+'Sha256'
            report['same'+name.title()] = ref.sources[k] == identities[k] if k in identities else None
    markers, hips = registration(args.sources, ref)
    status = compare(ref, other, pins, args.mode, scripts, markers, hips, report,
                     wrist_diagnostics=getattr(args, 'wrist_diagnostics', False))
    if status == 'COMPARED' and report['sameReplay']:
        return 'SELF_CONTROL' if self_check else 'IDENTICAL_REPLAY'
    return status


class CLI(argparse.ArgumentParser):
    def error(self, message):
        raise Unknown('invalid-command-or-missing-input')


class UniquePath(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        need(getattr(namespace, self.dest) is None, 'ambiguous-input-path')
        setattr(namespace, self.dest, values)


def main(argv=None):
    p = CLI(description=__doc__, allow_abbrev=False,
            epilog='Wrist diagnostics use the same registration inputs as PHASE_COMPARE.md. '
                   'Inspect coverage in each block. The fixed reference clocks can sample different '
                   'depths. Local JSON contains marker displacements and signed interval secants. '
                   'Keep it private.')
    p.add_argument('--control', type=Path, required=True, action=UniquePath)
    p.add_argument('--mode', choices=['A', 'B'], required=True, action='append')
    p.add_argument('--wrist-diagnostics', action='store_true',
                   help='Add bilateral wrist proxies at matched depths and separately at control '
                        'times, including early motion and hold edges. Signed secants use model seconds.')
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument('--self-check', action='store_true')
    group.add_argument('--candidate', type=Path, action=UniquePath)
    p.add_argument('--contract', type=Path, action=UniquePath)
    p.add_argument('--sources', type=Path, action=UniquePath,
                   help='Optional local directory of the six pinned registration inputs')
    report = dict(schema='shoulder01-phase/1', role='offline marker comparison only',
                  controlBuild=BASE, controlAdapter=ADAPTER, units=UNITS)
    try:
        args = p.parse_args(argv)
        need(len(args.mode) == 1, 'select-one-common-mode')
        args.mode = report['mode'] = args.mode[0]
        report['status'] = execute(args, report)
    except Exception as exc:
        reason = str(exc) if isinstance(exc, Unknown) else type(exc).__name__
        report.update(status='UNKNOWN', reason=reason)
    try:
        result = json.dumps(report, allow_nan=False, separators=(',', ':'))
    except (ValueError, TypeError):
        report['status'] = 'UNKNOWN'
        result = '{"status":"UNKNOWN","reason":"non-serializable-numeric-result"}'
    print(result)
    return {'UNKNOWN': 2, 'CLAIM_MISMATCH': 3}.get(report['status'], 0)


if __name__ == '__main__':
    sys.exit(main())
