"""Private visual checks at the same pose and camera. Never ship screenshots in the public tree."""
import argparse
from io import BytesIO
import numpy as np
from PIL import Image

from pop53_pins import NAME, private, canonical, put, require, sha
from test_player import browser, launch, state, click, locked, visible


def inspect_views(digest):
    root=private()/("ui-"+digest[:12])
    root.mkdir(mode=0o700,exist_ok=True)
    with browser() as b,launch(b,private()/NAME,digest,(1270,820)) as (pg,info):
        click(pg,"tags")
        views=[]
        for phase,angle,steps in (("down","back",1),("hold","medial",2),("hold","lateral",2),
                                  ("hold","join",-1),("up","back",1),("hold","knee",0)):
            click(pg,phase)
            pg.locator(f'[data-view="{angle}"]').click()
            for _ in range(abs(steps)):
                click(pg,"plus" if steps>0 else "minus")
            start=state(pg)
            require(len(visible(start))==13,"all visible")
            pictures=[]
            for button in ("before","after"):
                click(pg,button)
                locked(start,state(pg))
                png=pg.locator("#stage canvas").screenshot(timeout=45000)
                (root/(phase+"-"+angle+"-"+button+".png")).write_bytes(png)
                pictures.append(np.asarray(Image.open(BytesIO(png))).astype(int))
            pixels=np.any(pictures[0]!=pictures[1],axis=-1)
            row=dict(phase=phase,angle=angle,time=start["time"],zoom=start["zoom"],step=steps,
                     changedPixels=int(pixels.sum()),total=pixels.size)
            print(row,flush=True)
            views.append(row)
    require(sum(v["changedPixels"] for v in views)>0,"no visible change")
    print("paired images",put(root/"views.json",canonical(dict(info=info,views=views))))


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("digest")
    inspect_views(ap.parse_args().digest)
