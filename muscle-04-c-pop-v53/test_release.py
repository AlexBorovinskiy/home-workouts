"""Read-only release checks on the one owner ZIP. Standard library, no source archives or solver."""
from array import array
from base64 import b64decode
import json
import math
import os
from pathlib import Path
import re
import sys
import unittest

from pop53_pins import HEADS, NAME, PIN, SCOPE, archive, scripts, sha

SHA="130b4f9a1adef9bccb4cd398428718160d76a1643e42b76408835a536b805139"
SIZE=22623510
EXPECTED={"index.html","manifest.json","sections.csv","SECTIONS.svg","serve.py","START-RU.txt","CREDITS.txt"}


@unittest.skipUnless("D" in os.environ,"private release directory D is not set")
class Delivery(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.path=Path(os.environ["D"])/NAME
        cls.files=archive(cls.path,SHA)
        cls.meta=json.loads(cls.files["manifest.json"])
        cls.parts=scripts(cls.files["index.html"])

    def test_members(self):
        self.assertEqual(self.path.stat().st_size,SIZE)
        self.assertEqual(set(self.files),EXPECTED)
        self.assertEqual(self.meta["membersSHA256"],{k:sha(v) for k,v in self.files.items()
                                                    if k!="manifest.json"})
        self.assertEqual(self.meta["schema"],SCOPE)
        self.assertEqual(self.meta["inputs"],PIN)
        self.assertEqual(self.meta["htmlSha256"],sha(self.files["index.html"]))
        self.assertIn("py serve.py",self.files["START-RU.txt"].decode())
        self.assertIn("python3 serve.py",self.files["START-RU.txt"].decode())
        with self.assertRaisesRegex(ValueError,"incorrect package hash"):
            archive(self.path,SHA[::-1])

    def test_offline(self):
        page=self.files["index.html"]
        self.assertIn(b"connect-src 'none'",page)
        self.assertIn(b"default-src 'none'",page)
        self.assertIsNone(re.search(rb"<script\b[^>]*\bsrc\s*=",page,re.I))
        self.assertEqual(len(self.parts),10)
        self.assertEqual(list(map(sha,self.parts)),self.meta["scriptsSHA256"])

    def test_clocks_layers_and_keys(self):
        m=self.meta
        model=json.loads(self.parts[1])
        self.assertEqual(len(model["meshes"]),21)
        t=[p["t"] for p in model["frames"]]
        self.assertEqual((len(t),t[0],t[154],model["frames"][154]["holdUntil"],t[-1]),(309,0,2,2.5,4.5))
        self.assertEqual(t,sorted(set(t)))
        self.assertEqual([q["t"] for q in json.loads(self.parts[5])["rows"]],t)
        self.assertEqual(m["hold"],[154,2,2.5])
        self.assertEqual(model["frames"][0]["matrices"],model["frames"][-1]["matrices"])
        names=list(model["layer"]["profiles"])+list(json.loads(self.parts[2])["profiles"])+list(
            json.loads(self.parts[4])["profiles"])
        self.assertEqual((len(set(names)),len(names)),(13,13))
        self.assertEqual(m["tracks"],{k:names for k in ("C","v5.3","B+POP")})
        self.assertEqual(set(m["groups"]["posterior_deep"]),
                         {"tibialis_post","flexor_digitorum_longus","flexor_hallucis_longus","popliteus"})
        self.assertEqual(m["corrected"],list(HEADS))
        for field,group in (("expectedKeySHA256",set(HEADS)),("originalKeySHA256",{*HEADS,"soleus","achilles"})):
            rows=m[field]
            self.assertEqual(len(rows),309)
            self.assertEqual(rows[0],rows[-1])
            for row in rows:
                self.assertEqual(set(row),group)
                self.assertTrue(all(re.fullmatch("[a-f0-9]{64}",x) for x in row.values()))

    def test_local_table(self):
        q=json.loads(self.parts[7])
        self.assertEqual(q["times"],[p["t"] for p in json.loads(self.parts[1])["frames"]])
        self.assertEqual(q["hold"],[154,2,2.5])
        self.assertEqual(q["method"],PIN["method"])
        self.assertEqual((q["basis"],q["units"],q["dtype"]),("tibia","m","float64-le"))
        self.assertEqual(set(q["tracks"]),set(HEADS))
        self.assertEqual((len(q["ref"]),q["count"]),(309,155))
        self.assertEqual(q["ref"][0],q["ref"][-1])
        self.assertEqual(set(q["ref"]),set(range(q["count"])))
        for track in q["tracks"].values():
            ids=track["ids"]
            self.assertEqual(ids,sorted(set(ids)))
            self.assertGreater(min(ids),0)
            self.assertLess(max(ids),track["n"]-33)
            v=b64decode(track["vectors"],validate=True)
            self.assertEqual(sha(v),track["sha256"])
            self.assertEqual(len(v),len(ids)*q["count"]*24)
            a=array("d")
            a.frombytes(v)
            if sys.byteorder!="little":
                a.byteswap()
            self.assertTrue(all(map(math.isfinite,a)))
            start=q["ref"][0]*len(ids)*3
            self.assertFalse(any(a[start:start+len(ids)*3]))
            self.assertTrue(any(a))


if __name__=="__main__":
    unittest.main()
