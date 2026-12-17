"""Match shoulder diagnostics on a depth path, separately for descent and ascent."""
import argparse
from bisect import bisect_left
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


def sample(replay, selections, scripts, mode, hips=None):
    def source(i):
        f = replay.frames[i]
        return {k: f[k] for k in ('t', 'holdUntil', 'matrices') if k in f}
    jobs = [dict(key=i, alpha=alpha, frames=[source(i), source(j)]) for i, j, alpha in selections]
    clock = [{k: f[k] for k in ('t', 'holdUntil') if k in f} for f in replay.frames]
    payload = json.dumps(dict(**scripts, mode=mode, jobs=jobs, clock=clock), allow_nan=False)
    p = subprocess.run(['node', str(HERE / 'phase_trs.cjs')], input=payload, text=True,
                       capture_output=True, timeout=35)
    need(p.returncode == 0, 'pinned-trs-failed')
    poses, locations = [], []
    for (i, j, alpha), out in zip(selections, json.loads(p.stdout), strict=True):
        f, g = replay.frames[i], replay.frames[j]
        t = out['time']
        value = f['pelvisDropMm']+(g['pelvisDropMm']-f['pelvisDropMm'])*alpha
        need(abs(out['phaseRoundTrip']-alpha) <= 1e-12 and
             (t == f['t'] if i == j else f.get('holdUntil', f['t']) < t < g['t']), 'phase-clock')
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


def claim_status(observed, stated):
    if stated is not True:
        return 'NOT_CLAIMED'
    return 'PRESERVED' if observed else 'MISMATCH'


def compare(ref, other, pins, mode, scripts, markers, hips, report):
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
    status = compare(ref, other, pins, args.mode, scripts, markers, hips, report)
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
    p = CLI(description=__doc__, allow_abbrev=False)
    p.add_argument('--control', type=Path, required=True, action=UniquePath)
    p.add_argument('--mode', choices=['A', 'B'], required=True, action='append')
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
