"""Opt-in check before using mtu.shared_edge_lengths(R, pose)[edge_id]["members"].

    import mtu
    from shared_topology import validate_shared_topology

    R = mtu.load_registry(source)
    validate_shared_topology(R)  # raises mtu.RegistryError on refusal
    mtu.validate(R, bodies)

Use the same unchanged registry for the consumer. Only consecutive point IDs
can prove a straight shared edge. A wrap elsewhere is allowed. Across those
endpoints it is ambiguous even when disengaged in a particular pose. Refuse
aliases and undeclared overlap instead of inferring sharing from coordinates.
This checks neither world geometry nor anatomical direction, wrap engagement,
junction constraints, tension or load sharing. Preserve each full muscle path.
"""
import math

from mtu import RegistryError


def _id(value):
    return isinstance(value, str) and bool(value.strip())


def _finite_number(value):
    # JSON booleans compare equal to 0/1 in Python.
    return type(value) is int or (type(value) is float and math.isfinite(value))


def _unique(values, table, label):
    if not isinstance(values, list):
        raise RegistryError(f"{label}: expected a list of IDs")
    seen = set()
    for value in values:
        if not _id(value) or value not in table:
            raise RegistryError(f"{label}: unknown ID {value!r}")
        if value in seen:
            raise RegistryError(f"{label}: duplicate ID {value!r}")
        seen.add(value)
    return seen


def _declaration(edge, label, points, muscles):
    if not isinstance(edge, dict) or edge.get("wrap") is not None or "direction" in edge:
        raise RegistryError(f"{label}: only a straight edge directed by path order is supported")
    path = edge.get("path")
    if not isinstance(path, list) or len(path) != 2:
        raise RegistryError(f"{label}: expected two points, no wraps or via points")
    _unique(path, points, f"{label} endpoints")
    members = _unique(edge.get("members"), muscles, f"{label} members")
    if not members:
        raise RegistryError(f"{label}: empty membership")
    return path, members


def _check_endpoint_aliases(points, used, endpoints):
    """Two active IDs at the exact same body-local anchor cannot prove identity."""
    seen = {}
    for pid in sorted(used):
        body, xyz = points[pid].get("body"), points[pid].get("xyz")
        if (not _id(body) or not isinstance(xyz, list) or len(xyz) != 3
                or not all(map(_finite_number, xyz))):
            raise RegistryError(f"{pid}: invalid body-local point identity")
        other = seen.setdefault((body, *xyz), pid)
        if other != pid and (pid in endpoints or other in endpoints):
            raise RegistryError(f"ambiguous shared endpoint IDs {other!r} and {pid!r}")


def _segments(mid, muscle, points, wraps):
    """Keep the point-wrap-point primitive intact even if it might disengage."""
    path = muscle.get("path")
    if not isinstance(path, list) or len(path) < 2:
        raise RegistryError(f"{mid}: expected a path between points")
    if muscle.get("wrap") is not None:
        raise RegistryError(f"{mid}: unsupported wrap outside path")
    start = via = None
    for i, item in enumerate(path):
        if isinstance(item, dict):
            wid = item.get("wrap")
            if (start is None or via is not None or i == len(path) - 1
                    or set(item) != {"wrap"} or not _id(wid) or wid not in wraps
                    or wraps[wid].get("type") not in ("sphere", "cylinder")):
                raise RegistryError(f"{mid} path[{i}]: invalid or unsupported wrap {item!r}")
            wrap = wraps[wid]
            side = wrap.get("side")
            if "side" in wrap and (wrap["type"] != "cylinder" or not _finite_number(side)
                                   or side not in (-1, 1)):
                raise RegistryError(f"{mid} path[{i}]: invalid wrap direction on {wid!r}")
            via = wid
            continue
        if not _id(item) or item not in points:
            raise RegistryError(f"{mid} path[{i}]: unknown point {item!r}")
        if start == item:
            raise RegistryError(f"{mid} path[{i}]: self-loop at {item!r}")
        if start is not None:
            yield start, item, via
        start, via = item, None


def validate_shared_topology(registry):
    """Return True for exact, forward, once-only membership in a loaded registry."""
    for name in ("points", "wraps", "muscles", "shared"):
        table = registry.get(name) if isinstance(registry, dict) else None
        if not isinstance(table, dict) or any(
                not _id(k) or not isinstance(v, dict) for k, v in table.items()):
            raise RegistryError(f"invalid or missing {name} table in loaded registry")
    points, muscles = registry["points"], registry["muscles"]
    shared = registry["shared"]
    if not shared:
        raise RegistryError("no declared shared edge to verify")

    # Key by unordered endpoints to catch aliases and reverse traversals, then
    # check direction separately. Distinct edges can meet at a point.
    by_pair = {}
    declared = {}
    for eid, edge in shared.items():
        path, members = _declaration(edge, eid, points, muscles)
        pair = frozenset(path)
        if pair in by_pair:
            raise RegistryError(f"{eid}: duplicate physical edge of {by_pair[pair]}")
        by_pair[pair] = eid
        declared[eid] = members

    actual = {eid: set() for eid in shared}
    unclaimed = {}
    used = set()
    for mid, muscle in muscles.items():
        found = set()
        for a, b, via in _segments(mid, muscle, points, registry["wraps"]):
            used.update((a, b))
            pair = frozenset((a, b))
            eid = by_pair.get(pair)
            if eid is None:
                # The same endpoints in two routes need a decision even if a
                # wrap makes their physical equivalence impossible to infer.
                other = unclaimed.setdefault(pair, mid)
                if other != mid:
                    raise RegistryError(f"ambiguous undeclared pair {a} / {b} in {other} and {mid}")
                continue
            if via is not None:
                raise RegistryError(f"{eid} in {mid}: intervening wrap {via!r}")
            if eid in found:
                raise RegistryError(f"{eid} in {mid}: repeated traversal {a} -> {b}")
            if [a, b] != shared[eid]["path"]:
                raise RegistryError(f"{eid} in {mid}: reverse traversal {a} -> {b}")
            found.add(eid)
            actual[eid].add(mid)
        if "shared_edges" in muscle:
            ids = _unique(muscle["shared_edges"], shared, f"{mid} shared_edges")
            if ids != found:
                raise RegistryError(f"{mid}: shared_edges disagrees with path")

    _check_endpoint_aliases(points, used, set().union(*by_pair))
    for eid, members in declared.items():
        if members != actual[eid]:
            raise RegistryError(f"{eid}: omitted {sorted(actual[eid] - members)}, "
                                f"unrelated {sorted(members - actual[eid])}")

    # load_registry preserves the MUSCLE-01A record alongside its normalized copy.
    if "achilles" in registry:
        legacy = _declaration(registry["achilles"], "legacy achilles", points, muscles)
        if "achilles" not in shared or legacy != (shared["achilles"]["path"], declared["achilles"]):
            raise RegistryError("legacy achilles conflicts with shared declaration")
    return True
