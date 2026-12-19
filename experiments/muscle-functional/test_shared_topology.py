"""Run from this directory with python3 -B -m unittest -v test_shared_topology."""
import copy
import hashlib
import json
import unittest
from itertools import product
from pathlib import Path

import mtu
from shared_topology import validate_shared_topology


FIXTURE = Path(__file__).with_name("registry.muscle01a.synthetic.json").read_bytes()
SOL = "soleus"
TA = "tibialis_ant"
WRAP = {"wrap": "guide"}


def sphere_guide():
    return dict(type="sphere", body="tibia", center=[0, 0, 0], radius=0.01)


def short_routes():
    for n in range(2, 6):
        for points in map("".join, product("SJH", repeat=n)):
            for gaps in product(("", "*"), repeat=n - 1):
                yield points, "".join(p + g for p, g in zip(points, gaps)) + points[-1]


class SharedTopologyTests(unittest.TestCase):
    def setUp(self):
        self.raw = json.loads(FIXTURE)
        self.bodies = {p["body"] for p in self.raw["points"].values()}

    def check_guard(self, registry, reason=None):
        before = copy.deepcopy(registry)
        if reason is None:
            self.assertIs(validate_shared_topology(registry), True)
        else:
            with self.assertRaisesRegex(mtu.RegistryError, reason):
                validate_shared_topology(registry)
        self.assertEqual(registry, before)

    def test_pinned_synthetic_registry(self):
        self.assertEqual(hashlib.sha256(FIXTURE).hexdigest(),
                         "29be9bcd5a3fe9f2a22ab0f64fae9028550e93f56d1e18674f50f79274c25587")
        registry = mtu.load_registry(self.raw)
        self.assertTrue(mtu.validate(registry, self.bodies))
        self.check_guard(registry)

    def test_five_qa_mutations(self):
        # Mutate before normalization so neither copy can mask a missed check.
        for reason, mutate, default_accepts in (
            ("omitted .*soleus", lambda r: r["achilles"]["members"].remove(SOL), True),
            ("duplicate .*soleus", lambda r: r["achilles"]["members"].append(SOL), True),
            ("repeated traversal",
             lambda r: r["muscles"][SOL]["path"].extend(["join", "heel"]), True),
            ("unrelated .*tibialis_ant", lambda r: r["achilles"]["members"].append(TA), False),
            ("reverse traversal", lambda r: r["achilles"]["path"].reverse(), False),
        ):
            with self.subTest(reason=reason, default_accepts=default_accepts):
                raw = json.loads(FIXTURE)
                mutate(raw)
                registry = mtu.load_registry(raw)
                if default_accepts:
                    self.assertTrue(mtu.validate(registry, self.bodies))
                else:
                    with self.assertRaises(mtu.RegistryError):
                        mtu.validate(registry, self.bodies)
                self.check_guard(registry, reason)

    def test_all_routes_and_both_directions(self):
        for mid, path, reason in (
            (SOL, ["sol", "join", "heel", "front", "join", "heel"], "repeated traversal"),
            (SOL, ["sol", "heel", "join"], "reverse traversal"),
            (SOL, ["sol", "join", "front", "heel"], "unrelated .*soleus"),
            (TA, ["ta", "join", "heel"], "omitted .*tibialis_ant"),
            (TA, ["ta", "heel", "join"], "reverse traversal"),
        ):
            with self.subTest(mid=mid, path=path):
                registry = mtu.load_registry(json.loads(FIXTURE))
                registry["muscles"][mid]["path"] = path
                self.check_guard(registry, reason)

    def test_wrap_elsewhere_supported_but_never_skipped_on_shared_edge(self):
        self.raw["wraps"] = {"guide": sphere_guide()}
        for mid, path, reason in (
            (SOL, ["sol", WRAP, "join", "heel"], None),
            (SOL, ["sol", "join", WRAP, "heel"], "intervening wrap"),
            (SOL, ["sol", "join", "heel", WRAP, "join"], "intervening wrap"),
            (TA, ["ta", "join", WRAP, "heel"], "intervening wrap"),
        ):
            with self.subTest(mid=mid, path=path):
                registry = mtu.load_registry(copy.deepcopy(self.raw))
                registry["muscles"][mid]["path"] = path
                self.assertTrue(mtu.validate(registry, self.bodies))
                self.check_guard(registry, reason)
        self.raw["achilles"]["path"].insert(1, WRAP)
        self.check_guard(mtu.load_registry(self.raw), "no wraps")

    def test_short_routes_against_literal_token_counts(self):
        # All 2-5 point SOL routes, with or without a wrap in each gap and
        # with or without a declaration. No path parser reuse or pose data.
        ids = {"S": "sol", "J": "join", "H": "heel", "*": WRAP}
        for declared in (True, False):
            raw = json.loads(FIXTURE)
            raw["wraps"] = {"guide": sphere_guide()}
            if not declared:
                raw["achilles"]["members"].remove(SOL)
            registry = mtu.load_registry(raw)
            for points, route in short_routes():
                valid = (not any(p + p in points for p in "SJH") and "HJ" not in points
                         and "J*H" not in route and route.count("JH") == int(declared))
                registry["muscles"][SOL]["path"] = [ids[c] for c in route]
                with self.subTest(route=route, declared=declared):
                    if valid:
                        self.assertIs(validate_shared_topology(registry), True)
                    else:
                        with self.assertRaises(mtu.RegistryError):
                            validate_shared_topology(registry)

    def test_malformed_wrap_refused(self):
        registry = mtu.load_registry(self.raw)
        registry["wraps"]["guide"] = dict(type="cylinder", body="tibia", center=[0, 0, 0],
                                          axis=[0, 0, 1], side=1, radius=0.01)
        registry["wraps"]["unknown"] = dict(type="other")
        for prefix in ([WRAP, "sol"], ["sol", WRAP, WRAP], ["sol", {"wrap": "missing"}],
                       ["sol", {"wrap": "unknown"}], ["sol", {"wrap": "guide", "extra": 1}]):
            with self.subTest(prefix=prefix):
                registry["muscles"][SOL]["path"] = prefix + ["join", "heel"]
                self.check_guard(registry, "unsupported wrap")
        registry["muscles"][SOL]["path"] = ["sol", WRAP, "join", "heel"]
        self.check_guard(registry)
        registry["wraps"]["guide"]["side"] = 0
        self.check_guard(registry, "invalid wrap direction")

    def test_duplicate_edge_in_either_direction(self):
        registry = mtu.load_registry(self.raw)
        for path in (["join", "heel"], ["heel", "join"]):
            with self.subTest(path=path):
                registry["shared"]["alias"] = dict(registry["shared"]["achilles"], path=path)
                self.check_guard(registry, "duplicate physical edge")

    def test_adjacent_shared_edges_and_optional_muscle_declarations(self):
        registry = mtu.load_registry(self.raw)
        members = ["gastroc_med", "gastroc_lat"]
        for mid in members:
            registry["muscles"][mid]["path"].insert(1, "front")
        self.check_guard(registry, "undeclared pair")
        wrapped = copy.deepcopy(registry)
        wrapped["wraps"]["guide"] = sphere_guide()
        wrapped["muscles"][members[0]]["path"].insert(2, WRAP)
        self.check_guard(wrapped, "undeclared pair")
        registry["shared"]["proximal"] = dict(path=["front", "join"], members=members)
        for mid in members:
            registry["muscles"][mid]["shared_edges"] = ["proximal", "achilles"]
        registry["shared"]["achilles"]["members"].reverse()
        self.check_guard(registry)
        for ids in (["achilles"], ["proximal", "achilles", "achilles"], ["missing"], None):
            with self.subTest(ids=ids):
                registry["muscles"]["gastroc_med"]["shared_edges"] = ids
                self.check_guard(registry, "shared_edges")

    def test_exact_anchor_alias_cannot_hide_omitted_member(self):
        self.raw["points"]["copy"] = copy.deepcopy(self.raw["points"]["heel"])
        self.raw["muscles"][SOL]["path"][-1] = "copy"
        self.raw["achilles"]["members"].remove(SOL)
        registry = mtu.load_registry(self.raw)
        self.check_guard(registry, "ambiguous shared endpoint")
        # Identical local numbers on a different body do not identify a point.
        registry["points"]["copy"]["body"] = "forefoot"
        self.check_guard(registry)

    def test_legacy_record_cannot_disagree_with_loaded_table(self):
        registry = mtu.load_registry(self.raw)
        registry["achilles"]["members"].remove(SOL)
        self.check_guard(registry, "legacy achilles conflicts")
        del registry["achilles"]
        self.check_guard(registry)
        registry["shared"].clear()
        self.check_guard(registry, "no declared shared edge")

    def test_ambiguous_or_unknown_ids(self):
        registry = mtu.load_registry(self.raw)
        for field, value in (("path", ["join", "join"]), ("path", ["join", "unknown"]),
                             ("path", ["join", []]), ("wrap", "guide"), ("direction", -1),
                             ("members", []), ("members", [SOL, {}]),
                             ("members", [SOL, "unknown"]), ("members", SOL)):
            with self.subTest(field=field, value=value):
                changed = copy.deepcopy(registry)
                changed["shared"]["achilles"][field] = value
                self.check_guard(changed, "achilles")

    def test_bad_path_or_point_identity_refused(self):
        registry = mtu.load_registry(self.raw)
        for change, reason in (({"path": []}, "expected a path"),
                               ({"wrap": "guide"}, "outside path"),
                               ({"path": ["sol", "unknown"]}, "unknown point"),
                               ({"path": ["join", "join", "heel"]}, "self-loop")):
            with self.subTest(change=change):
                changed = copy.deepcopy(registry)
                changed["muscles"][SOL].update(change)
                self.check_guard(changed, reason)
        registry["points"]["heel"]["xyz"][0] = float("inf")
        self.check_guard(registry, "invalid body-local point identity")
        del registry["points"]
        self.check_guard(registry, "missing points table")


if __name__ == "__main__":
    unittest.main()
