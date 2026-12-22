"""Private pipe to the 377c70cc adapter. No direct output, target, mesh or pose-track input."""
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

import numpy as np

HERE = Path(__file__).resolve().parent
WITNESS = HERE.parent / "engine-01-a-c05-witness"
ADAPTER = "377c70cc30674462ba9a07e7dde789a199118b0d"
FILES = {
    "hip_factors.py": "bfa2bb3454845e83b15eb32e1e6fa7cf1a756aa50ccdffd39c99590425af6eca",
    "hip_source.py": "cd57eb0897559d75d64610fb2269d23b398ccff5f61da343cb1922898a7caa20",
    "synthetic_hip.py": "373d2155e5577cbeb8f75b8ea0e6df24f4d60752bf913f7a29cbb9b99ea782dd",
}
RIG = {
    "topology.json": "fd72d8de483a798181c00e4da681d823a98e3cdd14efb6ac3eb3113435590ee8",
    "sequences-head-neck.json": "69fdaf333a1a01039ac7e47d218f16c71ce4e344938309fce88a2f0ce5437b8c",
    "pelvis-block.json": "f0eea0cd41b0a661d833a865c3be07c4543e357c275d7c62d4a88e8403a0a72a",
}
FIELDS = "0add097311d036e8d9aec86ab71b3751bf322d04b35146beb6d51bae1a41abef"
CT = "99ac7d7d833c44c13928aac85d27ff9295f8c6a5bcc0a31202019290ab5d2cbc"


def adapter(directory, synthetic):
    # Read code from a local Git object or a designated copy of the same source.
    # Only the three pinned files may come from the designated directory.
    # The unchanged witness dependencies are resolved from this checkout.
    with TemporaryDirectory() as scratch:
        for name, pin in FILES.items():
            if name == "synthetic_hip.py" and not synthetic:
                continue
            if directory:
                path = Path(directory) / name
                if path.is_symlink() or not path.is_file() or path.stat().st_size > 50000:
                    raise ValueError("adapter-file")
                data = path.read_bytes()
            else:
                revision = f"{ADAPTER}:experiments/{WITNESS.name}/{name}"
                result = subprocess.run(["git", "--no-lazy-fetch", "--no-replace-objects",
                                         "cat-file", "blob", revision], cwd=HERE, capture_output=True,
                                        env={**os.environ, "GIT_TERMINAL_PROMPT": "0"}, stdin=subprocess.DEVNULL)
                if result.returncode:
                    raise ValueError("adapter-unavailable")
                data = result.stdout
            if sha256(data).hexdigest() != pin:
                raise ValueError("adapter-identity")
            (Path(scratch) / name).write_bytes(data)
        sys.path[:0] = [scratch, str(WITNESS)]
        try:
            import hip_factors as h
            example = None
            if synthetic:
                from synthetic_hip import example
            return h, example
        finally:
            del sys.path[:2]


def donor(h, center):
    data = []
    for filename, pin in RIG.items():
        raw = (HERE.parents[1] / "unified-rig" / filename).read_bytes()
        h.need(h.sha(raw) == pin, "donor-identity")
        data.append(h.binding.parse(raw))
    bodies, edges, _ = h.hip.d.native_frames(*data, "pronation")
    h.need(edges[-1] == ("hip_r", "pelvis", "femur_r"), "donor-edge")
    p, f = bodies["pelvis"], bodies["femur_r"]
    c = np.r_[center, 1.]
    return h.hip.RightHip(np.linalg.solve(p, c), np.linalg.solve(f, c), c, p, f, CT)


def record(ref):
    return dict(pelvisRest=ref.pelvis_to_donor.T.ravel().tolist(),
                femurRest=ref.femur_r_to_donor.T.ravel().tolist(),
                p=ref.pelvis_local[:3].tolist(), f=ref.femur_r_local[:3].tolist(),
                c=ref.baked_femur_local[:3].tolist(), ct=ref.source_sha256)


def world_fields(world, shift, centers):
    return dict(rotation=[r.T.ravel().tolist() for r in world.rotation],
                sideChange=shift.tolist(), centers=centers.tolist())


def prepare(h, example, mode, files):
    if mode in ("synthetic", "oracle"):
        factors, clock, driver, expected = example(h.HipDriver)
        if mode == "oracle":
            # Separate process, called only after the synthetic predictions.
            return dict(target=expected, knee=[k["Rf"] for k in factors["keys"]])
        world = h.restore(h.decode(factors), clock, driver.clock_sha256)
        return dict(**record(driver.ref), **world_fields(world, driver.offset_m, driver.right_m),
                    clock=clock, syntheticParent=[a.T.ravel().tolist() for a in driver.pelvis_world])

    if mode == "public":
        # Public literals, donor and times only. No B, no private factors, no solve.
        pins, e = h.binding.pins()
        _, clock = h._lp2(pins, e)
        h._centres(h.w.source(e, None, "lowerBlob"))
        ref = donor(h, h.hip.profile()["r"])
        h.need(pins["femur19Trace"]["donorOnly"]["fileSha256"] == CT, "ct-version")
        return dict(**record(ref), clock=clock)

    h.need(mode == "producer" and len(files) == 2, "mode")
    path, folder = map(Path, files)
    h.need(folder.is_dir() and not folder.is_symlink(), "source-dir")
    fields = sys.stdin.buffer.read(100001)
    h.need(h.sha(fields) == FIELDS, "profile-fields")
    src = h.binding.parse(fields)
    e = h.w.evidence()
    h.need(src["sequence"] == "pronation" and src["units"] == "m,deg,s" and
           src["layout"] == "column-major" and src["axes"] == e["axes"], "profile-frame")
    world = h.restore(h._read_factors(path), src["clock"], e["clockSha256"])
    ref = donor(h, src["socketM"])
    h.arithmetic(h.hip.mat(src["pelvisRest"]), ref.pelvis_to_donor, "pelvis-reference")
    # The pinned JSON also contains a comparator. _centres only parses the two
    # hip-centre fields, never bones_right, translations or a replay matrix.
    right, mid = h._centres(h.w.source(e, folder, "lowerBlob"))
    motion = [(np.asarray(row["midM"]), row["pitchDeg"]) for row in src["drive"]]
    h.need(np.array_equal(mid, np.stack([p for p, _ in motion])), "source-midpoint")
    reference = np.asarray(src["r5MidM"]), src["r5PitchDeg"]
    _, shift = h.hip.pelvis_transport(reference, motion, np.asarray(src["r5RightM"]), right)
    return dict(**record(ref), **world_fields(world, shift, right), clock=src["clock"])


def pipe(mode, directory, *files):
    try:
        h, example = adapter(directory, mode in ("synthetic", "oracle"))
        try:
            out = prepare(h, example, mode, files)
        except (h.w.Reject, h.binding.Reject) as error:
            raise SystemExit(str(error).lower()) from None
        return json.dumps(out, separators=(",", ":"), allow_nan=False).encode()
    except ValueError as error:
        raise SystemExit(str(error) if str(error).startswith("adapter-") else "source-format") from None
    except Exception:
        raise SystemExit("source-unavailable") from None
