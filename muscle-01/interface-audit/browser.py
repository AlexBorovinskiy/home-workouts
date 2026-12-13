"""Optional integration check of the original offline entry point, without changing the page."""
import os
from pathlib import Path
import runpy
from threading import Thread

import numpy as np
from playwright.sync_api import sync_playwright


def check_viewer(pilot, reg, times, points, actual, error):
    root = Path(__file__).resolve().parents[1]
    for name in ('serve.py', 'index.html'):
        assert (root / name).read_bytes() == pilot(name), 'UI checkout differs from af08353: ' + name
    serve = runpy.run_path(str(root / 'serve.py'))
    with serve['HTTPServer'](('127.0.0.1', 0), serve['Viewer']) as server, sync_playwright() as pw:
        url = f'http://127.0.0.1:{server.server_port}/index.html'
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            browser = pw.chromium.launch(executable_path=os.getenv('CHROMIUM', '/usr/bin/chromium'))
            page = browser.new_page()
            failures = []
            page.on('pageerror', lambda exc: failures.append(str(exc)))
            page.on('request', lambda req: failures.append(req.url) if req.url != url else None)
            page.route('**/*', lambda r: r.continue_() if r.request.url == url else r.abort())
            assert page.goto(url).ok
            assert 'СИНТЕТИЧЕСКИЙ' in page.locator('strong').inner_text()
            data = page.evaluate('data')
            assert data['reg'] == reg and data['t'] == times and set(data['points']) == set(points)
            ids = list(reg['muscles'])
            assert page.locator('#rows label').evaluate_all(
                'rows => rows.map(row => row.childNodes[1].textContent.trim())') == ids
            shown = page.evaluate("""() => t.map((_, i) => {
                seek.value = i
                seek.dispatchEvent(new Event('input'))
                if (!stamp.textContent.trim().startsWith((i+1)+'/309 ')) throw Error('frame '+i)
                return [...document.querySelectorAll('output')].map(o => o.value.split('/').map(Number))
            })""")
            # One path visible at a time. Only the three Achilles members should show white.
            boxes = page.locator('#rows input')
            for box in boxes.all():
                box.uncheck()
            white = []
            for i, mid in enumerate(ids):
                boxes.nth(i).check()
                if page.evaluate("""() => {
                    const pixels = a.getImageData(0,0,leg.width,leg.height).data
                    for(let i=0;i<pixels.length;i+=4)
                        if(pixels[i]===255 && pixels[i+1]===255 && pixels[i+2]===255 && pixels[i+3]===255) return true
                    return false
                }"""):
                    white.append(mid)
                boxes.nth(i).uncheck()
            assert white == reg['achilles']['members'] and not failures, (white, failures)
            browser.close()
        finally:
            server.shutdown()
            thread.join()
    displayed = np.asarray(shown)
    return dict(entry='loopback /index.html', frames=len(shown), white_when_alone=white,
                max_L_m=error(data['L'], actual, 'payload length'),
                max_point_component_m=max(error(data['points'][k], v, k, 5e-9+1e-15) for k,v in points.items()),
                max_display_L_mm=error(displayed[:,:,0], actual*1000, 'display length', 0.005+1e-12),
                max_display_delta_mm=error(displayed[:,:,1], (actual-actual[0])*1000, 'display delta', 0.005+1e-12))
