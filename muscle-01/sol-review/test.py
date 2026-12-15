"""Single-browser acceptance test of the local entry. No images or saved geometry."""
import copy
import json
import os
import subprocess
import sys
from tempfile import TemporaryDirectory
from pathlib import Path
from urllib.request import urlopen
from urllib.error import HTTPError

import numpy as np
from playwright.sync_api import sync_playwright, expect

from geometry import ROOT, BONES, VIEWS, load, matrix, sha, decode
from seeds import generate


def download(page):
    with page.expect_download() as event:
        page.click("#save")
    file = event.value
    assert file.suggested_filename == "SOL-right.review.json"
    raw = file.path().read_bytes()
    file.delete()
    return raw


def upload(page, raw, valid):
    with page.expect_response("**/validate") as response:
        page.set_input_files("#file", {"name": "test.review.json", "mimeType": "application/json", "buffer": raw})
    assert response.value.status == (200 if valid else 400)
    expect(page.locator("#status")).to_contain_text("Открыто" if valid else "Отказ")
    expect(page.locator("#save")).to_be_enabled()


def visible_pixel(page):
    # Read only the rendered colour buffer. Pick a visible surface pixel near centre.
    return page.locator("#surface").evaluate("""c=>{
      const w=c.width,h=c.height, rgba=c.getContext('2d').getImageData(0,0,w,h).data
      let best=Infinity,x,y,num=0
      for(let k=0;k<w*h;k++){
        if (!rgba[4*k+3]) continue
        num++
        const i=k%w,j=Math.floor(k/w)
        const d=(i-w/2)**2+(j-h/2)**2
        if(d<best){best=d;x=i;y=j}
      }
      return {x:x+.5,y:y+.5,w,h,num}
    }""")


def verify_pick(tri, meta, view, pixel, chosen):
    """Independent line/plane intersections against original triangles in full view."""
    right, up = np.array(VIEWS[view])
    eye = np.cross(right, up)
    pose = matrix(meta["localToStanding"])
    faces = tri.astype(float) @ pose[:3, :3].T + pose[:3, 3]
    uv = faces.reshape(-1, 3) @ np.array([right, up]).T
    centre = (uv.max(0) + uv.min(0)) / 2
    dims = np.array([pixel["w"], pixel["h"]])
    scale = .91 * np.min(dims / np.ptp(uv, axis=0))
    xy = centre + (np.array([pixel["x"], pixel["y"]]) - dims/2)*[1,-1]/scale
    origin = xy[0]*right + xy[1]*up
    a, b, c = faces.transpose(1,0,2)
    n = np.cross(b-a, c-a)
    denom = n @ eye
    d = np.divide(((a-origin)*n).sum(1), denom, where=denom!=0, out=np.zeros(len(n)))
    hit = origin + d[:,None]*eye
    inside = denom!=0
    for v, w in ((a,b), (b,c), (c,a)):
        inside &= (np.cross(w-v, hit-v)*n).sum(1) >= 0
    ids = np.flatnonzero(inside)
    assert len(ids) and ids[d[ids].argmax()] == chosen, (view, chosen)
    return pose[:3,:3].T @ (hit[chosen]-pose[:3,3])


