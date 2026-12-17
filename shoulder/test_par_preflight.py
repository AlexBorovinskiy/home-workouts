"""python3 -I -B shoulder/test_par_preflight.py. Temporary synthetic Git history only."""
from copy import deepcopy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import par_preflight as gate
from par_preflight import ig, pf, sha, soft, src


def toy(n=5):
    names = ["results/"+prefix+"_toy.json" for prefix in soft.NAMES]
    lower = dict(schema=dict(name="claude-squat-frames/1"), frames=[])
    arms = dict(source=names[0], rows=[])
    lp = dict(schema="claude-lumbopelvic/1", source=dict(frames=names[0], trunk=names[1]),
              params=dict(candidate=dict(PEL_SHARE=1, R=.5), geometry=dict(lumbar_dir0=[0, 1], lumbar_len_m=1)),
              rows=dict(candidate=[]))
    bones = dict.fromkeys("femur tibia fibula talus calcaneus forefoot patella".split(), ig.IDENTITY)
    p = n//2
    for i in range(n):
        j = min(i, n-1-i)
        t = 2*j/p
        k = dict(t=t if i <= p else 4.5-t, direction="descent" if i <= p else "ascent")
        if i == p:
            k["hold_until"] = 2.5
        lower["frames"].append(dict(**k, pelvis_drop_mm=j, bones_left=bones, bones_right=bones,
            pelvis=dict(hip_centre_left=[0]*3, hip_centre_right=[0]*3),
            joints=dict(knee_flex_deg=j, patellar_flexion_deg=0)))
        arms["rows"].append(dict({"hold_until": None}, **k, drop_mm=j, schedule="arms_forward_ramp",
            trunk_pitch_deg=j, shoulder_flexion_deg=j, shoulder=[0]*3, hand=[0]*3))
        lp["rows"]["candidate"].append(dict(**k, drop_mm=j, theta_target_deg=j,
            lumbar_levels_deg=dict.fromkeys(pf.LEVELS, 0), **dict.fromkeys(pf.ANGLES, 0),
            **dict.fromkeys(pf.POINTS, [0, 0])))
    return lower, arms, lp


