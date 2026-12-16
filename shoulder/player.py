"""Observe the unmodified local player. Keep world matrices and camera positions in memory."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from tempfile import TemporaryDirectory
from threading import Thread

import numpy as np

VIEWS = {'front': [1, .075, 0], 'side': [0, .055, 1]}  # pinned viewer.js, setView


def projected_separation(view, camera, height, points):
    """Pixel distance between two model points. No depth/visibility assertion."""
    back = np.array(VIEWS[view]) / np.linalg.norm(VIEWS[view])
    right = np.cross([0, 1, 0], back)
    right /= np.linalg.norm(right)
    up = np.cross(back, right)
    delta = points - camera
    depth = -delta @ back
    if not (depth > .01).all():
        raise ValueError('projection behind near plane')
    xy = (delta @ np.stack([right, up]).T) / depth[:, None]
    return float(np.linalg.norm(xy[1] - xy[0]) * height / (2 * np.tan(np.deg2rad(18))))


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def observe(archive, replay, keys):
    """Only call on a hash-checked archive. Use actual UI controls and a timed Play probe."""
    from playwright.sync_api import sync_playwright

    errors = []
    with TemporaryDirectory() as tmp, sync_playwright() as pw:
        archive.extractall(tmp)
        with ThreadingHTTPServer(('127.0.0.1', 0), partial(Quiet, directory=tmp)) as server:
            Thread(target=server.serve_forever, daemon=True).start()
            origin = 'http://127.0.0.1:%d/' % server.server_port
            browser = pw.chromium.launch(executable_path='/usr/bin/chromium', args=[
                '--use-angle=swiftshader', '--enable-unsafe-swiftshader'])
            try:
                page = browser.new_page(viewport={'width': 640, 'height': 720},
                                        device_scale_factor=1, service_workers='block')
                page.set_default_timeout(120000)

                def route(r):
                    if r.request.url.startswith(origin):
                        return r.continue_()
                    errors.append('off-origin request')
                    r.abort()

                page.route('**/*', route)
                page.on('pageerror', lambda exc: errors.append('JS error'))
                response = page.goto(origin + 'index.html')
                if response.body() != archive.read('index.html') or page.evaluate(
                        'CT_REPLAY.meshes') != replay['meshes']:
                    raise ValueError('player / mesh mapping')
                height = page.locator('canvas').evaluate('el => el.height')
                renderer = page.evaluate("""() => {
                  const gl=document.querySelector('canvas').getContext('webgl2');
                  const ext=gl.getExtension('WEBGL_debug_renderer_info');
                  return !gl.isContextLost() && ext && gl.getParameter(ext.UNMASKED_RENDERER_WEBGL);
                }""")

                def state(k, view, seconds):
                    row = replay['frames'][k]
                    s = page.evaluate('getCtReplayState()')
                    if (errors or not renderer or s['activeView'] != view or s['index'] != k
                            or s['playbackTime'] != seconds or s['depthMm'] != row['pelvisDropMm']
                            or not s['drawCalls'] or not s['triangles'] or s['matrices'] != row['matrices']):
                        raise ValueError(f'live world matrices / state at {k} {view}')
                    return s['camera']

                cameras = {}
                for k in keys:
                    if k == 0:
                        page.locator('#standing').click()
                    elif k == 240:
                        page.locator('#bottom').click()
                    else:
                        page.locator('#frame').fill(str(k))
                    cameras[k] = {}
                    for view in VIEWS:
                        page.locator(f'[data-view="{view}"]').click()
                        cameras[k][view] = state(k, view, replay['frames'][k]['t'])
                # One controlled animation tick, starting from the selected bottom key.
                page.clock.install(time=1700000000000)
                page.clock.pause_at(1700000060000)
                page.locator('#play').click()
                page.clock.fast_forward(250)
                state(240, 'side', 2.25)
                if not page.evaluate('getCtReplayState().playing'):
                    raise ValueError('Play not active')
                return cameras, dict(chromium=browser.version, renderer=renderer, canvasHeight=height,
                                     views=list(VIEWS), keys=keys, exactWorldMatricesPerView=160,
                                     playHoldSeconds=2.25, offOriginRequests=0)
            finally:
                browser.close()
                server.shutdown()
