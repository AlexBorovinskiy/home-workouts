"""Format regressions for independent QA #7883276096. No source geometry."""
import base64
import hashlib
import unittest

import numpy as np

from seek2 import InputError, buffers, format_inventory, instance_faces, surface


def b64(a):
    return base64.b64encode(a.tobytes()).decode("ascii")


class FormatTests(unittest.TestCase):
    def setUp(self):
        self.p = np.arange(12, dtype="<f4").reshape(-1, 3)
        self.ix = np.array([3,1,2, 0,1,3], dtype="<u2")
        self.rec = dict(positionCount=4, positionsF32LE=b64(self.p), indexBits=16,
                        indexCount=len(self.ix), indicesLE=b64(self.ix))
        self.raw = dict(positionCount=3, positionsF32LE=b64(self.p[:3]))

    def test_exact_buffers_and_face_numbers(self):
        b = buffers(self.rec)
        v, vertex_digest = surface(self.rec)
        self.assertEqual(vertex_digest, hashlib.sha256(self.p.tobytes()).hexdigest())
        self.assertEqual(b.vertex_sha256,vertex_digest)
        self.assertEqual(b.index_sha256,hashlib.sha256(self.ix.tobytes()).hexdigest())
        self.assertEqual(b.positions.tobytes(), self.p.tobytes())
        self.assertEqual(b.indices.tobytes(), self.ix.tobytes())
        self.assertFalse(any(x.flags.writeable for x in (b.positions, b.indices, v)))
        np.testing.assert_array_equal(v[0], self.p[[3,1,2]])
        np.testing.assert_array_equal(v[1], self.p[[0,1,3]])
        changed = buffers(dict(self.rec,indicesLE=b64(self.ix[::-1])))
        self.assertNotEqual(b.index_sha256,changed.index_sha256)
        self.assertEqual(b.vertex_sha256, changed.vertex_sha256)
        self.assertFalse(np.array_equal(v, changed.triangles()))

    def test_unsigned_little_endian_and_qa_record_size(self):
        p = np.arange(309*3,dtype="<f4").reshape(-1,3)
        ix = np.arange(588*3,dtype="<u2")%309
        b = buffers(dict(self.rec,positionCount=309,positionsF32LE=b64(p),
                         indexCount=len(ix),indicesLE=b64(ix)))
        self.assertEqual(b.triangles().shape,(588,3,3))
        np.testing.assert_array_equal(b.triangles().reshape(-1,3),p[ix])
        big = np.arange(65536*3,dtype="<f4").reshape(-1,3)
        ids = np.array([65535,0,32768],dtype="<u2")
        b = buffers(dict(self.rec,positionCount=len(big),positionsF32LE=b64(big),
                         indexCount=3,indicesLE=b64(ids)))
        np.testing.assert_array_equal(b.triangles()[0],big[ids])

    def test_missing_index_metadata(self):
        for field in ("indexCount", "indicesLE", "indexBits"):
            bad = dict(self.rec)
            del bad[field]
            with self.subTest(field=field), self.assertRaises(InputError):
                buffers(bad)
        with self.assertRaises(InputError):
            buffers(dict(self.raw, indexBits=16, indexCount=3))
        with self.assertRaises(InputError):
            buffers(dict(self.rec, indicesLE=None))

    def test_corrupt_indices(self):
        for change in (dict(indicesLE=""),dict(indicesLE="!"),dict(indicesLE=b64(self.ix[:-1])),
                       dict(indexCount=5,indicesLE=b64(self.ix[:-1])), dict(indexCount=6.0),
                       dict(indexCount=0),dict(indexCount=True),dict(indexBits=8),
                       dict(indexBits=32),dict(indexBits=16.0),
                       dict(indicesLE=b64(np.array([0,2,4,0,2,1],dtype="<u2"))),
                       dict(indicesLE=b64(np.array([65535,0,1,1,2,3],dtype="<u2")))):
            with self.subTest(change=change), self.assertRaises(InputError):
                buffers(dict(self.rec,**change))

    def test_invalid_positions(self):
        for bad in (dict(self.rec, positionCount=5),dict(self.rec, positionCount=4.0),
                    dict(self.rec,positionsF32LE=""),dict(self.rec,positionsF32LE=b64(self.p[:-1])),
                    dict(self.rec,positionsF32LE=b64(self.p*np.float32("nan"))),
                    dict(self.raw,positionCount=4,positionsF32LE=b64(self.p))):
            with self.assertRaises(InputError):
                buffers(bad)

    def test_mirror_keeps_face_order_and_flips_winding(self):
        original = np.arange(18,dtype="<f4").reshape(2,3,3)
        b = buffers(dict(positionCount=6, positionsF32LE=b64(original)))
        self.assertIsNone(buffers(dict(self.raw, indicesLE="", indexCount=0)).indices)
        self.assertIsNone(b.indices)
        self.assertIsNone(b.index_sha256)
        f = b.triangles()
        np.testing.assert_array_equal(instance_faces(f,True), original[:,[0,2,1]]*[1,1,-1])
        np.testing.assert_array_equal(instance_faces(f,False),original)
        np.testing.assert_array_equal(f,original)

    def inventory(self):
        # Only 107/139 source records are mounted. Reflections do not consume
        # the remaining native-side records. IDs are local dummy labels.
        ix, soup = buffers(self.rec), buffers(self.raw)
        records={i:(ix if i<60 else soup) for i in range(139)}
        uses=[]
        for i in [*range(30), *range(60,137)]:
            uses.append({"id":f"A{i}","geometry":i,"mirrorZ":False})
            if i<83:
                uses.append({"id":f"B{i}","geometry":i,"mirrorZ":True})
        return records,uses

    def test_all_160_references(self):
        records, uses = self.inventory()
        self.assertEqual(format_inventory(records,uses),
                         dict(records=139,unindexed=79,indexedU16=60,referenced=107,unused=32,
                              indexedReferenced=30,indexedUnused=30,indexedInstances=60,
                              indexedMirrors=30,unindexedInstances=100,unindexedMirrors=23,
                              instances=160))
        self.assertEqual(len(records),139)
        faces=records[uses[1]["geometry"]].triangles()
        np.testing.assert_array_equal(instance_faces(faces,True), self.p[[3,2,1,0,3,1]].reshape(2,3,3)*[1,1,-1])
        np.testing.assert_array_equal(records[0].indices,self.ix)

    def test_incomplete_or_duplicate_instances(self):
        records, uses = self.inventory()
        for bad in (uses[:-1], [uses[0],*uses[2:],uses[0]],
                    [*uses[:-1],dict(uses[-1],geometry=999)],
                    [*uses[:-1],dict(uses[-1],geometry=135)],
                    [*uses[:-1],dict(uses[-1],geometry=31)],
                    [*uses[:-1],dict(uses[-1],id="")]):
            with self.assertRaises(InputError):
                format_inventory(records,bad)
        with self.assertRaises(InputError):
            format_inventory({**records,1:buffers(self.raw)},uses)
        with self.assertRaises(InputError):
            format_inventory({k:v for k,v in records.items() if k != 138},uses)

    def test_mirror_count_and_format_mutations(self):
        records, uses = self.inventory()
        for i in (0,1,60,61):
            with self.assertRaises(InputError):
                format_inventory(records,[*uses[:i],dict(uses[i],mirrorZ=not uses[i]["mirrorZ"]),*uses[i+1:]])
        for i in ("yes",1,None):
            with self.assertRaises(InputError):
                format_inventory(records,[dict(uses[0],mirrorZ=i),*uses[1:]])
        # Preserve total mirror count but change the indexed/unindexed split.
        uses[0]["mirrorZ"]=True
        uses[61]["mirrorZ"]=False
        with self.assertRaises(InputError):
            format_inventory(records,uses)


if __name__ == "__main__":
    unittest.main()
