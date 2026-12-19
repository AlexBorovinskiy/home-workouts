"""Exercise the final, hash-bound ZIP through the bundled server and unmodified browser controls."""
import argparse
import json
from pathlib import Path
from time import monotonic

from pop53_pins import (NAME, POP_ZIP, HEADS, archive, private, canonical, put, require, sha, parents)
from offline_play import browser, launch

PANEL = ("deform","before","after")
LABEL = ("B+POP","C","v5.3")
LOCK = ("time","index","alpha","matrices","camera","cameraQuaternion","projection","cameraTarget",
        "zoom","selected","showNames","ghost","loop","playing","nearJoin","nearKnee","full","speed","septum")
POP = "popliteus"
PLAY = """() => {
  window.measured=[];
  const btn = document.getElementById("play");
  const start = performance.now();
  btn.click();
  function observe() {
    const s = getMuscle04State();
    const token = JSON.stringify([s.matrices,s.layers.map(x=>x.controls)]);
    const id = measured.length;
    measured.push({time:s.time,index:s.index,alpha:s.alpha,phase:document.getElementById("phase").textContent,
      elapsed:(performance.now()-start)/1000, version:s.version, playing:s.playing,
      held: s.time>=2 && s.time<=2.5 ? token : null,
      triangles:s.triangles, shown:s.layers.filter(x=>x.visible).length});
    if (s.playing) requestAnimationFrame(observe);
  }
  requestAnimationFrame(observe);
}"""


def state(pg):
    return pg.evaluate("getMuscle04State()")


def visible(s):
    return [q["id"] for q in s["layers"] if q["visible"]]


def click(pg, name):
    pg.locator("#"+name).click(timeout=25000)


def seek(pg, t):
    pg.evaluate("""time=>{let e=document.getElementById('seek');
        e.value=String(time);e.dispatchEvent(new Event('input'));}""",t)


def locked(a,b):
    for k in LOCK:
        require(a[k]==b[k], "switch "+k)
    require(visible(a)==visible(b), "visibility changed")


def switch(pg):
    before = state(pg)
    for mode, name in zip(PANEL,LABEL,strict=True):
        click(pg,mode)
        now = state(pg)
        require(now["version"]==name and len(now["layers"])==13, "tracks")
        locked(before,now)
    require(before["version"]!="v5.3" or before["layers"]==now["layers"], "repeat")


def play(pg, label):
    pg.keyboard.press("Home")
    initial = state(pg)
    require(not initial["playing"] and initial["time"]==0 and not initial["loop"], "play setup")
    pg.evaluate(PLAY)
    pg.wait_for_function("()=>window.measured.length && !measured.at(-1).playing",timeout=75000)
    rows = pg.evaluate("window.measured")
    end = state(pg)
    times = [r["time"] for r in rows]
    held = [x.pop("held") for x in rows]
    frozen = [x for x in held if x is not None]
    require(len(set(frozen))<=1 and all(r["alpha"]==0 and r["index"]==154
            and r["phase"]=="Удержание" for r,s in zip(rows,held) if s is not None), "moving hold")
    require(times==sorted(times) and any(0<t<2 for t in times) and any(2.5<t<4.5 for t in times)
            and times[-1]==4.5 and end["index"]==308 and not end["playing"], "natural playback")
    require(all(r["version"]==initial["version"] and r["triangles"]>0 and r["shown"]==13
            for r in rows), "replay layers")
    for field in ("matrices","layers","projection","cameraTarget","zoom","version","selected"):
        require(initial[field]==end[field],"return "+field)
    report = dict(test=label, observed=len(rows), sampledHold=len(frozen),
                  speed=initial["speed"], track=initial["version"], elapsed=rows[-1]["elapsed"],rows=rows)
    print(label, "frames",len(rows),"hold",len(frozen),"seconds",round(rows[-1]["elapsed"],3), flush=True)
    return report


def continuous_switch(pg):
    pg.keyboard.press("Home")
    if state(pg)["speed"] == 1:
        click(pg,"speed")
    click(pg,"play")
    pg.wait_for_function("()=>getMuscle04State().time>0",timeout=15000)
    result = pg.evaluate("""keys=>{
      let tests=0;
      for (const id of ['before','deform','after']) {
        const a=getMuscle04State();
        document.getElementById(id).click();
        const b=getMuscle04State();
        if (!b.playing || a.version===b.version) throw Error('mode');
        for (const k of keys)
          if (JSON.stringify(a[k])!==JSON.stringify(b[k])) throw Error('switch '+k);
        if (!b.layers.every(x=>x.visible)) throw Error('layer hidden');
        tests++;
      }
      document.getElementById('play').click();
      return [tests,getMuscle04State().time];
    }""",list(LOCK))
    now = state(pg)
    require(not now["playing"] and 0<now["time"]<4.5, "pause")
    click(pg,"play")
    pg.wait_for_function("t=>getMuscle04State().time>t",arg=now["time"],timeout=15000)
    if state(pg)["playing"]:
        click(pg,"play")
    return result


