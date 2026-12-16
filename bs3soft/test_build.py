"""Exercise the diagnostic CLI with pinned objects. All archive work is private and temporary."""
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from . import build as b

OLD = '37f43f8822f8504c379a03f24c4a7acb0d34f2b9'
PRIOR_LP2 = 'ed0ab1046bb63dfeac2b2026f105e601ff4d1996'
WRONG = (
    ('lower', OLD, 'squat_frames_glideBs3.json', 'af2ecb306e64e439389fb40684bd9c12d6551e62'),
    ('ramp', OLD, 'trunk_arms_glideBs3.json', 'd5c28d59b0721ae26d10e26864ff89c01281a6d7'),
    ('lp', OLD, 'lumbopelvic_glideBs3.json', '927a26701a0df3745af8883f4e6c0c3f0e82038f'),
    ('lp', PRIOR_LP2, 'lumbopelvic_glideBs3_lp2.json', '351056eaf4c4eb79d40ecbb97710575cc221efc3'),
    ('lp', b.UPPER, 'lumbopelvic_glideBs3soft.json', 'f7638237f5a66904003ebb91e5802ab9ad3b0b84'),
)


class Integration(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name)/'private.zip'

    def reject(self, message):
        err, stdout = io.StringIO(), io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(err), patch.object(b, 'assemble') as assemble:
            with self.assertRaises(SystemExit) as failure:
                b.main(['--out', str(self.out)])
        self.assertEqual(failure.exception.code, 2)
        self.assertIn(message, err.getvalue())
        self.assertEqual(stdout.getvalue(), '')
        assemble.assert_not_called()

    def test_substituted_bytes_at_correct_paths(self):
        # Intercept the Git read below pf.blob, keeping the new commit/path/SHA labels intact.
        git = subprocess.check_output
        for role, commit, name, oid in WRONG:
            with self.subTest(role=role, old=name):
                other = b.pf.blob(commit, b.pf.PREFIX+name, oid)
                original, file, _ = b.PINS[b.ROLES.index(role)]
                wanted = original+':'+b.pf.PREFIX+file
                def read(cmd, **kwargs):
                    return other if cmd[-1] == wanted else git(cmd, **kwargs)
                with patch.object(subprocess, 'check_output', read):
                    self.reject('unverified '+role+' input')
                self.assertFalse(self.out.exists())

    def test_no_overwrite(self):
        self.out.write_bytes(b'keep')
        self.reject('destination already exists')
        self.assertEqual(self.out.read_bytes(), b'keep')

    def test_serialized_diagnostic(self):
        result = subprocess.run([sys.executable, '-B', '-m', 'bs3soft.build', '--out', str(self.out)],
                                cwd=b.pf.ROOT, capture_output=True, text=True, timeout=180)
        self.assertEqual(result.returncode, 0, result.stderr)
        output = json.loads(result.stdout)
        self.assertTrue(output['saved'])
        self.assertEqual(output['diagnosticSha256'], hashlib.sha256(self.out.read_bytes()).hexdigest())
        selected = b.select()
        legs, arms, lp, _ = selected.tables()
        meta = json.loads(selected.provenance)
        for key, (commit, name, oid) in zip(b.ROLES, b.PINS, strict=True):
            self.assertEqual(meta[key], dict(commit=commit, path=b.pf.PREFIX+name, blob=oid))
        self.assertEqual(output['inputs'], meta)
        with zipfile.ZipFile(self.out) as archive:
            raw = archive.read('replay-data.js')
            data = json.loads(raw.removeprefix(b'window.CT_REPLAY = ').removesuffix(b';\n'))
            self.assertEqual(data['inputProvenance'], meta)
            self.assertEqual(data['sourceCommit'], b.UPPER)
            self.shell_check(archive, data)
        frames = data['frames']
        self.assertEqual(len(frames), 481)
        for src in (legs['frames'], arms, lp):
            self.assertEqual([(f['t'], f.get('holdUntil')) for f in frames],
                             [(s['t'], s.get('hold_until')) for s in src])
        self.assertEqual([i for i, f in enumerate(frames) if 'holdUntil' in f], [240])
        self.assertEqual((frames[240]['t'], frames[240]['holdUntil']), (2., 2.5))
        self.assertEqual((frames[241]['phase'], frames[241]['t']), ('ascent', 2.587224071521595))
        self.assertEqual(output['firstAscentIntervalSeconds'], frames[241]['t']-2.5)
        # Corrupt only the bytes returned to the output reader. Never edit the archive.
        read = zipfile.ZipFile.read
        for marker, change, reason in [(b'"holdUntil":2.5', b'"holdUntil":2.0', 'hold 240'),
                                       (b'"t":2.587224071521595', b'"t":2.587186756769587', 'key 241')]:
            self.assertEqual(raw.count(marker), 1)
            def substitute(z, name, *args):
                payload = read(z, name, *args)
                return payload.replace(marker, change) if name == 'replay-data.js' else payload
            with patch.object(zipfile.ZipFile, 'read', substitute), self.assertRaisesRegex(ValueError, reason):
                b.verify(self.out, selected)
        self.assertTrue(all(k in output for k in ('viewerSha256', 'clockSha256')))

    def shell_check(self, candidate, data):
        (commit, path), oid = next(item for item in b.SUPPORT.items() if item[0][0] == b.SHELL)
        with zipfile.ZipFile(io.BytesIO(b.pf.blob(commit, path, oid))) as shell:
            changed = {name for name in shell.namelist() if shell.read(name) != candidate.read(name)}
            self.assertEqual(changed, {'index.html', 'replay-data.js', 'mvp-report.json'})
            self.assertEqual(candidate.namelist(), shell.namelist())
            raw = shell.read('replay-data.js')
            base = json.loads(raw[raw.index(b'{'):raw.rindex(b'}')+1])
            for key in ('schema', 'modelRevision', 'meshes', 'geometry'):
                self.assertTrue(data[key] == base[key], key+' changed')


if __name__ == '__main__':
    unittest.main()
