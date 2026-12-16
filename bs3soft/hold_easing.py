"""Create a new, private offline A/B directory from the exact B-s3soft + LP2 ZIP."""
import argparse
from hashlib import sha256
import io
from pathlib import Path
import tempfile
import zipfile

ZIP_SHA = '571a9e7dce273f34b92ff22ffa4686959208c697b73112e3b2c79843c7542f1c'
VIEWER_SHA = '7181bde93b164b4faf481e4805c64f7a5dad8b897b416f696244d8c4ad342da3'


def once(s, old, new):
    if s.count(old) != 1:
        raise ValueError('viewer anchor mismatch')
    return s.replace(old, new)


def patch(viewer):
    """Move the existing sampling block intact except for the shared alpha and UI hook."""
    if sha256(viewer).hexdigest() != VIEWER_SHA:
        raise ValueError('viewer SHA-256 mismatch')
    src = viewer.decode()
    panel = Path(__file__).with_name('hold_panel.js').read_text(encoding='utf8')
    tick = src.index('    function tick(now)')
    start = src.index('      let next = index;', tick)
    end = src.index('      if (index < frames.length - 1)', start)
    sample = once(src[start:end], 'let next = index;', 'let next = first;')
    sample = once(sample, 'const alpha = ', 'const u = ')
    sample = once(sample, '      if (index !== next',
                  '      const alpha = holdPhase(next, u, eased);\n      if (index !== next')
    body = ('    function applySample(first) {\n' + sample +
            '      updatePanel(next, u, alpha);\n    }\n')
    src = src[:tick] + panel + '\n' + body + src[tick:start] + '      applySample(index);\n' + src[end:]
    return once(src, 'show(i); if (activeView)', 'show(i); updatePanel(i, 0, 0); if (activeView)').encode()


def install(archive, out):
    raw = archive.read_bytes()
    if sha256(raw).hexdigest() != ZIP_SHA:
        raise ValueError('diagnostic ZIP SHA-256 mismatch')
    if out.exists() or out.is_symlink():
        raise FileExistsError('choose a new private directory')
    out = out.resolve()
    if Path(__file__).resolve().parents[1] in out.parents:
        raise ValueError('choose a private location outside this checkout')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        viewer = patch(z.read('viewer.js'))
        # Staging is private. No write to the archive, an existing directory or a service.
        with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
            directory = Path(tmp) / 'ab'
            directory.mkdir(mode=0o700)
            for name in z.namelist():
                if Path(name).name != name or name in ('.', '..'):
                    raise ValueError('non-flat archive')
                with (directory / name).open('xb') as f:
                    f.write(viewer if name == 'viewer.js' else z.read(name))
            # Refuse an occupied destination even if it appeared during extraction.
            out.mkdir(mode=0o700)
            for item in directory.iterdir():
                item.rename(out / item.name)
    return sha256(viewer).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('zip', type=Path)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    try:
        sha = install(args.zip, args.out)
    except (ValueError, OSError, zipfile.BadZipFile) as e:
        parser.error(str(e))
    print('Private A/B ready. Open index.html in the new directory. Default A. Viewer SHA-256', sha)


if __name__ == '__main__':
    main()
