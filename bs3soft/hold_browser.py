"""Repeatable observation of two real, local index.html entries. Keep raw results in memory."""
import argparse
from contextlib import contextmanager
import hashlib
import io
import math
from pathlib import Path
import sys
import tempfile
import zipfile

from playwright.sync_api import sync_playwright

from . import hold_easing as ab
from . import runtime_probe as rp
from c07s.lp2_preflight import check

# Additional steps are numerical resolution probes, not physical clock precision.
FINE_MS = (1/16, 1/64, 1/256)
# Two adjacent binary64 timestamp values, kept separate from finite-difference rates.
RIM_MS = (math.nextafter(2000., -math.inf), math.nextafter(2500., math.inf))

# Use the previous clock; accept pause() at the final key and only there.
CLOCK = ab.once(rp.CLOCK, 'if (!pending || !s.playing || s.playbackTime',
                 'if ((ms===4500 ? !!pending || s.playing : !pending || !s.playing) || s.playbackTime')

# Observe all six actual arguments before one-decimal display rounding. Do not change values.
WATCH = """(() => {
  const proto = Intl.NumberFormat.prototype;
  const desc = Object.getOwnPropertyDescriptor(proto, 'format'), values = [];
  Object.defineProperty(proto, 'format', {...desc, get() {
    const format = desc.get.call(this);
    if (this.resolvedOptions().maximumFractionDigits !== 1) return format;
    return x => {
      const text = format(x);
      values.push(x);
      if (values.length > 6) values.shift();
      return text;
    };
  }});
  window.readPose = ms => {
    if (ms !== null) window.probeTick(ms);
    const s = getCtReplayState();
    if (!s.drawCalls || !s.triangles || s.meshCount !== 160 || s.guideVisible ||
        values.length !== 6 || values[0] !== s.depthMm) throw Error('invalid live readback');
    const ids = ['depth','knee','trunk','pelvis','lumbar','patella-angle','phase','counter'];
    return {ms, t:s.playbackTime, i:s.index, playing:s.playing, matrices:s.matrices,
            formatted:ids.map(id => document.getElementById(id).textContent),
            channels:values.slice(), camera:s.camera, draws:s.drawCalls, triangles:s.triangles};
  };
})();"""


ROUNDTRIP = """() => {
  // Standalone endpoint control. Only operate on fresh matrices, outside the render path.
  const frames = CT_REPLAY.frames;
  let moving = 0, minDot = 1;
  const m = frames[240].matrices.map((row, j) => {
    const adjacent = [239,241].map(i => frames[i].matrices[j]);
    const changed = adjacent.map(other => row.some((v,k) => v !== other[k]));
    if (changed[0] !== changed[1]) throw Error('different moving sets');
    if (!changed[0]) return row.slice();
    moving++;
    const p = new THREE.Vector3(), q = new THREE.Quaternion(), s = new THREE.Vector3();
    const key = new THREE.Matrix4().fromArray(row);
    key.decompose(p, q, s);
    for (const other of adjacent) {
      const v = new THREE.Quaternion();
      new THREE.Matrix4().fromArray(other).decompose(new THREE.Vector3(), v, new THREE.Vector3());
      minDot = Math.min(minDot, Math.abs(q.dot(v)));
    }
    return key.compose(p, q.normalize(), s).toArray();
  });
  return {matrices:m, moving, minDot};
}"""


def paired_time(t, f):
    """Independent clock mapping for requesting the matching *original* pose."""
    for i in (239, 240):
        a, b = f[i].get('holdUntil', f[i]['t']), f[i+1]['t']
        if a < t < b:
            u = (t-a)/(b-a)
            p = u + u**2 - u**3 if i == 239 else 2*u**2 - u**3
            return a + (b-a)*p
    return t


def plan(f):
    stamps = set(rp.times(f))
    stamps.update(edge+sign*h for edge in (2000, 2500) for sign in (-1, 1) for h in FINE_MS)
    stamps.update(f[i]['t']*1000 for i in (0, 238, 242, 480))
    for i in (238, 239, 240, 241):
        a, b = f[i].get('holdUntil', f[i]['t']), f[i+1]['t']
        fractions = (1/4, 1/3, 1/2, 2/3, 3/4) if i in (239, 240) else (.5,)
        stamps.update((a + (b-a)*u)*1000 for u in fractions)
    pairs = {}
    for ms in stamps:
        other = paired_time(ms/1000, f)
        pairs[ms] = ms if other == ms/1000 else other*1000
    return sorted(stamps.union(pairs.values())), sorted(stamps), pairs


def exercise(page):
    """Use the actual buttons, switch both ways, scrub backwards and restore standing."""
    states = {}

    def click(button, name):
        page.locator('#ab-'+button).click()
        states[name] = page.evaluate('readPose(null)')
        mode = page.locator('#ab-'+name[0].lower()).get_attribute('aria-pressed')
        check(mode == 'true' and not states[name]['playing'], 'unexpected UI state')
    check(page.locator('#ab-a').get_attribute('aria-pressed') == 'true', 'default must be A')
    click('in', 'Ain')
    click('b', 'Bin')
    page.locator('#ab-lock').check()
    click('a', 'AinPhase')
    click('b', 'BinBack')
    click('out', 'Bout')
    click('a', 'AoutPhase')
    click('b', 'BoutBack')
    page.locator('#ab-lock').uncheck()
    click('a', 'Aout')
    click('mid', 'Amid')
    click('b', 'Bmid')
    page.locator('#ab-time').press('End')
    states['Bend'] = page.evaluate('readPose(null)')
    page.locator('#ab-time').press('Home')
    states['Bhome'] = page.evaluate('readPose(null)')
    page.locator('#frame').press('ArrowRight')
    states['Bkey'] = page.evaluate('readPose(null)')
    page.locator('#standing').click()
    check(page.evaluate('getCtReplayState().playbackTime === 0') and
          page.locator('#ab-b').get_attribute('aria-pressed') == 'true', 'B not armed')
    return states


