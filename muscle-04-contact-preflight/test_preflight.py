"""Adversarial synthetic contracts using original, hash-checked C geometry code."""
from copy import deepcopy
from dataclasses import replace
import json
import math
from unittest import TestCase, main

import pins
import preflight as pf
from synthetic import CLOCK, dump, fixture, gaps


GM, GL = "gastroc_med_vertices", "gastroc_lat_vertices"


class ContractTests(TestCase):
    @classmethod
    def setUpClass(cls):
        ref, evidence, files, snapshots = fixture()
        cls.ref, cls.evidence, cls.files, cls.snapshots = ref, evidence, files, snapshots
        cls.doc = json.loads(files["out"])

    def reject(self, code, *, ref=None, proof=None, **overrides):
        with self.assertRaisesRegex(pf.Blocked, "^" + code + "$"):
            pf.check_keys(ref or self.ref, proof or self.evidence, **(self.files | overrides))

    def reject_doc(self, code, doc):
        # Refresh only the transport hash so failures exercise deeper checks.
        raw = doc if isinstance(doc, bytes) else dump(doc)
        self.reject(code, proof=replace(self.evidence, out_sha=pf.sha(raw)), out=raw)

    def test_full_synthetic_match_returns_count_only(self):
        before = deepcopy(self.snapshots)
        self.assertEqual(pf.check_keys(self.ref, self.evidence, **self.files), 3)
        self.assertEqual(self.snapshots, before)
        self.assertNotEqual(self.doc["rows"][1][GM][42],
                            list(self.files["player"](1, pf.MEMBERS[0]).xyz[42]))

    def test_reported_inputs_do_not_match(self):
        self.assertEqual(pins.reported_status(), dict(
            index="UNKNOWN", model="MISMATCH", motion="MATCH", deform="MISMATCH"))
        self.reject("source-identity", proof=replace(self.evidence, sources=pins.REPORTED))

    def test_wrong_archives_or_reformatted_motion(self):
        with self.assertRaisesRegex(pf.Blocked, "c-zip"):
            pins.check_c(b"not even a ZIP", self.evidence, **self.files)
        with self.assertRaisesRegex(pf.Blocked, "motion-sha256"):
            pins.pinned_motion(self.files["motion"])
        self.reject("source-motion", motion=self.files["motion"] + b"\n")

    def test_manifest_required_and_bound(self):
        for item in [None, b"", b" \t"]:
            with self.subTest(item=item):
                self.reject("manifest-missing", manifest=item)
        self.reject("manifest-digest", manifest=b"untrusted")
        without_manifest = self.files.copy()
        del without_manifest["manifest"]
        with self.assertRaisesRegex(pf.Blocked, "manifest-missing"):
            pf.check_keys(self.ref, self.evidence, **without_manifest)
        with self.assertRaisesRegex(pf.Blocked, "no-independent-evidence"):
            pf.check_keys(self.ref, None, **self.files)

    def test_same_size_wrong_source_stops_before_geometry(self):
        def forbidden(*args):
            self.fail("source mismatch reached geometry")

        for name in ("index", "motion", "deform"):
            with self.subTest(name=name):
                raw = self.files[name]
                altered = raw.replace(b"0.", b"1.", 1)
                self.assertNotEqual(altered, raw)
                self.assertEqual(len(altered), len(raw))
                self.reject("source-" + name, **{name: altered}, player=forbidden)
                forged = replace(self.evidence.sources, **{name: pf.sha(altered)})
                self.reject("source-identity", proof=replace(self.evidence, sources=forged),
                            **{name: altered}, player=forbidden)
        self.reject("producer", proof=replace(self.evidence, producer="0" * 40))

    def test_source_models_and_embedded_digest(self):
        bad = replace(self.ref.sources, model="0" * 64)
        self.reject("source-model", ref=replace(self.ref, sources=bad),
                    proof=replace(self.evidence, sources=bad))
        with self.assertRaisesRegex(pf.Blocked, "model-digest"):
            pf.model_bytes(self.files["index"].replace(b"0.", b"2.", 1))
        with self.assertRaisesRegex(pf.Blocked, "model-script"):
            pf.model_bytes(self.files["index"] * 2)

    def test_unverified_bytes(self):
        self.reject("out-digest", out=self.files["out"] + b" ")
        self.reject_doc("json", b"\xff")
        self.reject_doc("duplicate-field", self.files["out"].replace(b'"t":0.0', b'"t":0.0,"t":0.0', 1))

    def test_schema_and_assumptions(self):
        for name, value in (("schema", "v2"), ("assumptions", "other"), ("indices", [])):
            with self.subTest(name=name):
                self.reject_doc("assumptions" if name == "assumptions" else "schema",
                                self.doc | {name: value})

    def test_order_and_names(self):
        self.reject("master-order", proof=replace(self.evidence, order=pf.MEMBERS))
        for order in (pf.MEMBERS, ("SOL", "GM", "GL"), ("soleus",) * 3):
            self.reject_doc("order", self.doc | {"order": order})
        for field in ("GM", "soleus_vertices", "key", "holdUntil", "contact"):
            doc = deepcopy(self.doc)
            doc["rows"][1][field] = doc["rows"][1].pop(GM)
            self.reject_doc("row-fields", doc)

    def test_missing_duplicated_reordered_shifted_keys(self):
        a, b, c = self.doc["rows"]
        for rows in ([a, c], [a, b, b, c]):
            self.reject_doc("key-count", self.doc | {"rows": rows})
        for rows in ([a, c, b], [a, a, c], [a, b | {"t": math.nextafter(2., 3.)}, c],
                     [a | {"t": False}, b, c]):
            self.reject_doc("key-time", self.doc | {"rows": rows})
        for token in (b'1e-400', b'1e-30'):
            bad = self.files["out"].replace(b'"t":0.0', b'"t":' + token, 1)
            self.reject_doc("lossy-number" if token == b'1e-400' else "key-time", bad)

    def test_hold_is_independent_of_out_times(self):
        for hold in (None, 2.25, 2.50001):
            clock = (CLOCK[0], (2., hold), CLOCK[2])
            self.reject("clock", proof=replace(self.evidence, clock=clock))
        self.reject("clock-time", proof=replace(self.evidence, clock=((0., 2.), *CLOCK[1:])))
        self.reject("clock-hold", proof=replace(self.evidence, clock=((0., False), *CLOCK[1:])))
        self.reject("clock-end", proof=replace(self.evidence, clock=(*CLOCK[:2], (4.5, 5.))))

    def test_units_side_axes_and_matrix_layout(self):
        for i, wrong in enumerate(("L", "tibia", "mm", "ms", "Z up", "row-major")):
            space = list(pf.SPACE)
            space[i] = wrong
            self.reject("space", proof=replace(self.evidence, space=tuple(space)))

    def test_invalid_numbers_and_shape(self):
        for bad, code in [(True, "xyz"), ("1", "xyz"), (None, "xyz"), (1e40, "float32")]:
            doc = deepcopy(self.doc)
            doc["rows"][0][GM][1][2] = bad
            self.reject_doc(code, doc)
        for token in (b"NaN", b"Infinity", b"-Infinity", b"1e999"):
            doc = deepcopy(self.doc)
            doc["rows"][0][GL][1][0] = "INVALID"
            self.reject_doc("nonfinite", dump(doc).replace(b'"INVALID"', token))
        doc = deepcopy(self.doc)
        doc["rows"][0][GL][4].pop()
        self.reject_doc("xyz", doc)
        doc["rows"][0][GL].pop()
        self.reject_doc("vertex-count", doc)

    def test_metadata_inside_sources_is_checked_even_after_rehash(self):
        for filename, code, change in (
            ("motion", "motion-clock", lambda d: d["frames"][1].pop("hold_until")),
            ("motion", "motion-frame", lambda d: d["schema"].update(frame="millimetres")),
            ("deform", "deform-time", lambda d: d["rows"][1].update(t=1.75)),
            ("deform", "deform-members", lambda d: d["rows"][0]["bellies"].pop("soleus")),
            ("deform", "deform-guides", lambda d: d["rows"][0]["bellies"]["soleus"]["radii"].pop()),
        ):
            with self.subTest(code=code):
                doc = json.loads(self.files[filename])
                change(doc)
                raw = dump(doc)
                sources = replace(self.ref.sources, **{filename: pf.sha(raw)})
                self.reject(code, ref=replace(self.ref, sources=sources),
                            proof=replace(self.evidence, sources=sources), **{filename: raw})

    def test_player_winding_and_indices(self):
        player = self.files["player"]
        base = player(0, "soleus")
        for start, code in [((0, 1, 2), "player-topology"), ((0, 2, len(base.xyz)), "player-topology"),
                            ((False, 2, 1), "indices")]:
            altered = replace(base, indices=start + base.indices[3:])
            self.reject(code, player=lambda k, name: altered if name == "soleus" else player(k, name))

    def test_producer_winding_and_material_ids(self):
        base = self.files["player"](0, "soleus")
        changed = replace(base, indices=(0, 1, 2) + base.indices[3:])
        bindings = list(self.evidence.bindings)
        ids = list(range(len(base.xyz)))
        bindings[0] = (pf.bind(0, "soleus", changed, ids), *bindings[0][1:])
        self.reject("topology", proof=replace(self.evidence, bindings=tuple(bindings)))
        ids[11], ids[12] = ids[12], ids[11]
        with self.assertRaisesRegex(pf.Blocked, "material-id"):
            pf.bind(0, "soleus", base, ids)

    def test_permuted_original_same_topology(self):
        player = self.files["player"]
        for target in pf.ORDER:
            base = player(1, target)
            xyz = list(base.xyz)
            xyz[2], xyz[3] = xyz[3], xyz[2]
            changed = replace(base, xyz=xyz)
            self.reject("original-vertices", player=lambda k, name:
                        changed if (k, name) == (1, target) else player(k, name))

    def test_permuted_corrected_vertices_with_unchanged_topology(self):
        for name in (GM, GL):
            doc = deepcopy(self.doc)
            mesh = doc["rows"][-1][name]
            mesh[10], mesh[11] = mesh[11], mesh[10]
            self.reject_doc("vertex-binding", doc)
        doc = deepcopy(self.doc)
        row = doc["rows"][1]
        row[GM], row[GL] = row[GL], row[GM]
        self.reject_doc("fixed-poles", doc)

    def test_unmoved_poles_checked_at_both_ends(self):
        for field in (GM, GL):
            for slot in (0, -1):
                doc = deepcopy(self.doc)
                doc["rows"][0][field][slot][0] += .001
                self.reject_doc("fixed-poles", doc)

    def test_missing_or_reused_binding(self):
        a, b, c = self.evidence.bindings
        self.reject("no-player-capture", player=None)
        self.reject("binding-missing", proof=replace(self.evidence, bindings=(a, (None, *b[1:]), c)))
        self.reject("binding-count", proof=replace(self.evidence, bindings=(a, c)))
        self.reject("binding-members", proof=replace(self.evidence, bindings=(a, b[1:], c)))
        # Even equal stance/return positions are bound to distinct keys.
        self.reject("topology", proof=replace(self.evidence, bindings=(a, b, a)))

    def test_junction_changes_positions_even_when_indices_match(self):
        player = self.files["player"]
        for row in self.snapshots:
            for snap in row.values():
                xyz, old = snap["xyz"], snap["legacy"]
                slots = [i for i, (p, q) in enumerate(zip(xyz, old, strict=True)) if p != q]
                self.assertEqual(slots, list(range(len(xyz) - 257, len(xyz))))

        def legacy(k, name):
            return replace(player(k, name), xyz=self.snapshots[k][name]["legacy"])

        self.reject("original-vertices", player=legacy)

    def test_two_clear_keys_can_have_intersecting_midpoint(self):
        self.assertEqual(gaps(), (1., -1., 1.))

    def test_play_and_scrub_can_reuse_only_keys_and_closed_hold(self):
        pins.exercise_clock(CLOCK)
        visits = [(0, 0), (2, 1), (2.25, 1), (2.5, 1), (4.5, 2)]
        for t, key in visits + list(reversed(visits)):
            self.assertEqual(pf.key_or_hold(CLOCK, t), key)
        for t in (.75, math.nextafter(2., 0.), math.nextafter(2.5, 3.), 3.5):
            with self.assertRaisesRegex(pf.Blocked, "off-key"):
                pf.key_or_hold(CLOCK, t)
        for t in (-1., 5., math.inf, math.nan, False):
            with self.assertRaisesRegex(pf.Blocked, "sample-time"):
                pf.key_or_hold(CLOCK, t)


if __name__ == "__main__":
    main()
