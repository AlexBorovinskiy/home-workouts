"""No dynamics. Optional tests load pinned author functions with synthetic calibration."""
import argparse
import copy
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import par_balance as q

TIMES=[0.,1.8,2.,2.7,4.5]
KEYS=[dict(t=t,**({"holdUntil":2.5} if t==2 else {})) for t in TIMES]


def sample(keys):
    return dict(q.ANCHOR,rows=[[f["t"],v,-v/4] for f,v in
                              zip(keys,[0.,.01,.02,.01,0.],strict=True)])


def decoded(obj):
    raw=q.encode(obj)
    return q.arm_offsets(raw,q.sha(raw),KEYS)


class Controls(unittest.TestCase):
    def test_time_and_hold(self):
        self.assertEqual(list(q.expanded(KEYS)),[(0,False,0.),(1,False,1.8),(2,False,2.),
                                               (2,True,2.5),(3,False,2.7),(4,False,4.5)])
        self.assertEqual(decoded(sample(KEYS))[2],[.02,-.005])

    def test_anchor_controls(self):
        x=sample(KEYS)
        with self.assertRaisesRegex(q.Invalid,"sha256"):
            q.arm_offsets(q.encode(x),"a"*64,KEYS)
        for patch in (dict(units="mm"),dict(axes=["up","anterior"]),dict(generator=q.BASE),
                      dict(rowSha256=q.A),dict(rows=x["rows"][:-1]),
                      dict(rows=[[t,0,0] for t in TIMES])):
            with self.assertRaises(q.Invalid):
                decoded(dict(x,**patch))
        for i,v in [(0,2.001),(1,True),(2,None)]:
            y=copy.deepcopy(x)
            y['rows'][2][i]=v
            with self.assertRaisesRegex(q.Invalid,"time-or-number"):
                decoded(y)

    def test_output_safety(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'synthetic.zip'
            q.save(p,b'toy','.zip')
            with self.assertRaises(q.Invalid):
                q.save(p,b'replacement','.zip')
            self.assertEqual(p.read_bytes(),b'toy')
            (Path(d)/'.git').write_text('gitdir: dummy')
            with self.assertRaises(q.Invalid):
                q.save(Path(d)/'inside.zip',b'toy','.zip')

    def test_synthetic_equivalence(self):
        if not args.author:
            self.skipTest("requires pinned author functions")
        import numpy as np
        with tempfile.TemporaryDirectory() as td:
            source={}
            for path,oid in q.CODE.items():
                if path.endswith("shoulder_coupled.py"):
                    continue
                raw=(args.author/path).read_bytes()
                self.assertEqual(hashlib.sha1(b"blob %d\0"%len(raw)+raw).hexdigest(),oid)
                source[path]=raw
            buf=io.BytesIO()
            np.save(buf,np.array([[0.,0.,0.],[.1,.1,.1]]))
            source[q.AR+"data_sym/talus_r.npy"]=buf.getvalue()
            pts=dict(heel=[-.1,0.,0.],mt1=[.1,0.,-.1],mt5=[.1,0.,.1])
            fake=dict(calibration=dict(morphologiesMm=dict(nominal=dict.fromkeys(pts,0.))),
                      regions=[dict(zone=k,vertices=[p],normal=[0,-1,0],side="r",
                              meshFile="CALC" if k=="heel" else "MT") for k,p in pts.items()])
            source[q.AR+"data_sym/plantar.json"]=q.encode(fake)
            fb=q.load_physics(Path(td),source)
            legs,sched,tracks=[],[],[]
            for i,meta in enumerate(KEYS):
                phase="descent" if i<=2 else "ascent"
                drop=[0.,60.,120.,60.,0.][i]
                pel,lum=drop*.1,drop*.04
                clock=dict(t=meta["t"],**({"hold_until":2.5} if i==2 else {}))
                hip=[-.1,1-drop/1000,.1]
                bones={k:np.eye(4).ravel().tolist() for k in ("talus","calcaneus","forefoot")}
                legs.append(dict(clock,pelvis_drop_mm=drop,direction=phase,bones_right=bones,
                                 knee_centre_right=[.2,.5,.1],pelvis=dict(hip_centre_right=hip,
                                 hip_centre_left=[hip[0],hip[1],-.1],trunk_pitch_deg=20.)))
                sched.append(dict(clock,pelvis_pitch_deg=pel,thoracic_flex_deg=0.))
                up=fb.LP.segments(np.array(hip[:2]),pel,lum,0.)["up"]
                tracks.append(dict(meta,phase=phase,pelvisDropMm=drop,pelvisPitchDeg=pel,
                                   lumbarFlexDeg=lum,trunkDeg=up))
            rows=q.columns(fb,legs,sched,tracks)
            self.assertTrue(all(r["comXY"]["arms"] is None for r in rows))
            toy=sample(KEYS)
            toy["rows"][1][1]=-.008
            toy["rows"][3][2]=.01
            offset=decoded(toy)
            direct=q.columns(fb,legs,sched,tracks,offset)
            out=dict(rows=rows,authorAnchorsRequired=q.ANCHOR)
            q.add_arms(out,offset,q.sha(q.encode(toy)))
            self.assertEqual(q.encode(out["rows"]),q.encode(direct))
            self.assertEqual(out["rows"][2]["comXY"],out["rows"][3]["comXY"])
            self.assertEqual(out["rows"][2]["supportXYZ"],list(pts.values()))

    def test_cli(self):
        if not args.player or not args.inputs:
            self.skipTest("requires authorised local AB and inputs")
        def run(expected,*opts):
            proc=subprocess.run([sys.executable,"-I","-B",str(HERE/"par_balance.py"),*opts],
                                capture_output=True,text=True)
            self.assertEqual(proc.returncode,0 if expected is None else 1)
            if expected:
                self.assertIn(expected,proc.stderr)
            else:
                self.assertEqual(json.loads(proc.stdout)["status"],q.MISSING)
        run(None,"check",args.player,args.inputs,"--allow-partial")
        run(q.MISSING,"check",args.player,args.inputs)
        run("par-AB-zip-sha256","check",args.inputs,args.player,"--allow-partial")
        with tempfile.TemporaryDirectory() as d:
            bad=Path(d)/"changed.zip"
            bad.write_bytes(args.inputs.read_bytes()+b'x')
            run("inputs-sha256","check",args.player,bad,"--allow-partial")
            empty=Path(d)/"must-not-exist.json"
            toy=Path(d)/"invalid.json"
            keys,_=q.read_player(args.player)
            # Only invalid, zero-valued rows use the real clock. Never write a candidate.
            zeros=[[k["t"],0.,0.] for k in keys]
            shifted=copy.deepcopy(zeros)
            shifted[q.HOLD+1][0]=2.5
            for expected,obj in [
                ("anchor-binding",sample(KEYS)),
                ("anchor-binding",dict(q.ANCHOR,rows=zeros,units="mm")),
                ("anchor-binding",dict(q.ANCHOR,rows=zeros,rowSha256=q.A)),
                ("anchor-time-or-number",dict(q.ANCHOR,rows=shifted)),
                ("zero-anchors",dict(q.ANCHOR,rows=zeros)),
            ]:
                raw=q.encode(obj)
                toy.write_bytes(raw)
                run(expected,"attach",args.player,args.inputs,toy,q.sha(raw),empty)
                self.assertFalse(empty.exists())
            run("author-anchors-sha256","attach",args.player,args.inputs,toy,"0"*64,empty)
            self.assertFalse(empty.exists())


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("player","inputs","author"):
        parser.add_argument("--"+name,type=Path)
    args=parser.parse_args()
    unittest.main(argv=[sys.argv[0]],verbosity=2)