def controls(pg, out):
    seek(pg,1.234567)
    s = state(pg)
    require(abs(s["time"]-1.234567)<1.e-12 and 0<s["alpha"]<1, "arbitrary")
    switch(pg)
    click(pg,"next")
    click(pg,"prev")
    require(state(pg)["index"]==s["index"] and state(pg)["alpha"]==0, "steps")
    click(pg,"hold")
    require(state(pg)["index"]==154 and state(pg)["time"]==2.25, "pause segment")
    choices = [x["id"] for x in state(pg)["layers"]]
    for k in choices:
        selector = pg.locator(f'[data-layer="{k}"] .solo')
        selector.click()
        require(visible(state(pg))==[k], "isolation "+k)
        if k in ("popliteus","flexor_digitorum_longus","flexor_hallucis_longus",*HEADS):
            switch(pg)
        selector.click()
        require(len(visible(state(pg)))==13,"restore all")
    click(pg,"bones")
    require(not visible(state(pg)), "skeleton")
    switch(pg)
    for group,count in (("chain",4),("posterior_deep",4),("withSol",5),("anterior",3),("lateral",2),
                        ("all",13)):
        click(pg,group)
        v = visible(state(pg))
        require(len(v)==count and (group not in ("posterior_deep","withSol") or POP in v),group)
    for button,field in (("septum","septum"),("tags","showNames"),("ghost","ghost"),("full","full"),("loop","loop")):
        start = state(pg)[field]
        click(pg,button)
        require(state(pg)[field]!=start,"toggle "+button)
        click(pg,button)
        require(state(pg)[field]==start,"restore "+button)
    for mode in ["overview","front","medial","lateral","knee","back","join"]:
        pg.locator(f'[data-view="{mode}"]').click()
        require(pg.locator(f'[data-view="{mode}"]').get_attribute("aria-pressed")=="true",mode)
        if mode in ("join","knee"):
            switch(pg)
    z = state(pg)["zoom"]
    click(pg,"plus")
    require(state(pg)["zoom"]>z, "zoom")
    click(pg,"minus")
    old = state(pg)
    rect = pg.locator("#stage canvas").bounding_box()
    x,y = rect["x"]+.48*rect["width"],rect["y"]+.5*rect["height"]
    pg.mouse.move(x,y)
    pg.mouse.down()
    pg.mouse.move(x+72,y+24,steps=4)
    pg.mouse.up()
    require(state(pg)["cameraQuaternion"]!=old["cameraQuaternion"], "rotation")
    switch(pg)
    click(pg,"reset")
    click(pg,"cuts")
    for i in range(4):
        pg.locator(f'[data-cut="{i}"]').click()
        require(state(pg)["cutLevel"]==i and pg.locator(f'[data-level="{i}"]').is_visible(), "sections")
    click(pg,"closeCut")
    click(pg,"info")
    require(pg.locator("#reading").is_visible() and "v5.3" in pg.locator("#read-title").inner_text(), "about")
    click(pg,"close")
    for btn,t in (("down",1),("up",3.5),("hold",2.25)):
        click(pg,btn)
        require(state(pg)["time"]==t, "segments")
    pg.locator('[data-view="back"]').click()
    sizes = []
    for width,height in ((1100,720),(768,910),(390,780),(360,720),(320,680),(844,390)):
        pg.set_viewport_size({"width":width,"height":height})
        pg.evaluate("() => new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(()=>resolve())))")
        layout = pg.evaluate("""()=>{const h=document.querySelector('header');
          let items=Array.from(h.querySelectorAll('button')).map(el=>el.getBoundingClientRect());
          return [h.scrollWidth-h.clientWidth,items.every(r=>r.left>=0 && r.right<=innerWidth+.5),
             document.getElementById('view').clientHeight];}""")
        sizes.append([width,height,*layout])
        if width==390:
            pg.screenshot(path=out/"phone.png")
    print("layout", sizes, flush=True)
    require(all(e<=1 and ok and v>80 for _,_,e,ok,v in sizes),"small viewport")
    return dict(solo=len(choices),views=7,cuts=4,layouts=sizes)


def compare_frames(pg,out):
    pg.keyboard.press("Home")
    pg.screenshot(path=out/"standing.png")
    click(pg,"hold")
    click(pg,"tags")
    pg.locator('[data-view="join"]').click()
    state0=state(pg)
    for mode,name in zip(PANEL,LABEL,strict=True):
        click(pg,mode)
        locked(state0,state(pg))
        pg.locator("#stage canvas").screenshot(path=out/(mode+".png"))
    pg.locator('[data-view="back"]').click()
    click(pg,"tags")


def smoke(path, digest, capture=False):
    out = private()/("ui-"+digest[:12])
    out.mkdir(exist_ok=True,mode=0o700)
    with browser() as b, launch(b,path,digest,(1280,820)) as (pg, info):
        print(info,flush=True)
        start = state(pg)
        require(len(visible(start))==13 and start["version"]=="v5.3" and start["triangles"]>0, "startup")
        compare_frames(pg,out)
        print("snapshots ready", flush=True)
        if not capture:
            info["switch"]=continuous_switch(pg)
            info["controls"]=controls(pg,out)
    if not capture:
        put(out/"controls.json",canonical(info))
    print("offline controls OK",flush=True)


def natural(path,digest):
    results = []
    with browser() as b, launch(b,path,digest,(960,720)) as (pg, info):
        results.append(play(pg,"normal"))
        click(pg,"speed")
        click(pg,"speed")
        results.append(play(pg,"quarter"))
        require(results[-1]["sampledHold"]>0,"no sampled hold")
        pg.keyboard.press("Home")
        pg.locator('[data-view="join"]').click()
        click(pg,"speed")
        results.append(play(pg,"join"))
        info["replays"] = results
    output = private()/("play-"+digest[:12]+".json")
    print("real Play",put(output,canonical(info)),flush=True)


if __name__=="__main__":
    p = argparse.ArgumentParser()
    p.add_argument("sha")
    p.add_argument("--name",default=NAME)
    p.add_argument("--mode",choices=["controls","capture","play"],default="controls")
    args = p.parse_args()
    item = private()/args.name
    if args.mode=="play":
        natural(item,args.sha)
    else:
        smoke(item,args.sha,args.mode=="capture")
