"""Read-only MUSCLE-04 contact v1 key contract. No solver or player writes."""
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from functools import lru_cache
from hashlib import sha256
import json
import math
import re
from struct import pack


PRODUCER = "2bbca6be3d740c04a33512b8cbd3b0d0ae7b7863"
SCHEMA = "muscle-04/triceps-contact-display-v1"
DEFORM = "muscle-04/triceps-display-deform-v1"
ORDER = ("soleus", "gastroc_med", "gastroc_lat")
MEMBERS = ("gastroc_med", "gastroc_lat", "soleus")  # C profile order
SIDES, SUB = 32, 9
AXES = "symmetric world (data_sym): metres, +X anterior, +Y up, +Z right, pelvic plane z=0"
LAYOUT = ("4x4 local->world, column-major; right: donor-reference local buffers; "
          "left: buffers S*p (S=diag(1,1,-1), reversed winding), matrix S*M*S")
SPACE = ("R", "world", "m", "s", AXES, LAYOUT)
Clock = tuple[tuple[float, float | None], ...]


class Blocked(ValueError):
    """A rejection code without input values or private excerpts."""


def require(ok, code):
    if not ok:
        raise Blocked(code)


def sha(raw):
    return sha256(raw).hexdigest()


def number(x):
    return type(x) in (int, float) and math.isfinite(x)


def decode(raw):
    """Reject duplicate names, invalid UTF-8 and nonfinite JSON numbers."""
    def unique(pairs):
        result = {}
        for k, v in pairs:
            require(k not in result, "duplicate-field")
            result[k] = v
        return result

    def finite(token):
        x = float(token)
        require(math.isfinite(x), "nonfinite")
        # v1 uses Python's round-trippable spelling. A noncanonical spelling
        # must not smuggle a different time through binary64 rounding.
        if token != repr(x):
            require(Decimal(token) == Decimal(repr(x)), "lossy-number")
        return x

    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=unique,
                          parse_constant=finite, parse_float=finite)
    except Blocked:
        raise
    except (ValueError, RecursionError, OverflowError, InvalidOperation):
        raise Blocked("json") from None


@dataclass(frozen=True)
class Sources:
    """Same roles and byte encodings only. index is the input A/B page."""
    index: str
    model: str
    motion: str
    deform: str


@dataclass(frozen=True)
class Reference:
    """Trusted player side. For the actual delivery construct only via pinned_c()."""
    sources: Sources
    clock: Clock
    guides: tuple[int, int, int]  # in ORDER
    assumptions_sha: str


@dataclass(frozen=True)
class Surface:
    xyz: Sequence[Sequence[float]]
    indices: Sequence[int]  # flat, ordered triangles


@dataclass(frozen=True)
class Binding:
    topology: str
    original: str
    correspondence: str


@dataclass(frozen=True)
class Evidence:
    """Trusted producer capture required by this proposed contract.

    This local evidence is separate from v1. The MANIFEST.txt format is unknown.
    Never construct it from the submitted OUT or trust a self-issued digest.
    """
    manifest_sha: str
    out_sha: str
    producer: str
    sources: Sources
    clock: Clock
    space: tuple[str, ...]
    order: tuple[str, ...]
    bindings: tuple[tuple[Binding, Binding, Binding], ...]  # key then ORDER


def model_bytes(html):
    matches = re.findall(
        rb'<script type="application/json" id="model" data-sha256="([a-f0-9]{64})">(.*?)</script>',
        html, re.S)
    require(len(matches) == 1, "model-script")
    declared, model = matches[0]
    require(declared == sha(model).encode(), "model-digest")
    return model


def check_clock(clock):
    require(type(clock) is tuple and len(clock) >= 2, "clock-length")
    previous = None
    for t, hold in clock:
        require(number(t) and (previous is None or previous < t), "clock-time")
        require(hold is None or (number(hold) and t < hold), "clock-hold")
        previous = t if hold is None else hold
    require(clock[-1][1] is None, "clock-end")


def key_or_hold(clock: Clock, time: float) -> int:
    """Read-only scheduling contract. Never interpolate or choose a nearby key."""
    check_clock(clock)
    require(number(time) and clock[0][0] <= time <= clock[-1][0], "sample-time")
    for key, (t, hold) in enumerate(clock):
        if time == t or (hold is not None and t < time <= hold):
            return key
    raise Blocked("off-key")


def check_sources(ref, index, motion, deform):
    require(sha(index) == ref.sources.index, "source-index")
    require(sha(model_bytes(index)) == ref.sources.model, "source-model")
    require(sha(motion) == ref.sources.motion, "source-motion")
    require(sha(deform) == ref.sources.deform, "source-deform")
    document = decode(motion)
    schema = document["schema"]
    require(schema["frame"] == AXES and schema["matrices"] == LAYOUT
            and schema["time"].startswith("seconds"), "motion-frame")
    clock = tuple((f["t"], f.get("hold_until")) for f in document["frames"])
    check_clock(clock)
    require(clock == ref.clock, "motion-clock")
    data = decode(deform)
    require(data["schema"] == DEFORM and len(data["rows"]) == len(clock), "deform-keys")
    for row, (t, _) in zip(data["rows"], clock, strict=True):
        require(number(row["t"]) and row["t"] == t, "deform-time")
        bellies = row["bellies"]
        require(tuple(bellies) == MEMBERS, "deform-members")
        for name, n in zip(ORDER, ref.guides, strict=True):
            require(len(bellies[name]["points"]) == len(bellies[name]["radii"]) == n,
                    "deform-guides")


