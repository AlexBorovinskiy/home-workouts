"""Synthetic only. Exercise the actual offline CLI without opening any donor files."""
from contextlib import ExitStack, redirect_stdout
from copy import deepcopy
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import independent
import masks
from geometry import sha
from review import decode_json, pack
from surface_candidate import main
from test_labels import synthetic


class SurfaceImport(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        root = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        html, self.point, self.draft = (root / name for name in ("test.html", "point", "draft"))
        raw, proofs, meta, self.tri = synthetic()
        html.write_bytes(raw)
        stack.enter_context(patch.multiple(masks, HTML_SHA=sha(raw), HTML_SIZE=len(raw),
                                           PROOF=proofs, load=lambda: (meta, self.tri)))
        stack.enter_context(patch.object(independent, "HTML_SHA", sha(raw)))
        self.session = independent.Independent(masks.read_source(html), "A")
        self.args = ["--soleus-html", str(html), "--reviewer", "A", "--component", "p0.c1",
                     "--point", str(self.point)]

    def preview(self, weights=(.25, .25, .5), component="p0.c1"):
        part = self.session.search[component]
        face = part["faces"][0]
        a, b, c = self.tri["tibia"][face].astype(float)
        x, y, z = weights
        mark = dict(bone="tibia", mesh_sha256=part["mesh_sha256"], component=component,
                    mask=part["mask"], label="SYNTHETIC", role="boundary", category="soleal_line",
                    face=face, weights=list(weights), localM=(x*a+y*b+z*c).tolist(),
                    view="posterior", uncertaintyM=.001, uncertaintyMethod="synthetic only",
                    heldOutResidualM=None)
        return dict(side="R", provenance="computed-preview", policy="project-within-component",
                    landmark=mark)

    def run_cli(self, packet, *extra):
        # Allow non-finite JSON tokens here to exercise the validator.
        raw = packet if isinstance(packet, bytes) else json.dumps(packet).encode()
        self.point.write_bytes(raw)
        out = StringIO()
        with redirect_stdout(out):
            main(self.args + list(extra))
        return json.loads(out.getvalue())

    def check_kind(self, result, kind):
        self.assertEqual(result, dict(kind=kind, candidate="UNKNOWN", registration=None,
                                      binding=False, force=False, release=False))

    def test_triangle_boundary(self):
        for w in [(1, 0, 0), (0, 1, 0), (0, 0, 1), (.25, 0, .75), (.25, .5, .25)]:
            with self.subTest(weights=w):
                self.check_kind(self.run_cli(self.preview(w)), "PREVIEW_ONLY")

    def test_free_or_inconsistent(self):
        item = self.preview()
        mark = item["landmark"]
        off_plane = list(mark["localM"])
        off_plane[0] += .001
        for bad in ({"localM": off_plane}, {"localM": mark["localM"]},
                    dict(item, provenance="free"), dict(item, landmark={"localM": off_plane})):
            with self.assertRaisesRegex(ValueError, "FREE_POINT"):
                self.run_cli(bad)
        for field, value, reason in [
                ("bone", "fibula", "bone"), ("mesh_sha256", "0"*64, "hash"),
                ("face", True, "index"), ("face", 1, "localM"),
                ("localM", off_plane, "localM"), ("localM", [0, 0, float("inf")], "localM"),
                ("weights", [.1, .2, .3], "barycentric"), ("weights", [-.1, .6, .5], "barycentric"),
                ("weights", [.25, .75], "weights"), ("weights", [False, 1, 0], "weights"),
                ("weights", [0, float("nan"), 1], "weights"),
                ("weights", [0, 0, float("inf")], "weights"),
                ("uncertaintyMethod", "", "method"), ("uncertaintyM", -1, "metres"),
                ("uncertaintyM", float("nan"), "metres")]:
            with self.subTest(field=field, reason=reason), self.assertRaisesRegex(ValueError, reason):
                self.run_cli(dict(item, landmark={**mark, field: value}))
        with self.assertRaisesRegex(ValueError, "unknown uncertainty"):
            self.run_cli(dict(item, landmark=dict(mark, uncertaintyM=None, uncertaintyMethod=None)))
        for role in ("fit", "heldOut"):
            with self.assertRaisesRegex(ValueError, "boundary only"):
                self.run_cli(dict(item, landmark=dict(mark, role=role, category=None)))

    def test_selected_mask_and_original_order(self):
        item = self.preview()
        other = self.preview(component="p1.c1")
        with self.assertRaisesRegex(ValueError, "selected component"):
            self.run_cli(other)
        # Correct XYZ and weights for the foreign face. Only membership can reject it.
        other["landmark"].update(mask="p0", component="p0.c1")
        with self.assertRaisesRegex(ValueError, "outside component"):
            self.run_cli(other)
        # Swapping equal-weight vertices preserves XYZ, but changes the original buffer.
        self.tri["tibia"][0, [0, 1]] = self.tri["tibia"][0, [1, 0]]
        with self.assertRaisesRegex(ValueError, "mesh SHA-256"):
            self.run_cli(item)

    def test_provenance(self):
        item = self.preview((1, 0, 0))
        for edits in (dict(side="L"), dict(policy="nearest-whole-bone"),
                      dict(provenance="reviewer-A"), dict(confirmed=True)):
            with self.assertRaises(ValueError):
                self.run_cli(dict(item, **edits))
        for field in ("side", "policy", "provenance"):
            with self.assertRaises(ValueError):
                self.run_cli({k: v for k, v in item.items() if k != field})
        manual = dict(item, provenance="reviewer-A", policy="manual-pick")
        doc = decode_json(self.session.default)
        doc["landmarks"]["tibia"] = [manual["landmark"]]
        self.draft.write_bytes(self.session.validate(doc))
        args = ["--draft", str(self.draft)]
        pin = ["--confirmed-sha256", sha(pack(manual))]
        with self.assertRaisesRegex(ValueError, "preview cannot"):
            self.run_cli(item, *args, *pin)
        with self.assertRaisesRegex(ValueError, "confirmation"):
            self.run_cli(pack(manual), *args)
        with self.assertRaisesRegex(ValueError, "confirmation"):
            self.run_cli(pack(manual), *pin)
        with self.assertRaisesRegex(ValueError, "confirmation"):
            self.run_cli(pack(manual), *args, "--confirmed-sha256", sha(pack(item)))
        with self.assertRaisesRegex(ValueError, "provenance"):
            self.run_cli(dict(manual, provenance="reviewer-B"), *args, *pin)
        self.check_kind(self.run_cli(pack(manual), *args, *pin), "HUMAN_ATTESTED")
        # Both triangles contain the same vertex with weights (1,0,0).
        # A valid second representation still isn't the attested original face.
        changed = deepcopy(doc)
        changed["landmarks"]["tibia"][0]["face"] = 1
        self.draft.write_bytes(self.session.validate(changed))
        with self.assertRaisesRegex(ValueError, "absent"):
            self.run_cli(pack(manual), *args, *pin)


if __name__ == "__main__":
    unittest.main()