class Gate(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.git_env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.git_env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        self.git("init", "-q")
        self.repo = dict(GIT_DIR=str(self.root/".git"))
        (self.root/pf.PREFIX).mkdir(parents=True)

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.root, env=self.git_env, text=True).strip()

    def snapshot(self, data):
        pins = {}
        for key, prefix, doc in zip(soft.ROLES, soft.NAMES, data, strict=True):
            path = pf.PREFIX+prefix+"_toy.json"
            (self.root/path).write_bytes(ig.encode(doc))
            pins[key] = dict(path=path, blob=self.git("hash-object", path))
        self.git("add", "experiments")
        self.git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                 "commit", "-qm", "toy")
        commit = self.git("rev-parse", "HEAD")
        for spec in pins.values():
            spec["commit"] = commit
        return dict(schema="motion01.par-sources/1", sourceCommit=commit,
                    keys=len(data[0]["frames"]), **pins)

    def cli(self, m, reason=None, *, digest=None, bundle=None):
        raw = ig.encode(m)
        (self.root/"source").write_bytes(raw)
        cmd = ["sources", "source", digest or sha(raw)]
        if bundle:
            bind, replay, doc = bundle
            (self.root/"binding").write_bytes(ig.encode(bind))
            (self.root/"js").write_bytes(replay)
            (self.root/"payload").write_bytes(doc)
            cmd = ["bundle", *cmd[1:], "binding", sha(ig.encode(bind)), "js", "payload"]
        r = subprocess.run([sys.executable, "-I", "-B", str(gate.HERE/"par_preflight.py"), *cmd],
                           env={**self.git_env, **self.repo}, cwd=self.root, capture_output=True, text=True)
        self.assertEqual(r.returncode, 2 if reason else 0, r.stdout+r.stderr)
        result = json.loads(r.stdout)
        if reason:
            self.assertEqual(result, dict(status="BLOCKED", reason=reason))
        else:
            self.assertEqual(result["status"], "SOURCES_ONLY")
            self.assertEqual((result["keys"], result["holdKey"]), (m["keys"], m["keys"]//2))

    def test_dynamic_count_and_pin(self):
        for n in (5, 7):
            m = self.snapshot(toy(n))
            self.cli(m)
        self.cli(m, "manifest-sha256", digest="0"*64)
        self.cli(dict(m, keys=5), "source-count")
        self.cli(dict(m, lp=dict(m["lp"], blob="a"*40)), "lp-blob-or-snapshot")

    def test_same_length_stale_lp(self):
        data = toy()
        first = self.snapshot(data)
        data[2]["rows"]["candidate"][2]["S1"] = [1, 0]
        second = self.snapshot(data)
        self.cli(second)
        self.cli(dict(second, lp=first["lp"]), "lp-blob-or-snapshot")
        m = self.snapshot(toy(481))
        self.cli(m)
        for k, (rev, name, blob) in zip(soft.ROLES, soft.PINS, strict=True):
            stale = dict(commit=rev, path=pf.PREFIX+name, blob=blob)
            self.cli(dict(m, **{k: stale}), "legacy-"+k)

    def test_source_links_and_selection(self):
        data = toy()
        data[1]["source"] = "results/other.json"
        self.cli(self.snapshot(data), "source-links")
        data = toy()
        data[2]["params"]["candidate"]["PEL_SHARE"] = .5
        self.cli(self.snapshot(data), "lp2-profile")
        data = toy()
        data[1]["rows"][0]["schedule"] = "other"
        self.cli(self.snapshot(data), "source-count")
        data = toy()
        data[2]["rows"]["candidate"][2]["theta_target_deg"] += 1
        self.cli(self.snapshot(data), "ramp-lp-target")

    def test_redigested_bad_timelines(self):
        for key, value, expected in [("t", .9, "source-key"), ("direction", "ascent", "source-key"),
                                     ("drop_mm", 2, "source-key")]:
            data = toy()
            data[1]["rows"][1][key] = value
            self.cli(self.snapshot(data), expected)
        legs, arms, lp = toy()
        for rows in (lp["rows"]["candidate"], arms["rows"], legs["frames"]):
            rows[2].pop("hold_until")
            self.cli(self.snapshot((legs, arms, lp)), "hold-or-return" if rows is legs["frames"] else "source-hold")
        legs, arms, lp = toy()
        legs["frames"][-1]["joints"]["knee_flex_deg"] = 1
        self.cli(self.snapshot((legs, arms, lp)), "source-return")
        lp["rows"]["candidate"].pop()
        self.cli(self.snapshot((legs, arms, lp)), "source-count")

    def test_coupled_and_replay(self):
        m = self.snapshot(toy())
        with patch.dict(os.environ, self.repo):
            meta, clock, tracks = gate.inputs(m, False)
        fs = [dict(k, matrices=[ig.IDENTITY]*160, trunkDeg=0, lumbarFlexDeg=0, pelvisPitchDeg=0,
                   kneeFlexDeg=k["pelvisDropMm"], patellaFlexDeg=0) for k in clock]
        rev = m["sourceCommit"]
        replay = dict(sourceCommit=rev, inputProvenance=meta, frames=fs,
                      schema="claude-v5d-ct-replay-v1", geometry=[], meshes=[])
        raw = ig.PREFIX + ig.encode(replay) + b";\n"
        doc = ig.neutral(fs)
        pins = {Path(m[k]["path"]).name: m[k]["blob"] for k in soft.ROLES}
        doc.update(kind="sensitivity", sourceCommit=rev, baseReplaySha256=sha(raw),
                   inputs={**pins, "builder": rev, "replay-data.js": sha(raw)})
        bind = dict(schema="motion01.par-bundle/1", sourcesSha256=sha(ig.encode(m)), builder=rev,
                    generator=rev, kind="sensitivity", replaySha256=sha(raw), coupledSha256=sha(ig.encode(doc)))
        # Exercise the post-unpack check without embedding the private original mesh table.
        gate.check_replay(m, meta, clock, tracks, replay)
        with self.assertRaisesRegex(src.Unknown, "replay-source"):
            gate.check_replay(m, meta, clock, tracks, dict(replay, sourceCommit="0"*40))
        with self.assertRaisesRegex(src.Unknown, "replay-channels"):
            altered = deepcopy(replay)
            altered["frames"][2]["trunkDeg"] += 1
            gate.check_replay(m, meta, clock, tracks, altered)

        def reject(changed, reason):
            content = ig.encode(changed)
            self.cli(m, reason, bundle=(dict(bind, coupledSha256=sha(content)), raw, content))

        reject(dict(doc, baseReplaySha256=src.REPLAY), "coupled-binding")
        reject(dict(doc, frames=doc["frames"][:-1]), "paired-count")
        wrong = deepcopy(doc)
        wrong["inputs"]["lumbopelvic_toy.json"] = ig.INPUTS["lp2"]
        reject(wrong, "coupled-binding")
        wrong = deepcopy(doc)
        wrong["frames"][2].pop("holdUntil")
        reject(wrong, "paired-key")
        wrong = deepcopy(doc)
        wrong["frames"][2]["delta"]["L"].pop("S")
        reject(wrong, "coupled-groups")
        wrong = deepcopy(doc)
        wrong["frames"][-1]["trunkDeg"] += 1
        reject(wrong, "paired-return")
        payload = ig.encode(doc)
        self.cli(m, "binding-source", bundle=(dict(bind, sourcesSha256="0"*64), raw, payload))
        self.cli(m, "legacy-bundle", bundle=(dict(bind, replaySha256=src.REPLAY), raw, payload))
        self.cli(m, "replay-sha256", bundle=(bind, raw+b" ", payload))
        self.cli(m, "coupled-sha256", bundle=(bind, raw, payload+b" "))
        self.cli(m, "bone-ids-order-geometry-or-mirror", bundle=(bind, raw, payload))


if __name__ == "__main__":
    unittest.main(verbosity=2)
