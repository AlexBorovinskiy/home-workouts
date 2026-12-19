"""Capture the unchanged C clock, geometry and simultaneous neighbours from the signed-off build."""
from base64 import b64decode
import json
from pathlib import Path
import re
import subprocess

import numpy as np

from cycle_io import (Batch, HERE, MATCH, check_source, ci, immutable, require, same_reference,
                      sha, signature)
from export_c import read_c, topology
from neighbours5 import CAPTURE, decode, mesh

EXTRA_SKINS = ("tibialis_ant", "tibialis_post", "fibularis_longus", "fibularis_brevis",
               "extensor_digitorum_longus", "extensor_hallucis_longus")


def script(extra):
    """Extend the evidence tap only. The VM segments, pose() and the display code stay verbatim."""
    raw = (HERE.parent / "muscle-04-c-export" / "capture.cjs").read_bytes()
    require(sha(raw) == CAPTURE, "capture-tool")
    code = raw.decode()
    new_skins = """
  const allIds = Object.keys(layer.profiles);
  const extras = allIds.filter(k=>!NAMES.includes(k));
  assert.deepEqual(extras, %s);
  const extraFaces = {};
  for (const k of extras) {
    const part = parts[k] = makeSkin(T,layer,k,false);
    extraFaces[k] = bytes(new Int32Array(part.geometry.index.array)).toString('base64');
  }
  const sample = vm.runInContext""" % json.dumps(list(EXTRA_SKINS))
    new_spec = "  const times = JSON.parse(process.argv[1]);"
    sample = """    const extraV = {};
    for (const k of extras) {
      const g = parts[k].geometry;
      assert.equal(extraFaces[k], bytes(new Int32Array(g.index.array)).toString('base64'));
      assert(g.attributes.position.array.every(Number.isFinite));
      if (WITH_EXTRAS) extraV[k] = bytes(g.attributes.position.array).toString('base64');
    }
    poses.push({time,index,alpha,source,profile,bodyToWorld,surfaces,extraV});"""
    for a, b in (
        ("ids:NAMES, skin:parts", "ids:Object.keys(layer.profiles), skin:parts"),
        ("  const sample = vm.runInContext", new_skins),
        (code[code.index("  const times ="):code.index("  const poses =")].strip("\n"), new_spec),
        ("['tibia','fibula','femur','calcaneus'].map(", "data.bodies.map("),
        ("    poses.push({time,index,alpha,source,profile,bodyToWorld,surfaces});",
         sample.replace("WITH_EXTRAS", "true" if extra else "false")),
        ("{topology, poses, rimRadiiM:", "{topology, poses, extraFaces, rimRadiiM:")):
        require(code.count(a) == 1, "tap-anchor")
        code = code.replace(a, b)
    return code


class Capture:
    def __init__(self, path, reference):
        self.ref, self.source, self.html, self.credits = read_c(path.read_bytes())
        self.old = reference
        self.clock = self.ref.clock
        require(self.source == reference.manifest["source"], "C-provenance")
        data = json.loads(re.findall(rb"<script[^>]*>(.*?)</script>", self.html, re.S)[1])
        self.bodies = data["bodies"]
        self.matrices = [f["matrices"] for f in data["frames"]]
        self.meshes = data["meshes"]
        require(len(self.meshes) == 21 and len(self.clock) == 309, "scene")
        self.rim = data["layer"]["rimRadiiM"]
        self.extra_faces = {}

    def bones(self):
        result = {}
        for a in self.meshes:
            k = a["mesh"]
            require(a["side"] == "R" and a["body"] in self.bodies and k not in result
                    and a["width"] in (2, 4), "bone")
            f = decode(a["faces"], "<u"+str(a["width"])).astype("<i4")
            require(f.size == a["vertices"], "bone-faces")
            result[k] = a["body"], mesh(decode(a["xyz"], "<f4"), f)
        return result

    def run(self, samples, extra=False):
        manifest = {k: self.old.manifest[k] for k in ("source", "topology", "rim_radii_m")}
        manifest["poses"] = []
        batch = Batch(manifest, {})
        neighbours = {}
        code = script(extra)
        for offset in range(0, len(samples), 48):
            group = samples[offset:offset+48]
            times = json.dumps([s.time for s in group])
            result = subprocess.run(["node", "-e", code, times], input=self.html, stdout=subprocess.PIPE,
                                    stderr=subprocess.PIPE, timeout=180)
            require(result.returncode == 0, "C-execution")
            data = json.loads(result.stdout)
            layout, static = topology(data["topology"], self.ref.guides)
            require(ci.canonical(layout) == ci.canonical(manifest["topology"])
                    and data["rimRadiiM"] == self.rim == manifest["rim_radii_m"], "C-layout")
            for k in EXTRA_SKINS:
                f = decode(data["extraFaces"][k], "<i4")
                require(ci.identical(f, self.extra_faces.setdefault(k, f)), "other-skin-index")
            for s, q in zip(group, data["poses"], strict=True):
                sid = s.id
                require(sid not in batch.surfaces, "duplicate-id")
                require((q["time"], q["index"], q["alpha"]) == (s.time, s.index, s.alpha), "clock")
                require(q["source"] == ("interpolated-pose" if s.alpha else "python-key"), "origin")
                require(tuple(q["bodyToWorld"]) == tuple(self.bodies), "body-order")
                if not s.alpha:
                    require(np.array_equal(np.asarray(list(q["bodyToWorld"].values())).ravel(),
                                           np.asarray(self.matrices[s.index]).ravel()), "key-matrices")
                p = dict(id=sid, kind=s.kind, time=s.time, index=s.index, alpha=s.alpha,
                         source=q["source"], profile=q["profile"], body_to_world=q["bodyToWorld"],
                         source_float32_sha256={}, binding_sha256={})
                row = batch.surfaces[sid] = {}
                for k in ci.NAMES:
                    snap, fmt = q["surfaces"][k], layout[k]
                    entry = row[k] = ci.Surface(sid, k, **static[k],
                        V=immutable(b64decode(snap["V"], validate=True), "<f4", fmt["vertices"]),
                        C=immutable(b64decode(snap["C"], validate=True), "<f8", fmt["count"]+1))
                    p["source_float32_sha256"][k] = sha(entry.V.tobytes())
                    p["binding_sha256"][k] = entry.binding(p)
                p["input_sha256"] = signature(p, row)
                check_source(batch, p)
                if sid in MATCH:
                    same_reference(self.old, MATCH[sid], p, row)
                manifest["poses"].append(p)
                if extra:
                    neighbours[sid] = {k: mesh(decode(q["extraV"][k], "<f4"), self.extra_faces[k])
                                       for k in EXTRA_SKINS}
        return batch, neighbours
