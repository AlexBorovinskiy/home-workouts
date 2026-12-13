import json
from pathlib import Path
from copy import deepcopy
from playwright.sync_api import sync_playwright
import numpy as np
from build import GRID, inputs, evaluate, PATHS


def check(reg):
    assert reg['units']=='m' and reg['side']=='R' and reg['frame']=='data_sym local'
    for name,path in PATHS.items():
        assert reg['muscles'][name]['path']==path
    assert reg['achilles']['path']==['join','heel']
    for key,(bone,*offset) in GRID.items():
        point = reg['points'][key]
        assert point['body']==bone
        expected = knee+(knee[1]-floor)*np.array(offset)/20
        np.testing.assert_allclose((matrices[bone][0]@np.r_[point['xyz'],1])[:3],expected,atol=1e-10,rtol=0)


frames,matrices,floor = inputs()
knee = np.array(frames[0]['knee_centre_right'])
reg = json.loads(Path('registry.synthetic.json').read_text())
check(reg)
for fault in ['bone','units','registration','shift']:
    bad = deepcopy(reg)
    p = bad['points']['gm']
    if fault=='bone':
        p['body']='tibia'
    elif fault=='units':
        bad['units']='mm'
    elif fault=='registration':
        p['xyz']=list(knee)
    else:
        p['xyz'][0]+=.001
    try:
        check(bad)
    except AssertionError:
        print('Rejected',fault)
    else:
        raise AssertionError(fault)

_,lengths=evaluate(reg,matrices)
from serve import HTTPServer, Viewer
from threading import Thread
server=HTTPServer(("127.0.0.1",0),Viewer)
Thread(target=server.serve_forever,daemon=True).start()
url=f"http://127.0.0.1:{server.server_port}/index.html"
with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox'])
    page=browser.new_page()
    errors=[]
    page.on('pageerror',lambda e: errors.append(str(e)))
    page.on('request',lambda r: errors.append(r.url) if r.url!=url else None)
    page.route('**/*',lambda route: route.continue_() if route.request.url==url else route.abort())
    page.goto(url)
    print(page.title(),errors)
    for i in range(309):
        actual=page.evaluate("""i=>{seek.value=i;seek.dispatchEvent(new Event('input'));
          return [...document.querySelectorAll('output')].map(o=>parseFloat(o.value))}""",i)
        np.testing.assert_allclose(actual,[1000*x[i] for x in lengths.values()],atol=.00501,rtol=0)
    for box in page.locator('input[type=checkbox]').all():
        box.uncheck()
    assert page.evaluate('[a,g].map(c=>c.getImageData(0,0,c.canvas.width,c.canvas.height).data.some(Boolean))')==[False,True]
    for box in page.locator('input[type=checkbox]').all():
        box.check()
    for j in range(4):
        page.select_option('#view',index=j)
        page.click('#play')
        page.wait_for_function("running && +seek.value>50")
        page.screenshot(path='/tmp/view%d.png'%j)
        page.wait_for_function("!running && +seek.value===308",timeout=8000)
    assert not errors,errors
    browser.close()
    print('Offline OK, 309 frames, 5 toggles, 4 replays')
