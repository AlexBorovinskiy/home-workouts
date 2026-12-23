"""Build a deterministic code-only delta. Run with one fresh output ZIP path."""
from hashlib import sha256
from pathlib import Path
from stat import S_IFREG
import sys
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

FILES = ('START-RU.txt', 'run.mjs', 'cli.mjs', 'source.mjs', 'pair.mjs',
         'timeline.mjs', 'consumer.mjs', 'controls.mjs', 'compare.mjs')


def package(target):
    root = Path(__file__).resolve().parent
    if target.suffix != '.zip' or target.resolve().is_relative_to(root):
        raise ValueError('use a new ZIP outside the source directory')
    payload = {}
    for name in FILES:
        path = root / name
        if not path.is_file() or path.is_symlink() or path.parent != root:
            raise ValueError(name)
        data = path.read_bytes()
        if len(data) > 12_000 or any(token in data.decode('utf8') for token in
                                     ('\0', '://', 'libfile_', 'X-Amz-', '/workspace/', 'data:application/')):
            raise ValueError(name)
        payload[name] = data
    payload['SHA256SUMS'] = ''.join(f'{sha256(data).hexdigest()}  {name}\n'
                                    for name, data in payload.items()).encode('ascii')
    with ZipFile(target, 'x', allowZip64=False) as out:
        for name, data in payload.items():
            item = ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            item.create_system = 3
            item.external_attr = (S_IFREG | 0o600) << 16
            out.writestr(item, data, compress_type=ZIP_DEFLATED, compresslevel=9)
    with ZipFile(target) as archive:
        if (archive.namelist() != list(payload) or archive.testzip() is not None or
                any(archive.read(name) != data for name, data in payload.items())):
            raise ValueError('round trip')
    print(len(payload), target.stat().st_size, sha256(target.read_bytes()).hexdigest())


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit('python3 package.py OUTPUT.zip')
    package(Path(sys.argv[1]))
