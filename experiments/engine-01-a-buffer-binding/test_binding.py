"""No private inputs. The optional public exercise reads two existing Git objects offline."""
import base64
from copy import deepcopy
import hashlib
import importlib.util
import io
import json
import math
from pathlib import Path
import struct
import subprocess
import sys
import unittest
from zipfile import ZipFile

spec = importlib.util.spec_from_file_location("binding", Path(__file__).with_name("binding.py"))
b = importlib.util.module_from_spec(spec)
spec.loader.exec_module(b)
PUBLIC = "--public" in sys.argv
if PUBLIC:
    sys.argv.remove("--public")


def palindrome():
    frames = []
    for k in range(571):
        d = min(k, 570 - k)
        frames.append(struct.pack("<16d", 1,0,0,0, 0,1,0,0, 0,0,1,0, d/1000,0,0,1))
    return frames


def fixture():
    # Only the private test copy gets synthetic pins. No CLI accepts a replacement identity.
    p, _ = b.pins()
    links = []
    for j, pin in enumerate(p["slots"]):
        key = json.dumps(["synthetic", "fixture", pin["body"], pin["side"], "suffix", "mesh"])
        raw = struct.pack("<9f", j,0,0, j,1,0, j,0,1)
        pin.update(fullIdSha256=b.sha(key.encode()), positionCount=3, positionsSha256=b.sha(raw))
        buf = dict(id=key, positionsF32LE=base64.b64encode(raw).decode(),
                   positionsSha256=b.sha(raw), positionCount=3)
        links.append(dict(id=key, geometry=key, group=pin["group"], slot=pin["slot"],
                          side=pin["side"], mirrorZ=False, format="Float32LE", units="m",
                          indexed=False, buffer=buf))
    clock = [dict(t=2*k/285 if k <= 285 else 2.5+2*(k-285)/285,
                  phase="down" if k <= 285 else "up", pelvisDropMm=min(k, 570-k)) for k in range(571)]
    clock[285]["holdUntil"] = 2.5
    return p, dict(schema=b.MAPPED, clock=clock, links=links)


class Synthetic(unittest.TestCase):
    def setUp(self):
        self.contract, self.source = fixture()
        self.hashes = b.check_links(self.source["links"], self.contract)
        self.snapshot = deepcopy(self.source)

    def guard(self):
        return b.check_mapped(self.snapshot, self.contract, self.hashes, self.source["clock"])

    def test_positive(self):
        self.snapshot["clock"][285]["t"] = 2
        self.assertEqual(self.guard(), self.hashes)

    def test_swap_same_size_under_identical_poses(self):
        left, right = palindrome(), palindrome()
        self.assertEqual(b.sha(b"".join(left + right)), b.sha(b"".join(right + left)))
        lhs, rhs = [link["buffer"] for link in self.snapshot["links"][1:]]
        self.assertNotEqual(lhs["positionsSha256"], rhs["positionsSha256"])
        lhs["positionsF32LE"], rhs["positionsF32LE"] = rhs["positionsF32LE"], lhs["positionsF32LE"]
        self.assertRaisesRegex(b.Reject, "position-bytes", self.guard)
        lhs["positionsSha256"], rhs["positionsSha256"] = rhs["positionsSha256"], lhs["positionsSha256"]
        self.assertRaisesRegex(b.Reject, "position-bytes", self.guard)

    def test_full_identity_even_if_names_agree(self):
        link = self.snapshot["links"][1]
        changed = link["id"].replace("suffix", "different")
        link["id"] = link["geometry"] = link["buffer"]["id"] = changed
        self.assertRaisesRegex(b.Reject, "full-id", self.guard)

    def test_roles_mirror_layout(self):
        for field, value, reason in [
            ("slot", 127, "slot-order"), ("side", "L", "body-side"), ("group", "scene", "body-side"),
            ("geometry", "different", "geometry-id"), ("mirrorZ", True, "mirror"), ("mirrorZ", 0, "mirror"),
            ("indexed", True, "buffer-layout"), ("units", "mm", "buffer-layout"),
            ("format", "Float32BE", "buffer-layout"), ("format", "Float64LE", "buffer-layout")
        ]:
            with self.subTest(field=field):
                self.snapshot = deepcopy(self.source)
                self.snapshot["links"][2][field] = value
                self.assertRaisesRegex(b.Reject, reason, self.guard)

    def test_missing_duplicate_or_scene_object(self):
        rows = self.snapshot["links"]
        rows.append({"id": "GridHelper"})
        self.assertRaisesRegex(b.Reject, "link-count", self.guard)
        rows.pop()
        rows.pop()
        self.assertRaisesRegex(b.Reject, "link-count", self.guard)
        rows.append(rows[1])
        self.assertRaisesRegex(b.Reject, "slot-order", self.guard)
        rows[1], rows[0] = rows[0], rows[1]
        self.assertRaisesRegex(b.Reject, "slot-order", self.guard)

    def test_attributes(self):
        for field, value, reason in [
            ("id", "wrong", "geometry-id"), ("positionsSha256", "0"*64, "declared-hash"),
            ("positionCount", 9, "vertex-count"), ("positionCount", 3.0, "vertex-count"),
            ("positionsF32LE", "!"*48, "base64"), ("positionsF32LE", "", "buffer-encoding-size"),
            ("indicesLE", "", "buffer-fields")
        ]:
            with self.subTest(field=field):
                self.snapshot = deepcopy(self.source)
                self.snapshot["links"][1]["buffer"][field] = value
                self.assertRaisesRegex(b.Reject, reason, self.guard)
        del self.snapshot["links"][0]["buffer"]
        self.assertRaisesRegex(b.Reject, "link-fields", self.guard)

    def test_palindromic_motion_requires_exact_clock(self):
        frames = palindrome()
        self.assertEqual(b.sha(b"".join(frames)), b.sha(b"".join(reversed(frames))))
        self.snapshot["clock"].reverse()
        self.assertRaisesRegex(b.Reject, "clock-order", self.guard)
        for i, field, value, code in [
            (40, "t", 80/285+1e-5, "clock-change"), (40, "phase", "up", "clock-change"),
            (40, "pelvisDropMm", 40.01, "clock-change"), (285, "holdUntil", 2.499, "clock-hold"),
            (285, "t", True, "clock-number"), (40, "t", float("nan"), "clock-number")
        ]:
            self.snapshot = deepcopy(self.source)
            self.snapshot["clock"][i][field] = value
            self.assertRaisesRegex(b.Reject, code, self.guard)
        self.snapshot["clock"].pop()
        self.assertRaisesRegex(b.Reject, "clock-length", self.guard)

    def test_inert_envelopes(self):
        self.assertRaisesRegex(b.Reject, "duplicate-field", b.parse, '{"k":1,"k":2}')
        self.assertRaisesRegex(b.Reject, "nonfinite-json", b.parse, '{"k":Infinity}')
        out = io.BytesIO()
        with ZipFile(out, "w") as z:
            z.writestr(b.PARTS[0], b'window.CT_REPLAY.geometry.push({"id":"a"},{"id":"a"});\n')
        with ZipFile(out) as z:
            self.assertRaisesRegex(b.Reject, "geometry-duplicate", b.geometry_parts, z, {"a"})

    def test_wrong_endian_and_nonfinite(self):
        rec = self.snapshot["links"][0]["buffer"]
        for fmt, x, reason in [(">9f", 0., "position-bytes"), ("<9f", float("nan"), "position-nonfinite")]:
            raw = struct.pack(fmt, x,0,0, 0,1,0, 0,0,1)
            rec.update(positionsF32LE=base64.b64encode(raw).decode(), positionsSha256=b.sha(raw))
            if not math.isfinite(x):
                self.contract["slots"][0]["positionsSha256"] = b.sha(raw)
            self.assertRaisesRegex(b.Reject, reason, self.guard)

    def test_cli_stays_closed(self):
        for args in [[], ["--mapped", "placeholder"], ["--seek2", str(b.HERE / "identity.json")],
                     ["--public-c05", "--mapped", "placeholder"], ["--public-c05", "--seek2", "placeholder"]]:
            result = subprocess.run([sys.executable, "-I", "-B", str(b.HERE / "binding.py"), *args],
                                    capture_output=True)
            self.assertEqual(result.returncode, 1)
            self.assertFalse(result.stderr)
            self.assertNotIn(b"placeholder", result.stdout)
            self.assertNotIn(b"/", result.stdout)
            self.assertEqual(b.parse(result.stdout)["status"], "REJECTED")


