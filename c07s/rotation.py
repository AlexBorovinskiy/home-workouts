"""Scoped rotation diagnosis. Emit scalars only. No build, solver or viewer edits."""
import hashlib
import io
import json
import platform
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

import numpy as np
from playwright.sync_api import sync_playwright
from repro import BUILD, ZIP, MANIFEST, HERE, pinned, require

HARNESS = '94c12440230a9cd6a9b6fbc571b8c3ef1a08dda9'


def all_midpoints(z):
    # Separate JS pass using the original transform block and its own THREE bundle.
    # No scene, renderer, canvas, or player here. Return values stay in memory.
    lines = z.read('viewer.js').decode().splitlines()
    block = '\n'.join(lines[203:230])
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path='/usr/bin/chromium')
        page = browser.new_page()
        page.add_script_tag(content=z.read('three-offline.js').decode())
        page.add_script_tag(content=z.read('replay-data.js').decode())
        result = page.evaluate("""() => {
            const frames=CT_REPLAY.frames, bottomIndex=240;
            const objects=Array.from({length:42},()=>({matrix:new THREE.Matrix4()}));
        """ + block + """
            }
            return frames.slice(0,-1).map((f,i)=>{
                show(i, .5);
                return objects.map(o=>o.matrix.toArray());
            });
        }""")
        browser.close()
    return np.asarray(result)


def residual(m):
    require(m.shape[-1]==16 and np.isfinite(m).all(), 'Malformed or nonfinite matrix')
    # Column-major flat layout: rows here correspond to the columns of R.
    c = m.reshape(*m.shape[:-1],4,4)[...,:3,:3]
    gram = np.max(np.abs(c @ c.swapaxes(-1,-2)-np.eye(3)),axis=(-2,-1))
    det = np.abs(np.linalg.det(c)-1)
    return np.stack([gram,det],axis=-1)


def analyze(raw,root):
    z=zipfile.ZipFile(io.BytesIO(raw))
    b=z.read('replay-data.js')
    data=json.loads(b[b.index(b'{'):b.rindex(b'}')+1])
    frames=data['frames']
    ids=[x['id'] for x in data['meshes'][:42]]
    ts=[r['t'] for r in frames]
    start=[r.get('holdUntil',r['t']) for r in frames[:-1]]
    mid=[(a+b)/2 for a,b in zip(start,ts[1:])]
    require(len(ts)==481 and ts[7]==.12090983998234292 and ids[19]=='femur-r','Bad pin')
    keys=np.array([f['matrices'][:42] for f in frames])
    synthetic=(keys[:-1]+keys[1:])/2
    js=all_midpoints(z)
    require(js.shape==synthetic.shape,'JS coverage mismatch')
    report=json.loads((root/'browser.json').read_text())
    require(report['zipSha256']==ZIP,'Different ZIP')
    samples=json.loads((root/'real.json').read_text())
    live=np.array([s['matrices'][:42] for s in samples])
    times=[s['playbackTime'] for s in samples]
    paired={i:j for i,t in enumerate(mid) for j,x in enumerate(times) if abs(x-t)<1e-12}
    require({6,116,117,118,239,240,361,362,363,473}<=paired.keys(),'Missing midpoints')
    require(all(np.array_equal(live[times.index(t)],keys[240]) for t in [2,2.05,2.25,2.45,2.5]),'Hold mismatch')
    diffs=[float(np.max(abs(js[i]-live[j]))) for i,j in paired.items()]
    lanes=[0,1,2,3,4,19,20,21,22,23,24,25,40,41]
    names=[ids[i] if i not in (4,25) else 'forefoot-'+ids[i][-1] for i in lanes]
    for matrices in (keys,js,live):
        for offset in (0,21):
            require(np.all(matrices[:,offset+4:offset+19]==matrices[:,offset+4:offset+5]),'Forefoot group differs')
    def stats(m,t):
        e=residual(m[:,lanes])
        def peak(k):
            i,j=np.unravel_index(e[:,:,k].argmax(),e.shape[:2])
            return dict(value=float(e[i,j,k]),body=names[j],t=t[i])
        return dict(count=len(t)*14,gram=peak(0),det=peak(1),
                    eitherAboveDiagnostic=int((e.max(axis=2)>1e-8).sum()),
                    byBoneMaxGramDet=dict(zip(names,e.max(axis=0).tolist())))
    a=residual(live)
    actual_mid = live[[paired[i] for i in sorted(paired)]]
    actual_times = [times[paired[i]] for i in sorted(paired)]
    require(all(samples[j]['index']==i for i,j in paired.items()),'Wrong interval')
    require(all(np.array_equal(live[:,k],np.broadcast_to(keys[0,k],live[:,k].shape))
                for k in (4,25)), 'Forefoot motion')
    out=dict(build=BUILD,diagnosticOnly=1e-8,harness=HARNESS,platform=platform.system()+' '+platform.machine(),
             viewerSHA256=hashlib.sha256(z.read('viewer.js')).hexdigest(),
             browser={k:report[k] for k in ['browser','renderer','entry','zipSha256','externalRequests','wallClockEnd','directFile']},
             keys=stats(keys,ts),live=stats(live,times),liveMidpoints=stats(actual_mid,actual_times),isolatedJS=stats(js,mid),
             elementwiseControl=stats(synthetic,mid),liveMidpointCount=len(paired),
             maxLiveVsIsolatedElement=max(diffs),holdExact=True,
             focus=[],probes=[])
    for i in [6,116,117,118,239,240,361,362,363,473]:
        j=paired[i]
        out['focus'].append(dict(left=i,start=start[i],end=ts[i+1],midpoint=times[j],
            rightFemurGramDet=a[j,19].tolist(),elementwiseGramDet=residual(synthetic[i,19]).tolist()))
    out['probeColumns']=['t','left','depthMm','maxGram','maxDet','rightFemurGram','rightFemurDet']
    for j,t in enumerate(times):
        if len(paired)>14 and j in paired.values() and not any(paired[i]==j for i in (6,116,117,118,239,240,361,362,363,473)):
            continue
        out['probes'].append([t,samples[j]['index'],samples[j]['depthMm'],*a[j].max(axis=0).tolist(),*a[j,19].tolist()])
    print(json.dumps(out,allow_nan=False,separators=(",",":")))


if __name__=='__main__':
    require(len(sys.argv)==2 or (len(sys.argv)==3 and sys.argv[2]=='--all'),
            'Usage: python c07s/rotation.py PRIVATE_ZIP [--all]')
    require(__debug__, 'Run without Python optimization')
    pinned(HERE/'manifest.json',MANIFEST)
    raw=pinned(Path(sys.argv[1]),ZIP)
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run([sys.executable,str(HERE/'browser.py'),sys.argv[1],tmp,
                        '--rotation-all' if len(sys.argv)==3 else '--rotation-probes'],
                       check=True,stdout=sys.stderr)
        analyze(raw,Path(tmp))
