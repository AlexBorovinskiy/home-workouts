"""Synthetic input only. Run with a pinned producer source directory for the skin probe."""
import argparse
import ast
from base64 import b64decode
from hashlib import sha1
from io import BytesIO
import json
from math import dist
from pathlib import Path
import subprocess
from struct import iter_unpack
from zipfile import ZipFile

import pins
from preflight import (AXES, DEFORM, LAYOUT, MEMBERS, ORDER, PRODUCER, SCHEMA,
                       SPACE, Evidence, Reference, Sources, Surface, bind,
                       check_keys, require, sha, topology)


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
CLOCK = ((0., None), (2., 2.5), (4.5, None))
IDENTITY = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]
TURN = [0, 0, -1, 0, 0, 1, 0, 0, 1, 0, 0, 0, .1, .2, .3, 1]


def dump(obj):
    return json.dumps(obj, allow_nan=False, separators=(",", ":")).encode()


def synthetic_inputs():
    profiles = {}
    join, heel = [.021, .12, .011], [.015, .04, .018]
    for i, name in enumerate(MEMBERS):
        x, z = .03 * (i + 1), .023 * (i - 1)
        points = [[x, .47, z], [x - .01, .39, z + .006], [x, .23, z], join]
        profiles[name] = [
            dict(body="tibia", local=p, radii=r, tint=.3)
            for p, r in zip(points, [[0, 0], [.011, .017], [.009, .012], [0, 0]], strict=True)]
    profiles["achilles"] = [dict(body="tibia", local=p, radii=[0, 0], tint=1) for p in (join, heel)]
    layer = dict(units="m", side="R", scale=.01, rimRadiiM=[.008, .005],
                 upLocal=[0, 1, 0], posteriorLocal=[-1, 0, 0], lateralLocal=[0, 0, 1],
                 profiles=profiles, shared=dict(achilles=dict(members=MEMBERS, path=["join", "heel"])))
    frames, motion, rows = [], [], []
    for i, (t, hold) in enumerate(CLOCK):
        m = TURN if i == 1 else IDENTITY
        frames.append(dict(t=t, holdUntil=hold, matrices=[m]))
        motion.append(dict(t=t, bones_right=dict(tibia=m)))
        if hold is not None:
            motion[-1]["hold_until"] = hold
        scale = 1.25 if i == 1 else 1
        bellies = {}
        for name in MEMBERS:
            g = profiles[name]
            points = [v["local"] for v in g]
            radii = [[x * scale for x in v["radii"]] for v in g]
            bellies[name] = dict(points=points, radii=radii, scale=scale)
        rows.append(dict(t=t, join=join, heel=heel, bellies=bellies))
    model = dict(synthetic=True, layer=layer, frames=frames, bodies=["tibia"], clock="seconds")
    raw = dump(model)
    index = (b'<script type="application/json" id="model" data-sha256="' + sha(raw).encode()
             + b'">' + raw + b'</script>')
    motion = dump(dict(schema=dict(frame=AXES, matrices=LAYOUT, time="seconds"), frames=motion))
    deform = dump(dict(schema=DEFORM, rows=rows))
    return model, index, motion, deform


def capture(model, deform):
    archive = (ROOT / "frontal-chain-c05/squat-r5-frontal-c05.zip").read_bytes()
    require(sha1(b"blob %d\0" % len(archive) + archive).hexdigest() ==
            "bdb796e4981658004197f34541ecdd5084b69aea", "renderer-archive")
    with ZipFile(BytesIO(archive)) as z:
        renderer = z.read("three-offline.js")
    # Same composition as muscle-04/build.py in the C checkout.
    geometry = (b"'use strict';\nconst makeLegacySkin=(()=>{\n"
                + (ROOT / "muscle-03/shape.js").read_bytes()
                + b"\nreturn makeSkin;})();\n" + (ROOT / "muscle-04/geometry.js").read_bytes())
    display = (ROOT / "muscle-04-triceps/display.js").read_bytes()
    require((sha(renderer), sha(geometry), sha(display)) ==
            (pins.THREE, pins.GEOMETRY, pins.DISPLAY), "player-code")
    payload = dict(renderer=renderer.decode(), geometry=geometry.decode(), display=display.decode(),
                   model=model, keys=deform.decode(), keysSha=sha(deform))
    snapshots = json.loads(subprocess.check_output(["node", str(HERE / "capture.cjs")],
                                                    input=dump(payload), timeout=30))
    for row in snapshots:
        for snap in row.values():
            for field in ("xyz", "legacy"):
                snap[field] = tuple(iter_unpack("<3f", b64decode(snap[field], validate=True)))
    return snapshots


