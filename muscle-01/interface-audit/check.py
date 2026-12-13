"""Read-only I/O comparison of two pinned implementations. No CT data required."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import subprocess
from types import ModuleType

import numpy as np

PILOT = 'af08353e9637fe28960a8a49901f4639961afc4b'
CLAUDE = '751a2d12717f5976f87a3c89166bef57849a613f'
TRAJECTORY = '30e58d4082af49b1647e159bde86184be10ba068'
MTU_SHA = '3ab24d133067d64b5df6a52bbaaae9c6f443dc8dded0641dbcbb84920c6e75f5'
FUNCTIONAL = 'experiments/muscle-functional/'
FRAMES = 'experiments/ankle-recalibration/results/squat_frames_tripod_sup.json'
HERE = Path(__file__).resolve().parent
IDS = ['gastroc_med', 'gastroc_lat', 'soleus', 'tibialis_ant', 'tibialis_post']
EDGE = ['join', 'heel']
ATOL = 1e-12  # arithmetic agreement in metres, not an anatomical criterion


def blob(commit, path):
    return subprocess.check_output(['git', 'cat-file', 'blob', commit + ':' + path], cwd=HERE)


def pilot(path):
    return blob(PILOT, 'muscle-01/' + path)


def functional(path):
    return blob(CLAUDE, FUNCTIONAL + path)


def load_module(name, source):
    module = ModuleType(name)
    exec(compile(source, name, 'exec'), vars(module))
    return module


def error(a, b, label, tol=ATOL):
    a, b = np.asarray(a), np.asarray(b)
    assert a.shape == b.shape, label
    diff = np.abs(a - b)
    peak = float(diff.max())
    assert peak <= tol, (label, peak, np.unravel_index(diff.argmax(), diff.shape))
    return peak


def check_ids(reg, loaded, build, inventory):
    assert (reg['status'], reg['side'], reg['frame']) == ('SYNTHETIC ONLY', 'R', 'data_sym local')
    assert reg['units'] == inventory['units'] == 'm'
    assert list(reg['muscles']) == list(loaded['muscles']) == IDS and len(reg['points']) == 11
    assert reg['achilles'] == dict(path=EDGE, members=IDS[:3])
    assert loaded == dict(reg, shared={'achilles': reg['achilles']}, wraps={})
    assert {k: p['body'] for k, p in reg['points'].items()} == {k: v[0] for k, v in build.GRID.items()}
    assert {p['body'] for p in reg['points'].values()} == set(inventory['bodies'])
    for mid, unit in reg['muscles'].items():
        path = unit['path']
        assert path == build.PATHS[mid] and unit['donor_registration'] is None
        assert list(zip(path, path[1:])).count(tuple(EDGE)) == int(mid in IDS[:3])


def reject_miswiring(registry, mtu, build, inventory):
    # These errors preserve all point coordinates. Length alone cannot guard identity.
    for case in ('display column order', 'missing soleus membership'):
        wrong = json.loads(registry)
        if case == 'display column order':
            units = wrong['muscles']
            units['gastroc_med'] = units.pop('gastroc_med')
        else:
            wrong['achilles']['members'].remove('soleus')
        try:
            check_ids(wrong, mtu.load_registry(wrong), build, inventory)
        except AssertionError:
            continue
        raise AssertionError('Undetected: ' + case)


def compare(ui):
    build = load_module('build.py', pilot('build.py'))
    source = functional('mtu.py')
    assert hashlib.sha256(source).hexdigest() == MTU_SHA
    mtu = load_module('mtu.py', source)
    registry = pilot('registry.synthetic.json')
    assert registry == functional('registry.muscle01a.synthetic.json')
    reg = json.loads(registry)
    loaded = mtu.load_registry(json.loads(registry))
    inv = json.loads(pilot('bindings/right.json'))
    check_ids(reg, loaded, build, inv)
    reject_miswiring(registry, mtu, build, inv)

    data = json.loads(blob(TRAJECTORY, FRAMES))
    assert inv['refs']['trajectory'] == TRAJECTORY and data['schema']['frame'] == inv['frame']
    frames = data['frames']
    times = [f['t'] for f in frames]
    csv_rows = [r for r in csv.DictReader(pilot('synthetic.csv').decode().splitlines()) if r['run'] == 'c06']
    published = json.loads(functional('results.json'))['checks']['c06_rows']
    assert len(frames) == len(csv_rows) == len(published) == 309 and np.all(np.diff(times) > 0)
    matrices = {b: np.array([f['bones_right'][b] for f in frames]).reshape(-1, 4, 4).transpose(0, 2, 1)
                for b in build.BONES}
    for body, binding in inv['bodies'].items():
        assert frames[0]['bones_right'][body] == binding['localToStanding']
        error(np.array(binding['standingToLocal']).reshape(4, 4).T @ matrices[body][0], np.eye(4), body)
    points, lengths = build.evaluate(reg, matrices)
    baseline = np.column_stack([lengths[mid] for mid in IDS])
    actual = np.empty_like(baseline)
    edge_errors, prefix_errors, world_errors, local_errors = [], [], [], []
    for i, frame in enumerate(frames):
        row, old = csv_rows[i], published[i]
        assert row['fixture'] == 'synthetic' and int(row['frame']) == old['i'] == i
        assert float(row['source_s']) == old['t'] == times[i]
        assert set(old) == {'i', 't', *IDS}
        pose = {b: np.reshape(v, (4, 4), order='F') for b, v in frame['bones_right'].items()}
        assert mtu.validate(loaded, pose.keys())
        shared = mtu.shared_edge_lengths(loaded, pose)
        assert list(shared) == ['achilles'] and shared['achilles']['members'] == IDS[:3]
        edge = shared['achilles']['length']
        edge_errors.append(error(edge, np.linalg.norm(points['join'][i] - points['heel'][i]), ('edge', i)))
        for j, mid in enumerate(IDS):
            actual[i, j], poly, flags = mtu.path_length(loaded, mid, pose)
            path = reg['muscles'][mid]['path']
            assert flags == {}
            world_errors.append(error(poly, [points[p][i] for p in path], ('world', mid, i)))
            for pid, xyz in zip(path, poly):
                p = reg['points'][pid]
                local = np.linalg.solve(pose[p['body']], np.r_[xyz, 1])
                local_errors.append(error(local[:3], p['xyz'], ('local', pid, i)))
            if mid in IDS[:3]:
                prefix = np.linalg.norm(points[path[0]][i] - points['join'][i])
                prefix_errors.append(error(actual[i, j] - edge, prefix, ('single inclusion', mid, i)))

    crossings = json.loads(functional('crossings_c06.json'))['frames']
    hits = {i: r['tibialis_ant']['tibia'] for i, r in crossings.items()}
    assert hits == {'0': 1, '60': 1, '102': 1, '168': 1}
    errors = dict(
        length_by_id={m: error(actual[:, j], lengths[m], m) for j, m in enumerate(IDS)},
        world_component=max(world_errors), local_component=max(local_errors),
        edge=max(edge_errors), member_minus_edge_vs_prefix=max(prefix_errors),
        csv=error(actual, [[float(r[m]) for m in IDS] for r in csv_rows], 'csv'),
        csv_delta=error(actual - actual[0], [[float(r['delta_'+m]) for m in IDS] for r in csv_rows], 'delta'),
        published_claude=error(actual, [[r[m]['L'] for m in IDS] for r in published], 'published'))
    report = dict(scope='synthetic I/O only', pilot=PILOT, claude=CLAUDE, trajectory=TRAJECTORY,
                  mtu_sha256=MTU_SHA, registry_sha256=hashlib.sha256(registry).hexdigest(),
                  frames=len(frames), length_pairs=actual.size, edge=reg['achilles'], member_checks=len(prefix_errors),
                  rejected=['display column order', 'missing soleus membership'],
                  tolerance_m=ATOL, max_abs_m=errors,
                  tibialis_ant=dict(status='INVALID SYNTHETIC / comparison only',
                                    published_tibia_hits_by_frame=hits, rescanned=False))
    if ui:
        from browser import check_viewer
        report['viewer'] = check_viewer(pilot, reg, times, points, actual, error)
    return report


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Run without -O')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ui', action='store_true', help='also drive the unchanged loopback viewer')
    print(json.dumps(compare(parser.parse_args().ui), indent=2, allow_nan=False))
