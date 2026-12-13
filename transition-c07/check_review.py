from playwright.sync_api import sync_playwright
from http.server import ThreadingHTTPServer,SimpleHTTPRequestHandler
from threading import Thread
import csv
from PIL import Image
from pathlib import Path
table=list(csv.DictReader(open('times.csv')))
server=ThreadingHTTPServer(('127.0.0.1',0),SimpleHTTPRequestHandler)
Thread(target=server.serve_forever,daemon=True).start()
with sync_playwright() as p:
    b=p.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox'])
    page=b.new_page()
    page.goto(f'http://127.0.0.1:{server.server_port}/index.html')
    for phase,k in [('Спуск',132),('Подъём',196)]:
        page.get_by_text(phase,exact=True).click()
        assert f'ключ {k}' in page.locator('#label').inner_text()
        for direction in [-1,1]:
            page.get_by_text(phase,exact=True).click()
            page.keyboard.press('Shift+ArrowRight' if direction==1 else 'Shift+ArrowLeft')
            assert f'ключ {k+direction}' in page.locator('#label').inner_text()
    for i,r in enumerate(table):
        src,w,h=page.evaluate("""async i=>{go(i);const im=document.querySelector('img');await im.decode();return [im.getAttribute('src'),im.naturalWidth,im.naturalHeight]}""",i)
        assert (src,w,h)==(r['png'],1080,624)
        im=Image.open(src)
        for x in [0,540]:
            assert im.crop((x,0,x+540,600)).getextrema()[1]>200
    assert page.request.get(page.locator('a').first.evaluate('a=>a.href')).body()==Path('times.csv').read_bytes()
    b.close()
server.shutdown()
print('64 pairs decoded; key controls, dimensions, bilateral panels and CSV OK')