@lru_cache(maxsize=8)
def topology(guides):
    """Exact order and winding of makeLegacySkin, retained by withJunction."""
    require(type(guides) is int and guides >= 3, "guides")
    count = SUB * (guides - 1)
    tip = 1 + (count - 1) * SIDES
    indices = []
    for ring in range(1, count):
        start = 1 + (ring - 1) * SIDES
        for j in range(SIDES):
            a, b = start + j, start + (j + 1) % SIDES
            if ring == 1:
                indices.extend((0, b, a))
            if ring == count - 1:
                indices.extend((a, b, tip))
            else:
                indices.extend((a, b, a + SIDES, a + SIDES, b, b + SIDES))
    return tip + 1, tuple(indices)


def point(p):
    require(type(p) in (tuple, list) and len(p) == 3 and all(map(number, p)), "xyz")
    try:
        return pack("<3f", *p)
    except (OverflowError, ValueError):
        raise Blocked("float32") from None


def bind(key, name, before: Surface, ids, after=None):
    """Bind material IDs retained across correction to both sets of positions.

    Producer side uses IDs carried from before correction and the pre-serialization
    result. Consumer side uses the player's slot numbers and unmodified OUT order.
    SOL, the fixed master, has no OUT array.
    """
    n = len(before.xyz)
    require(len(ids) == n and ((name == ORDER[0] and after is None)
            or (name in ORDER[1:] and after is not None and len(after) == n)), "vertex-count")
    ix = before.indices
    require(len(ix) % 3 == 0 and all(type(i) is int and 0 <= i < n for i in ix), "indices")
    prefix = b"m04-v1\0" + name.encode("ascii") + pack("<II", key, n)
    faces = sha(prefix + pack(f"<{len(ix)}I", *ix))
    original = sha256(prefix + b"base")
    paired = sha256(prefix + b"paired")
    for slot, (label, p) in enumerate(zip(ids, before.xyz, strict=True)):
        require(type(label) is int and label == slot, "material-id")
        base = pack("<I", label) + point(p)
        original.update(base)
        paired.update(base)
        if after is not None:
            q = after[slot]
            point(q)  # also require representability in the player's Float32 buffer
            paired.update(pack("<3d", *q))
    return Binding(faces, original.hexdigest(), paired.hexdigest())


def check_keys(ref: Reference, evidence: Evidence | None = None, *,
               manifest: bytes | None = None, index: bytes, motion: bytes, deform: bytes, out: bytes,
               player: Callable[[int, str], Surface]) -> int:
    """Return only the number of compatible keys, or raise Blocked. No partial result.

    player is a trusted, read-only snapshot provider for uncorrected C.
    The reference and producer evidence have separate trust roots.
    """
    try:
        require(type(manifest) is bytes and manifest.strip(), "manifest-missing")
        require(type(evidence) is Evidence, "no-independent-evidence")
        require(sha(manifest) == evidence.manifest_sha, "manifest-digest")
        require(evidence.producer == PRODUCER, "producer")
        require(evidence.sources == ref.sources, "source-identity")
        require(evidence.space == SPACE, "space")
        require(evidence.order == ORDER, "master-order")
        require(callable(player), "no-player-capture")
        check_clock(ref.clock)
        check_clock(evidence.clock)
        require(evidence.clock == ref.clock, "clock")
        require(len(evidence.bindings) == len(ref.clock), "binding-count")
        check_sources(ref, index, motion, deform)
        require(sha(out) == evidence.out_sha, "out-digest")
        data = decode(out)
        require(type(data) is dict and set(data) == {"schema", "order", "assumptions", "rows"}
                and data["schema"] == SCHEMA, "schema")
        require(data["order"] == list(ORDER), "order")
        require(type(data["assumptions"]) is str and
                sha(data["assumptions"].encode()) == ref.assumptions_sha, "assumptions")
        rows = data["rows"]
        require(type(rows) is list and len(rows) == len(ref.clock), "key-count")
        fields = {"t", "gastroc_med_vertices", "gastroc_lat_vertices"}
        for key, (row, (t, _), proofs) in enumerate(zip(rows, ref.clock, evidence.bindings, strict=True)):
            require(type(row) is dict and set(row) == fields, "row-fields")
            require(number(row["t"]) and row["t"] == t, "key-time")
            require(len(proofs) == len(ORDER), "binding-members")
            for name, guides, proof in zip(ORDER, ref.guides, proofs, strict=True):
                require(type(proof) is Binding, "binding-missing")
                original = player(key, name)
                n, ix = topology(guides)
                require(len(original.xyz) == n, "player-count")
                require(tuple(original.indices) == ix, "player-topology")
                final = None if name == ORDER[0] else row[name + "_vertices"]
                require(name == ORDER[0] or type(final) is list, "vertex-array")
                actual = bind(key, name, original, range(n), final)
                require(actual.topology == proof.topology, "topology")
                require(actual.original == proof.original, "original-vertices")
                if final is not None:
                    # Neither the tested nor free mask in resolve includes the two
                    # poles. Do not extend this invariant to nonterminal rings.
                    require(all(point(final[i]) == point(original.xyz[i]) for i in (0, -1)),
                            "fixed-poles")
                require(actual.correspondence == proof.correspondence, "vertex-binding")
        return len(rows)
    except Blocked:
        raise
    except (KeyError, AttributeError, IndexError, TypeError, ValueError, OverflowError,
            RecursionError, OSError):
        raise Blocked("invalid-input") from None
