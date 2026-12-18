"""Pinned 4c7bc2e run_key, with C buffers replacing build(). No CLI, skin or legacy OUT."""
from contextlib import contextmanager
import ctypes
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import ModuleType

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "muscle-04-c-export"))
import c_input as ci
from c_input import require, sha


EXPORT = "b588b8b6f11bd13617492c36e64f9f1268ab44eb"
PRODUCER = "4c7bc2e3e530809fcd3adef4ff16ff17e464c77f"
BLOBS = {
    "pair_contact.py": "85f28b1c6e3285a5d0bf056d6b8b6fd22870c10007df1e0a96a405b0bac2db3d",
    "triceps_contact.py": "4b3b5ca73ea0fe6bea8b71962d0798a2a80b1dc3e4194cc663b0f2d034bde06d",
    "winding.c": "53bd81f90ad792413d68a82ff93c46f90d6fa482ae0e75ea2ea48b6a878fbb1b",
}
SOL, GM, GL = ci.BELLIES
HEADS = (GM, GL)
STAGES = ("exact", "transition")


def read_method():
    """Only these three Git blobs can be executed. No checkout or network."""
    blobs = {}
    for filename, digest in BLOBS.items():
        spec = f"{PRODUCER}:experiments/muscle-display/{filename}"
        raw = subprocess.check_output(["git", "cat-file", "blob", spec], cwd=HERE)
        require(sha(raw) == digest, "method-digest")
        blobs[filename] = raw
    return blobs


def contact_mask(surface):
    # All ring slots except the shared terminal ring. No proximal or distal pole.
    return (surface.ids[:, 2] >= 0) & ~surface.cap & ~surface.fixed_rim


def from_c(surfaces, pose, unused):
    """Replacement for build(layer, f, d). Carry original IDs through run_key."""
    result = {}
    for name in ci.BELLIES:
        s = surfaces[name]
        require(s.sample_id == pose["id"] and s.mesh == name, "wrong-sample")
        require(s.binding(pose) == pose["binding_sha256"][name], "wrong-input")
        # In this specific revision R.max() only supplies cand_r, which inside()
        # does not use. Supply the actual C guide radii. Never reconstruct skin.
        result[name] = dict(V=s.V.astype("<f8"), F=s.F, C=s.C, count=s.count,
                            R=np.asarray(pose["profile"]["bellies"][name]["radii"]),
                            ids=s.ids, cap=s.cap, fixed_rim=s.fixed_rim, junction=s.junction,
                            allowed=contact_mask(s))
    return result


# A reviewable mask-only patch on a private in-memory copy of the exact source.
# The final substitution affects only the producer's limited diagnostic check_all.
# Full unmasked display checks are separate. No thresholds or iteration edits.
MASK_EDITS = (
    ("(fr.max(1) > n - SUB)", "S['cap'][S['F']].all(axis=1)"),
    ("tested = (ring >= 1) & (ring <= n - SUB)", "tested = S['allowed']"),
    ("(mring >= 1) & (mring <= M['count'] - SUB)", "M['allowed']"),
    ("free = tested & ~contact", "free = tested & ~contact & ~S['junction']"),
    ("tid = np.where((ring >= 1) & (ring <= n - SUB))[0]",
     "tid = np.where(Sk[a]['allowed'])[0]"),
)


def method_source(raw, stage):
    require(stage in STAGES and sha(raw) == BLOBS["triceps_contact.py"], "untrusted-method")
    if stage == "exact":
        return raw
    for original, updated in MASK_EDITS:
        require(raw.count(original.encode()) == 1, "mask-patch")
        raw = raw.replace(original.encode(), updated.encode())
    return raw


def _module(name, raw):
    module = ModuleType(name)
    module.__file__ = f"{PRODUCER}/{name}.py"
    exec(compile(raw, module.__file__, "exec"), module.__dict__)
    return module


@contextmanager
def method(stage):
    """Keep the upstream winding kernel in a fresh private directory, not /tmp's shared cache."""
    blobs = read_method()
    code = method_source(blobs["triceps_contact.py"], stage)
    previous = sys.modules.get("pair_contact")
    try:
        sys.modules["pair_contact"] = _module("pair_contact", blobs["pair_contact.py"])
        tc = _module("triceps_contact", code)
    finally:
        if previous is None:
            sys.modules.pop("pair_contact", None)
        else:
            sys.modules["pair_contact"] = previous
    require(tc.NAMES == ci.BELLIES and (tc.SIDES, tc.SUB) == (32, 9), "method-contract")
    require(ctypes.sizeof(ctypes.c_long) == 8, "kernel-abi")
    tc.build = from_c
    with TemporaryDirectory() as tmp:
        src, lib = Path(tmp) / "winding.c", Path(tmp) / "winding.so"
        src.write_bytes(blobs["winding.c"])
        subprocess.run(["gcc", "-O3", "-march=native", "-shared", "-fPIC",
                        "-o", str(lib), str(src), "-lm"], check=True)
        tc._LIB = ctypes.CDLL(str(lib))
        tc._LIB.winding.restype = None
        yield tc


def check_masks(tc, surfaces, pose, stage):
    """Check actual producer labels against the exported partition prior to running."""
    for name, state in from_c(surfaces, pose, None).items():
        s = surfaces[name]
        ring, angle, centres, excluded = tc.labels(state)
        require(np.array_equal(ring, s.ids[:, 1])
                and np.array_equal(angle[1:-1], s.ids[1:-1, 2]), "label-order")
        require(ci.identical(centres[1:-1], s.C[s.ids[1:-1, 1]]), "label-centres")
        base = (ring >= 1) & (ring <= s.count - tc.SUB)
        require(np.array_equal(base, state["allowed"] & ~s.junction), "radial-mask")
        require(np.count_nonzero(state["allowed"] & s.junction) == 7 * tc.SIDES,
                "transition-size")
        blocked = s.junction[s.F].any(1) if stage == "exact" else s.cap[s.F].all(1)
        require(np.array_equal(excluded, blocked | (s.F == 0).any(1)), "master-mask")
