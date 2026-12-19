"""Transport tests on the delivered bytes. Set EVENTS and SHA256. No motion calculations."""
from io import BytesIO
import json
from math import inf, nextafter
import os
from pathlib import Path
import unittest
from zipfile import ZipFile

from read_events import Events, GM, canonical, metadata, sha, stamp


def mutate(data, *, edit=None, damage=None, update_file=False):
    """In-memory copy only. Recalculate the outer digest before testing internal bindings."""
    with ZipFile(BytesIO(data)) as arc:
        files = {name: arc.read(name) for name in arc.namelist()}
    doc = json.loads(files["manifest.json"])
    if damage is not None:
        name = doc["blocks"][doc["rows"][GM]["k091"][damage]]["file"]
        buf = files[name]
        files[name] = buf[:-1]+bytes([buf[-1] ^ 1])
        if update_file:
            doc["files_sha256"][name] = sha(files[name])
    if edit is not None:
        edit(doc)
    files["manifest.json"] = canonical(doc)+b"\n"
    buffer = BytesIO()
    with ZipFile(buffer, "w") as arc:
        for name, raw in sorted(files.items()):
            arc.writestr(name, raw)
    return buffer.getvalue()


class Transfer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.src = Path(os.environ["EVENTS"]).read_bytes()
        cls.bundle = Events(cls.src, os.environ["SHA256"])

    def rejected(self, reason, **kwargs):
        candidate = mutate(self.src, **kwargs)
        with self.assertRaisesRegex(ValueError, reason):
            Events(candidate, sha(candidate))

    def test_payload_identity(self):
        a = self.bundle
        for mesh, rows in a.rows.items():
            for sid, row in rows.items():
                x = a.data(mesh, sid)
                for k in ("V", "C", "V64", "V32", "touched"):
                    self.assertEqual(sha(x[k].tobytes()), a.manifest["blocks"][row[k]]["sha256"])
                self.assertEqual(stamp(x["pose"]["tibia"]), a.poses[sid]["tibia_sha256"])
                numeric = x["tibia"].ravel(order="F").astype("<f8", copy=False)
                self.assertEqual(sha(numeric.tobytes()), a.poses[sid]["tibia_f64le_sha256"])

    def test_outer_hash_before_parsing(self):
        with self.assertRaisesRegex(ValueError, "zip-hash"):
            Events(b"not a zip", sha(self.src))

    def test_wrong_parent(self):
        self.rejected("parent-hash", edit=lambda m: m.update(parent_sha256="0"*64))

    def test_changed_file(self):
        self.rejected("member-hash", damage="touched")

    def test_changed_block_even_with_rehashed_file(self):
        self.rejected("block-hash", damage="V64", update_file=True)

    def test_target_id(self):
        def swap(m):
            e = m["events"]["down_"+GM]
            e["target"][0] = 2335
            e["sha256"] = metadata(e)
        self.rejected("event-id", edit=swap)

    def test_row_id(self):
        def swap(m):
            r = m["rows"][GM]["k091"]
            r["id"] = "k092"
            r["sha256"] = metadata(r)
        self.rejected("row-id", edit=swap)

    def test_rehashed_face_id(self):
        def change(m):
            topo = m["topology"][GM]
            topo["face_ids"][0] = 0
            topo["sha256"] = metadata(topo)
        self.rejected("parent-binding", edit=change)

    def test_sibling_ids(self):
        def swap(m):
            event = m["events"]["up_"+GM]
            level = event["levels"][-1]
            level["control"] = level["event"]
            event["sha256"] = metadata(event)
        self.rejected("control-pair", edit=swap)

    def test_timestamp_one_ulp(self):
        def change(m):
            p = m["poses"]["m091"]
            p["time"] = nextafter(p["time"], inf)
            p["time_hex"] = p["time"].hex()
            p["sha256"] = metadata(p)
        self.rejected("time-or-pose", edit=change)

    def test_alpha_one_ulp(self):
        def change(m):
            p = m["poses"]["m100"]
            p["alpha"] = nextafter(p["alpha"], inf)
            p["alpha_hex"] = p["alpha"].hex()
            p["sha256"] = metadata(p)
        self.rejected("time-or-pose", edit=change)


if __name__ == "__main__":
    unittest.main()
