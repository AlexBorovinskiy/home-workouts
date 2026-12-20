"""Compare this CLI with the parent scanner using the existing synthetic receiver.

python3 -IB check_route_scan_cli.py ADAPTER_DIRECTORY PARENT_ROUTE_SCAN_PY
ADAPTER_DIRECTORY is experiments/route-scan-fresh from commit
857519e4c8a0dbb9dba4da61a1ad0b825a7b421b (#7834748300). The receiver's
separate source pin is untouched. Only its fixture and _receive are used.
"""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np


FAILURES = ('malformed', 'atlas', 'last_mesh', 'terminal', 'registry', 'frames', 'mid')
SURFACE = ('surface_absent', 'surface_declared')


def compare(adapter, parent):
    sys.path.insert(0, str(adapter.resolve()))
    import fresh
    import toy_fixture

    scanner = Path(__file__).resolve().with_name('route_scan.py')
    for case in ('declared', 'absent', 'partial', *FAILURES, *SURFACE, 'mixed'):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            registry, frames = root / 'registry.json', root / 'frames.json'
            out, staging = root / 'out.json', root / 'out.json.tmp'
            fixture = 'absent' if case == 'mixed' else case.removeprefix('surface_')
            hashes = toy_fixture.generate(root, parent, fixture if fixture in toy_fixture.CASES else 'declared',
                                          registry, frames)
            env = dict(ANKLE_DATA=str(root), REGISTRY=str(registry), FRAMES=str(frames),
                       MUSCLES='toy', OUT=str(out), OPENBLAS_NUM_THREADS='1')
            if case in SURFACE or case == 'mixed':
                # Start in face 0, x+y+z=.03 m. For the mixed case the same segment
                # continues to a second octahedron on the same mesh at x=.01,
                # crossing its interior from y=.07 to .09 (length .02 * sqrt(2)).
                data = json.loads(registry.read_text())
                data['points']['A']['xyz'] = [.01, .005, .015]
                data['points']['B']['xyz'] = [.005, .01, .015]
                if case == 'mixed':
                    data['points']['B']['xyz'] = [.01, .105, -.085]
                    mesh = root / 'tibia_r.npy'
                    vertices = np.load(mesh)
                    both = np.vstack((vertices, vertices + [0., .08, -.06])).astype('<f4')
                    np.save(mesh, both)
                    hashes['tibia'] = hashlib.sha256(both.tobytes()).hexdigest()
                registry.write_text(json.dumps(data))
            if case == 'terminal':
                env['TERMINAL_MM'] = 'bad'
            if case == 'mid':
                env['MID'] = str(root / 'missing.json')
            missing = dict(atlas=root / 'atlas-data.json', last_mesh=root / 'phalange_foot_5_r.npy',
                           registry=registry, frames=frames)
            if case in missing:
                missing[case].unlink()
            reports = []
            for script in (parent, scanner):
                out.write_bytes(b'old report')
                staging.write_bytes(b'old staging')
                proc = subprocess.run([sys.executable, '-IB', str(script)], env=env, cwd=root,
                                      capture_output=True, text=True)
                assert not staging.exists(), case
                if case in FAILURES:
                    assert proc.returncode == 1 and not out.exists(), (case, proc.stderr)
                    if case == 'malformed':
                        assert 'RegistryError: invalid face id(s)' in proc.stderr
                    elif case == 'terminal':
                        assert 'ValueError' in proc.stderr and 'bad' in proc.stderr
                    else:
                        assert 'FileNotFoundError' in proc.stderr, (case, proc.stderr)
                    try:
                        fresh._receive(proc, env, hashes)
                    except fresh.Refused as exc:
                        assert exc.status == 'PRODUCER_FAILED', case
                    else:
                        raise AssertionError(case)
                    continue
                assert proc.returncode == 0, (case, proc.stderr)
                report = fresh._receive(proc, env, hashes)
                item = report['rows'][0]['muscles']['toy']
                reports.append((out.read_bytes(), item))
            if case in FAILURES:
                print(case, 'both refused, no OUT or tmp')
                continue
            (before, old), (after, new) = reports
            for key in (*fresh.EVENTS, 'length_m', 'wraps_engaged'):
                assert old[key] == new[key], (case, key)
            if case in SURFACE:
                assert new['occupancy_status'] == 'unknown'
                assert new['interior_known_mm'] == 0 and new['interior_total_mm'] is None
                assert new['interior_unknown_entries'] == 1 and new['classified_pairs'] == 0
            elif case == 'mixed':
                assert new['occupancy_status'] == 'partial' and new['interior_total_mm'] is None
                assert abs(new['interior_known_mm'] - 20 * np.sqrt(2)) < 1e-10
                assert new['interior_unknown_entries'] == 1 and new['classified_pairs'] == 1
            else:
                assert before == after, case
                assert abs(new['interior_known_mm'] - .4) < 1e-12
                assert new['occupancy_status'] == ('partial' if case == 'partial' else 'complete')
                assert len(new['undeclared_crossings']) == int(case == 'absent')
                assert len(new['excluded_declared_contact']) == int(case != 'absent')
            if new['interior_total_mm'] is None:
                # Refuse a forged zero total even after a genuine successful process.
                altered = json.loads(after)
                altered['rows'][0]['muscles']['toy']['interior_total_mm'] = 0.
                out.write_text(json.dumps(altered))
                try:
                    fresh._receive(proc, env, hashes)
                except fresh.Refused as exc:
                    assert exc.status == 'INVALID_REPORT', case
                else:
                    raise AssertionError(case)
            print(case, old['occupancy_status'], '->', new['occupancy_status'], 'known mm',
                  old['interior_known_mm'], '->', new['interior_known_mm'], 'total mm', new['interior_total_mm'])


if __name__ == '__main__':
    compare(Path(sys.argv[1]), Path(sys.argv[2]).resolve())