def fixture(assumptions="synthetic"):
    model, index, motion, deform = synthetic_inputs()
    snapshots = capture(model, deform)
    sources = Sources(sha(index), sha(dump(model)), sha(motion), sha(deform))
    guides = tuple(len(model["layer"]["profiles"][name]) for name in ORDER)
    ref = Reference(sources, CLOCK, guides, sha(assumptions.encode()))
    player, bindings, rows = {}, [], []
    for k, snapshots_at_key in enumerate(snapshots):
        row = dict(t=CLOCK[k][0])
        proofs = []
        for name in ORDER:
            snap = snapshots_at_key[name]
            base = Surface(snap["xyz"], tuple(snap["indices"]))
            player[k, name] = base
            ids = range(len(base.xyz))
            final = None
            if name != ORDER[0]:
                # Deliberately distinguish the heads. No contact calculation.
                final = [list(p) for p in base.xyz]
                if k == 1:
                    final[42][0] += .001 if name == MEMBERS[0] else -.002
                row[name + "_vertices"] = final
            proofs.append(bind(k, name, base, ids, final))
        rows.append(row)
        bindings.append(tuple(proofs))
    out = dump(dict(schema=SCHEMA, order=ORDER, assumptions=assumptions, rows=rows))
    manifest = b"opaque synthetic test manifest\n"
    evidence = Evidence(sha(manifest), sha(out), PRODUCER, sources, CLOCK, SPACE, ORDER, tuple(bindings))
    files = dict(manifest=manifest, index=index, motion=motion, deform=deform, out=out,
                 player=lambda k, name: player[k, name])
    return ref, evidence, files, snapshots


def gaps():
    """Two radius-2 spheres. Translating all points linearly gives this exact gap."""
    return tuple(dist((0, 0, 0), (-4 + 8 * u, 3, 0)) - 4 for u in (0, .5, 1))


def published_sources(folder):
    """Read merge metadata and the unchanged geometry helper. No solver import."""
    contact = (folder / "triceps_contact.py").read_bytes()
    pair = (folder / "pair_contact.py").read_bytes()
    require(sha(contact) == "9ac1fc0864e1f97ce3bece2ac43a557258a1e6f38b0ebcefc63d28f63b144648"
            and sha(pair) == "f9566f7ec057c13233fc66d904b29e0493342c1f84047681cf717a2399f75949",
            "producer-code")
    tree = ast.parse(contact)
    names = next(node for node in tree.body if isinstance(node, ast.Assign)
                 and isinstance(node.targets[0], ast.Name) and node.targets[0].id == "NAMES")
    require(ast.literal_eval(names.value) == ORDER, "producer-order")
    # Read the final merge serializer structurally, without executing merge or run_key.
    merge = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "merge")
    serializer, = [call for call in ast.walk(merge) if isinstance(call, ast.Call)
                   and ast.unparse(call.func) == "json.dumps"]
    fields = {kw.arg: kw.value for kw in serializer.args[0].keywords}
    require(set(fields) == {"schema", "order", "assumptions", "rows"}
            and ast.literal_eval(fields["schema"]) == SCHEMA
            and ast.unparse(fields["order"]) == "list(NAMES)"
            and {kw.arg for kw in fields["rows"].elt.keywords} ==
            {"t", "gastroc_med_vertices", "gastroc_lat_vertices"}, "merge-schema")
    assumptions = ast.get_docstring(tree, clean=False).split("Rules (explicit assumptions):")[1]
    assumptions = assumptions.split("Usage:")[0].strip()
    require(sha(assumptions.encode()) == pins.ASSUMPTIONS, "producer-assumptions")
    definitions = {"__name__": "pinned_pair"}
    exec(compile(pair, "pair_contact.py", "exec"), definitions)
    return assumptions, definitions["skin"]


def compare_skins(snapshots, skin):
    import numpy as np

    model, _, _, deform = synthetic_inputs()
    layer = model["layer"]
    max_legacy = max_cap = 0.
    totals = []
    for k, row in enumerate(json.loads(deform)["rows"]):
        m = np.array(model["frames"][k]["matrices"][0]).reshape(4, 4, order="F")
        for name in ORDER:
            belly = row["bellies"][name]
            raw = skin(layer, name, belly["points"], belly["radii"], m)
            snap = snapshots[k][name]
            n, ix = topology(len(belly["points"]))
            require(tuple(snap["indices"]) == ix == tuple(raw["F"].ravel().tolist()), "probe-faces")
            c = np.array(snap["xyz"]).reshape(n, 3)
            legacy = np.array(snap["legacy"]).reshape(n, 3)
            # Removing withJunction alone changes these exact JS slots (no tolerance).
            changed = np.flatnonzero(np.any(c != legacy, axis=1))
            require(np.array_equal(changed, np.arange(n - 257, n)), "probe-junction")
            totals.append(len(changed))
            max_legacy = max(max_legacy, float(np.linalg.norm(legacy - raw["V"], axis=1).max()))
            # Compare the same binary32 representation at the junction.
            delta = np.linalg.norm(c[changed] - raw["V"][changed].astype("<f4"), axis=1)
            require(np.isfinite(delta).all() and (delta > 0).all(), "probe-positions")
            max_cap = max(max_cap, float(delta.max()))
    print(f"skin vs C on {len(totals)} synthetic meshes, {n} vertices, {len(ix)//3} "
          f"triangles each, all indices identical, {min(totals)} changed JS slots each")
    print(f"Maximum synthetic distances from skin, legacy {max_legacy:.7g} m, "
          f"C junction {max_cap:.7g} m")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--producer", type=Path, help="exact muscle-display source directory")
    args = parser.parse_args()
    assumptions, skin = published_sources(args.producer) if args.producer else ("synthetic", None)
    reference, proof, files, snapshots = fixture(assumptions)
    count = check_keys(reference, proof, **files)
    print(f"Synthetic binding accepted for {count} keys only")
    require(gaps() == (1., -1., 1.), "counterexample")
    print("Synthetic sphere gaps at fractions 0, 0.5, 1", gaps())
    if skin is not None:
        compare_skins(snapshots, skin)