def exercise(page, url, meta, tri, temp):
    page.goto(url)
    expect(page.locator("#status")).to_contain_text("3 буфера проверены")
    seed = download(page)
    assert seed == (ROOT/"seeds.json").read_bytes().replace(b"\r\n", b"\n")
    doc = json.loads(seed)
    assert doc["patches"] == generate(meta, tri)
    assert not any(doc['landmarks'].values())
    edited = {}
    for name in BONES:
        page.click(f'[data-bone="{name}"]')
        for view in ("anterior","superior","inferior","lateral","medial","posterior"):
            page.click(f'[data-view="{view}"]')
            pixel = visible_pixel(page)
            assert pixel["num"]>1000
            click = dict(x=pixel["x"], y=pixel["y"])
            page.locator("#surface").click(position=click)
            picked = int(page.input_value("#face"))
            expected = verify_pick(tri[name],meta["bones"][name],view,pixel,picked)
        page.locator("#groups button").last.click()
        page.click('[data-mode="add"]')
        page.locator("#surface").click(position=click)
        expect(page.locator("#groups button").last).to_contain_text("1")
        page.click("#undo")
        expect(page.locator("#groups button").last).to_contain_text("0")
        page.click("#redo")
        page.fill("#note", "review "+name)
        page.click('[data-mode="mark"]')
        page.fill("#label","QA probe")
        page.locator("#surface").click(position=click)
        expect(page.locator("#marks li")).to_have_count(1)
        edited[name]=(picked,expected)
        page.fill("#face",str(len(tri[name])))
        page.click("#assign")
        expect(page.locator("#status")).to_contain_text("Неверный индекс")
        page.click("#all")
    print("PASS 3 bones × 6 nearest-face checks, paint/undo/redo, landmarks, index range")
    changed = download(page)
    assert changed != seed and download(page) == changed
    payload = json.loads(changed)
    for name,(i,pos) in edited.items():
        key="R."+name+".uncertain"
        assert payload["patches"][name][key]==[i] and payload["notes"][key]=="review "+name
        mark,=payload["landmarks"][name]
        assert mark["face"]==i and mark["view"]=="posterior"
        np.testing.assert_allclose(mark["localM"],pos,atol=1e-10,rtol=0)
    file=Path(temp)/"private.review.json"
    file.write_bytes(changed)
    check = subprocess.check_output([sys.executable,"-B",str(ROOT/"review.py"),"--check",str(file)])
    assert sha(changed).encode() in check
    upload(page, seed, True)
    assert download(page)==seed
    upload(page, changed, True)
    assert download(page)==changed
    print("PASS repeat downloads, CLI --check, import/export round trip",sha(seed))
    for label in ("hash","units","index","negative","fraction","duplicate","body","axis","landmark","side","overlap"):
        bad = copy.deepcopy(payload)
        b = bad["meta"]["bones"]["fibula"]
        faces = bad["patches"]["fibula"]["R.fibula.uncertain"]
        if label=="hash": b["mesh_sha256"]="0"*64
        if label=="units": bad["meta"]["units"]="mm"
        if label=="index": faces[0]=b["faceCount"]
        if label=="negative": faces[0]=-1
        if label=="fraction": faces[0]=.25
        if label=="duplicate": faces.append(faces[0])
        if label=="body": b["body"]="tibia"
        if label=="axis": b["localToStanding"][0]*=-1
        if label=="landmark": bad["landmarks"]["fibula"][0]["localM"][1]+=.001
        if label=="side": bad["meta"]["side"]="L"
        if label=="overlap": bad["patches"]["fibula"]["R.fibula.head"].append(faces[0])
        upload(page,json.dumps(bad).encode(),False)
        expect(page.locator("#status")).to_contain_text("Отказ")
    assert download(page)==changed
    print("PASS 11 invalid imports rejected without session changes")
    # Pointer strokes must round-trip to the original face sets after undo.
    page.click('[data-bone="calcaneus"]')
    page.locator("#groups button").last.click()
    page.click('[data-mode="add"]')
    page.locator("#radius").press("End")
    pixel=visible_pixel(page)
    box=page.locator("#surface").bounding_box()
    x,y=box["x"]+pixel["x"],box["y"]+pixel["y"]
    page.mouse.move(x,y)
    page.mouse.down()
    page.mouse.move(x+25,y+12,steps=3)
    page.mouse.up()
    painted=json.loads(download(page))
    key="R.calcaneus.uncertain"
    area=painted["patches"]["calcaneus"][key]
    assert len(area)>1
    page.click('[data-mode="erase"]')
    page.mouse.click(x,y)
    erased=json.loads(download(page))["patches"]["calcaneus"][key]
    assert len(erased)<len(area)
    page.click("#undo")
    page.click("#undo")
    assert download(page)==changed
    page.fill("#face",str(area[-1]))
    page.click("#locate")
    page.click("#assign")
    page.click("#all")
    page.click("#clear")
    assert not json.loads(download(page))["patches"]["calcaneus"][key]
    page.click("#undo")
    if area[-1] not in payload["patches"]["calcaneus"][key]:
        page.click("#undo")
    assert download(page)==changed
    page.uncheck("#colors")
    expect(page.locator('[data-mode="inspect"]')).to_have_attribute("aria-pressed","true")
    page.check("#colors")
    for width in (390,1024,1440):
        page.set_viewport_size({"width":width,"height":900})
        assert page.evaluate("document.documentElement.scrollWidth<=window.innerWidth")
        assert page.locator(".faceTools button").evaluate_all("els=>els.every(e=>e.scrollWidth<=e.clientWidth+1)")
    print("PASS brush stroke, erase, undo, numeric edit, clear, mask visibility and layout")
    # Corrupt actual response bytes before browser SHA verification.
    def corrupt(route):
        r=route.fetch()
        data=r.body()
        route.fulfill(response=r,body=bytes([data[0]^1])+data[1:])
    page.route("**/positions/fibula",corrupt)
    page.reload()
    expect(page.locator("#status")).to_contain_text("SHA-256 / fibula")
    expect(page.locator("#save")).to_be_disabled()
    print("PASS browser rejected corrupt position buffer")


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("Assertions required")
    meta,tri=load()
    for k in BONES:
        try:
            decode(tri[k].tobytes()[:-1],{"positionsF32LESha256":meta["bones"][k]["mesh_sha256"]})
        except ValueError as e:
            assert str(e)=="positions SHA-256"
        else:
            raise AssertionError("unverified positions")
    server=subprocess.Popen([sys.executable,"-B",str(ROOT/"review.py"),"--port","0"],
                            stdout=subprocess.PIPE,text=True)
    try:
        url=server.stdout.readline().strip()
        assert url.startswith("http://127.0.0.1:")
        try:
            urlopen(url+"positions/tibia")
        except HTTPError as e:
            assert e.code==403
        else:
            raise AssertionError("unrestricted raw URL")
        with TemporaryDirectory() as temp, sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=os.getenv("CHROMIUM","/usr/bin/chromium"),
                                       args=["--disable-gpu"])
            page=browser.new_page(viewport={"width":1320,"height":960})
            errors=[]
            page.on("pageerror",lambda e:errors.append(str(e)))
            page.on("request",lambda r:errors.append(r.url) if not r.url.startswith(url) else None)
            page.route("**/*",lambda r:r.continue_() if r.request.url.startswith(url) else r.abort())
            exercise(page,url,meta,tri,temp)
            assert not errors,errors
            print("PASS loopback only, no JS errors. Chromium",browser.version)
            browser.close()
    finally:
        server.terminate()
        server.wait(timeout=5)