def public_object(oid):
    data = subprocess.check_output(["git", "--no-lazy-fetch", "--no-replace-objects",
                                    "cat-file", "blob", oid], cwd=b.HERE, stderr=subprocess.DEVNULL)
    if hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest() != oid:
        raise AssertionError("public-object")
    return data


@unittest.skipUnless(PUBLIC, "requires two public Git objects")
class Public(unittest.TestCase):
    def test_shared_geometry_and_producer_times_only(self):
        contract, e = b.pins()
        c05 = public_object(e["c05ShellBlob"])
        self.assertEqual(b.sha(c05), contract["publicGeometry"]["zipSha256"])
        with ZipFile(io.BytesIO(c05)) as archive:
            script = archive.read("replay-data.js")
            self.assertEqual(b.sha(script), contract["publicGeometry"]["scriptSha256"])
            source = b.parse(script[len(b"window.CT_REPLAY = "):-2])
            links = b.source_links(archive, source, contract, e)
        hashes = b.check_links(links, contract)
        self.assertEqual(len(set(hashes.values())), 3)
        lower = public_object(e["lowerBlob"])
        self.assertEqual(b.sha(lower), e["lowerSha256"])
        clock = []
        for f in b.parse(lower)["frames"]:
            key = dict(t=f["t"], phase=f["direction"], pelvisDropMm=f["pelvis_drop_mm"])
            if f.get("hold_until") is not None:
                key["holdUntil"] = f["hold_until"]
            clock.append(key)
        b.check_clock(clock)
        self.assertEqual(b.sha(b.canonical(clock)), e["clockSha256"])
        # In-memory identity copy for exercising the post-import reader only.
        snapshot = b.parse(b.canonical(dict(schema=b.MAPPED, clock=clock, links=links)))
        self.assertEqual(b.check_mapped(snapshot, contract, hashes, clock), hashes)
        left, right = (link["buffer"] for link in snapshot["links"][1:])
        left["positionsF32LE"], right["positionsF32LE"] = right["positionsF32LE"], left["positionsF32LE"]
        self.assertRaisesRegex(b.Reject, "buffer-encoding-size", b.check_mapped,
                               snapshot, contract, hashes, clock)
        print("PUBLIC_GEOMETRY=3 PUBLIC_CLOCK=571 POST_FIXTURE=1 SWAP_REJECTED=1 B_KEYS=0 FK_KEYS=0")


if __name__ == "__main__":
    unittest.main()