@contextmanager
def player(browser, archive, directory, record=False):
    # No listener, persistent profile or remote page. The review command has no clock hook.
    options = dict(viewport={'width': 480, 'height': 480}) if record else dict(no_viewport=True)
    ctx = browser.new_context(**options, service_workers='block')
    url = rp.ENTRY
    urls = {url[:-10]+n: n for n in archive.namelist() if n == 'index.html' or n.endswith('.js')}
    seen, errors = set(), []

    def route(r):
        name = urls.get(r.request.url)
        if not name or r.request.method != 'GET':
            errors.append('unexpected page request')
            return r.abort()
        body = (directory/name).read_bytes() if directory else archive.read(name)
        r.fulfill(status=200, body=body, headers={'Cache-Control': 'no-store'},
                  content_type='text/html; charset=utf-8' if name == 'index.html'
                  else 'application/javascript; charset=utf-8')

    try:
        ctx.route('**/*', route)
        if record:
            ctx.add_init_script(WATCH)
        page = ctx.new_page()
        page.set_default_timeout(240000)
        page.on('pageerror', lambda e: errors.append(str(e)[:100]))
        page.on('request', lambda r: seen.add(r.url))
        response = page.goto(url)
        check(response.status == 200 and response.body() == archive.read('index.html')
              and seen == set(urls) and not errors, 'entry, assets or browser error: '+str(errors))
        check(page.evaluate("""() => { const s=getCtReplayState();
          return s.index===0 && !s.playing && s.frameCount===481 && s.bottomIndex===240 &&
            CT_REPLAY.frames[240].holdUntil===2.5 && !s.guideVisible; }"""), 'initial state')
        yield page, len(seen)
        check(not errors and seen == set(urls), 'page or network failure')
    finally:
        ctx.close()


def capture(browser, archive, stamps, directory=None):
    with player(browser, archive, directory, record=True) as (page, resources):
        print('Local A/B ready' if directory else 'Original ready', file=sys.stderr, flush=True)
        ui = exercise(page) if directory else {}
        play = page.locator('#play')
        play.evaluate(CLOCK)
        play.click()
        live, rim = [], []
        for ms in sorted([*stamps, *RIM_MS]):
            sample = page.evaluate('ms=>readPose(ms)', ms)
            if ms in RIM_MS:
                rim.append(sample)
                continue
            live.append(sample)
            if len(live) % 10 == 0 or ms == stamps[-1]:
                print('B' if directory else 'A', len(live), '/', len(stamps), file=sys.stderr, flush=True)
        renderer = page.evaluate("""() => {
          const gl=document.querySelector('canvas').getContext('webgl2');
          const ext=gl.getExtension('WEBGL_debug_renderer_info');
          return !gl.isContextLost() && ext && gl.getParameter(ext.UNMASKED_RENDERER_WEBGL);
        }""")
        check(renderer, 'WebGL failure')
        return dict(renderer=renderer, resources=resources, samples=live, ui=ui, rim=rim,
                    endpoint=page.evaluate(ROUNDTRIP) if directory else None)


def observe(path, chromium):
    raw = rp.archive_bytes(path)
    with zipfile.ZipFile(io.BytesIO(raw)) as z, tempfile.TemporaryDirectory() as private:
        directory = Path(private)/'ab'
        sha = ab.install(path, directory)
        for name in z.namelist():
            original = z.read(name)
            expected = ab.patch(original) if name == 'viewer.js' else original
            check((directory/name).read_bytes() == expected, 'unexpected installed bytes')
        a, b, _ = plan(rp.payload(z)['frames'])
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=chromium,
                                         args=['--use-angle=swiftshader', '--enable-unsafe-swiftshader'])
            try:
                variant = capture(browser, z, b, directory)
                original = capture(browser, z, a)
                check(original['renderer'] == variant['renderer'], 'renderer changed')
                check(hashlib.sha256(path.read_bytes()).hexdigest() == rp.ZIP, 'input changed')
                return dict(chromium=browser.version, viewer=sha, A=original, B=variant)
            finally:
                browser.close()


def main():
    parser = argparse.ArgumentParser(description='Open the private A/B in a local Chromium window.')
    parser.add_argument('zip', type=Path)
    parser.add_argument('--chromium', default='/usr/bin/chromium')
    args = parser.parse_args()
    with zipfile.ZipFile(io.BytesIO(rp.archive_bytes(args.zip))) as z, tempfile.TemporaryDirectory() as tmp:
        directory = Path(tmp)/'ab'
        ab.install(args.zip, directory)
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=args.chromium, headless=False)
            try:
                with player(browser, z, directory) as (page, _):
                    page.wait_for_event('close', timeout=0)
            finally:
                browser.close()


if __name__ == '__main__':
    main()
