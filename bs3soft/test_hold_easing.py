"""Phase controls with Node.js. Set BS3SOFT_PRIVATE_ZIP for an additional clock-only check."""
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
import zipfile

from . import hold_easing as ab


class LocalPatch(unittest.TestCase):
    def test_bad_input_rejected_before_write(self):
        with tempfile.TemporaryDirectory() as d:
            src, target = Path(d)/'input', Path(d)/'ab'
            src.write_bytes(b'untrusted')
            with self.assertRaisesRegex(ValueError, 'ZIP SHA-256'):
                ab.install(src, target)
            self.assertFalse(target.exists())
            self.assertEqual(src.read_bytes(), b'untrusted')

    def test_wrong_viewer_and_ambiguous_anchor(self):
        with self.assertRaisesRegex(ValueError, 'viewer SHA-256'):
            ab.patch(b'not a viewer')
        for text in ('no match', 'x x'):
            with self.assertRaisesRegex(ValueError, 'anchor'):
                ab.once(text, 'x', 'y')

    def test_actual_phase_function(self):
        panel = Path(__file__).with_name('hold_panel.js').read_text(encoding='utf8')
        code, boundary, _ = panel.partition('    const left =')
        self.assertTrue(boundary)
        result = subprocess.check_output(['node', '-e', 'const bottomIndex = 240;\n'+code+r"""
const assert = require('node:assert/strict');
const f = u => holdPhase(239, u, true), g = u => holdPhase(240, u, true);
let mirror = 0;
for (let i=0; i<481; ++i) {
  assert.equal(holdPhase(i, 0, true), 0);
  assert.equal(holdPhase(i, 1, true), 1);
  for (const u of [.01,.25,.5,.75,.99]) {
    assert.equal(holdPhase(i, u, false), u);
    if (i !== 239 && i !== 240) assert.equal(holdPhase(i, u, true), u);
  }
}
for (let n=0; n<=10000; ++n) {
  const u=n/10000;
  for (const fn of [f,g]) {
    assert(fn(u)>=0 && fn(u)<=1);
    if (n) assert(fn(u) > fn((n-1)/10000));
  }
  mirror = Math.max(mirror, Math.abs(f(u)+g(1-u)-1));
}
assert.equal(f(.5), .625);
assert.equal(g(.5), .375);
const h=1e-6;
console.log(JSON.stringify([mirror, f(h)/h, (1-f(1-h))/h, g(h)/h, (1-g(1-h))/h]));
"""], text=True)
        mirror, *slopes = json.loads(result)
        self.assertLess(mirror, 1e-15)
        for observed, expected in zip(slopes, [1, 0, 0, 1], strict=True):
            self.assertAlmostEqual(observed, expected, delta=3e-6)

    @unittest.skipUnless(os.environ.get('BS3SOFT_PRIVATE_ZIP'), 'optional exact key selection')
    def test_all_key_selection_without_render(self):
        from . import runtime_probe as rp
        path = Path(os.environ['BS3SOFT_PRIVATE_ZIP'])
        with zipfile.ZipFile(io.BytesIO(rp.archive_bytes(path))) as z:
            frames = rp.payload(z)['frames']
            clocks = [{k: f[k] for k in ('t', 'holdUntil') if k in f} for f in frames]
            viewer = ab.patch(z.read('viewer.js')).decode()
        self.assertEqual(len(clocks), 481)
        sample = viewer[viewer.index('    function applySample(first)'):viewer.index('    function tick(now)')]
        phase = viewer[viewer.index('    function holdPhase('):viewer.index('    const left = frames[')]
        # Exact functions from the installed version. Replace show() with an index/alpha recorder.
        code = phase + sample + """
const frames=JSON.parse(require('fs').readFileSync(0, 'utf-8')),bottomIndex=240;
const assert = require('node:assert/strict');
let index=-1,renderedAlpha=NaN,playbackTime,eased;
function show(i,alpha) { index=i; renderedAlpha=alpha; }
function updatePanel() {}
for (eased of [false,true]) {
  index=0; renderedAlpha=0;
  for(let j=0;j<frames.length;j++) {
    playbackTime=frames[j].t;
    applySample(index);
    assert.equal(index,j); assert.equal(renderedAlpha,0);
    if(j===240) {
      for(let k=0;k<=500;k++) {
        playbackTime=2+k/1000;
        applySample(index);
        assert.equal(index,240); assert.equal(renderedAlpha,0);
      }
    }
  }
}
"""
        subprocess.run(['node', '-e', code], input=json.dumps(clocks), text=True, check=True)


if __name__ == '__main__':
    unittest.main()
