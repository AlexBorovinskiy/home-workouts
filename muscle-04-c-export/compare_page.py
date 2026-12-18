"""Optional five-pose author check against the unchanged page, offline in Chromium."""
import argparse
import os
from pathlib import Path
import sys

from playwright.sync_api import Error, sync_playwright

from c_input import ACH, NAMES, Rejected, load, require
from export_c import read_c


# Use the original seek handler directly with binary64 t. Assigning to the HTML
# range first can quantize a key. Never replace a function, mesh or UI element.
INSPECT = """async ([t,names]) => {
  const sha = async a => Array.from(new Uint8Array(
    await crypto.subtle.digest('SHA-256',a)),x=>x.toString(16).padStart(2,'0')).join('');
  document.getElementById('seek').oninput({target:{valueAsNumber:t}});
  const s = getMuscle04State(true);
  if (s.display.mode !== 'C' || s.version !== 'v2-deform' || s.playing || s.side !== 'R')
    throw Error('mode');
  const {meshes} = JSON.parse(document.getElementById('model').textContent);
  const transforms = Object.fromEntries(meshes.map((m,i)=>[m.body,s.matrices[i]]));
  const parts = {};
  for (const id of names) {
    const p = s.layers.find(part=>part.id===id);
    if (!p.visible || p.status.attachments!=='synthetic' || p.status.force!=='none')
      throw Error('display status');
    parts[id] = {xyz:await sha(new Float32Array(p.position)), faces:await sha(new Int32Array(p.index)),
                 cap:p.capIndex, uv:capPoints(id), controls:p.controls};
  }
  return {time:s.time,index:s.index,alpha:s.alpha,hold:s.holdUntil,source:s.display.source,
          profile:s.display.profile,transforms,parts};
}"""


def compare(source, examples):
    _, _, html, _ = read_c(source.read_bytes())
    doc = load(examples).manifest
    url = "http://127.0.0.1/index.html"
    events = []
    uv_deltas = {}

    def fulfill(route):
        if route.request.url == url and not events:
            events.append("document")
            route.fulfill(status=200, body=html, content_type="text/html; charset=utf-8")
        else:
            events.append("unexpected-request")
            route.abort()

    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM", "/usr/bin/chromium"),
                                     args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
        context = browser.new_context(offline=True, service_workers="block",
                                      viewport={"width": 780, "height": 610})
        context.route("**/*", fulfill)  # memory only, no server or socket
        page = context.new_page()
        page.on("pageerror", lambda _: events.append("error"))
        page.goto(url)
        page.wait_for_function("typeof getMuscle04State === 'function'")
        for p in doc["poses"]:
            actual = page.evaluate(INSPECT, [p["time"], list(NAMES)])
            require(all(actual[k] == p[k] for k in ("time", "index", "alpha", "source", "profile"))
                    and actual["hold"] == p["hold_until"], "page-pose")
            require(all(actual["transforms"][k] == m for k, m in p["body_to_world"].items()),
                    "page-matrices")
            profile = actual["profile"]
            # Trigonometry can differ in the last bit between JS engines.
            # Establish the exact map within Chromium from its own capPoints,
            # then compare slot pairs and rendered bytes without tolerances.
            ach_uv = {tuple(uv): j+1 for j, uv in enumerate(actual["parts"][ACH]["uv"])}
            for name in NAMES:
                part = actual["parts"][name]
                layout = doc["topology"][name]
                controls = ([profile["join"], profile["heel"]] if name == ACH
                            else profile["bellies"][name]["points"])
                require(part["xyz"] == p["source_float32_sha256"][name]
                        and part["faces"] == layout["faces_int32_sha256"], "page-buffers")
                start = 1 + (part["cap"]-1)*32
                links = [[start+j, ach_uv[tuple(uv)]] for j, uv in enumerate(part["uv"])
                         if tuple(uv) in ach_uv]
                join = 0 if name == ACH else start + part["uv"].index([0, 0])
                require(part["cap"] == layout["cap_ring"] and part["controls"] == controls
                        and links == layout["rim_to_achilles"] and join == layout["join_slot"],
                        "page-junction")
                for j, (a, b) in enumerate(zip(part["uv"], layout["cap_points"], strict=True)):
                    for k, (x, y) in enumerate(zip(a, b, strict=True)):
                        if x != y:
                            uv_deltas[name, j, k] = abs(x-y)
        context.close()
        browser.close()
        require(events == ["document"], "page-events")
        print(f"Chromium {browser.version} offline, 5 poses, 20 matched position and index buffers, "
              "profiles, controls, matrices and exact rim links")
        print(f"Auxiliary dimensionless cap components differing across engines: "
              f"{len(uv_deltas)}, max absolute {max(uv_deltas.values(), default=0):.17g}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("examples", type=Path)
    args = parser.parse_args()
    try:
        compare(args.source, args.examples)
    except Rejected as exc:
        sys.exit("BLOCK " + str(exc))
    except (OSError, Error):
        sys.exit("BLOCK browser or input unavailable")
