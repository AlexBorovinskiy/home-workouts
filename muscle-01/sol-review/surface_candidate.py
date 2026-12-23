"""Local diagnostic import of ONE SOL boundary point. No write, projection or binding."""
import argparse
from pathlib import Path
import sys

from geometry import require, sha
from independent import Independent
from masks import read_source
from review import LIMIT, decode_json, fields, pack


def inspect_point(session, component, raw, *, draft=None, confirmed_sha256=None):
    """Use an Independent session opened from masks.read_source, never an input mesh."""
    item = decode_json(raw)
    require(type(item) is dict and type(item.get("landmark")) is dict and
            item.get("provenance") != "free", "FREE_POINT")
    fields(item, ("side", "provenance", "policy", "landmark"), "surface candidate")
    require(item["side"] == session.meta["side"] == "R", "side")
    require(component in session.search, "unknown component")
    part = session.search[component]
    bone = part["bone"]
    mark = item["landmark"]
    require({"face", "weights"} <= mark.keys(), "FREE_POINT")
    # Same import as SOL-independent/1: identity, original rows, local metres,
    # barycentric closure, membership, role and uncertainty method.
    session.check_points(bone, [mark])
    require(mark["component"] == component, "selected component")
    require(mark["role"] == "boundary", "boundary only")
    require(mark["uncertaintyM"] is not None, "unknown uncertainty")

    if item["provenance"] == "computed-preview":
        require(item["policy"] == "project-within-component", "preview policy")
        require(draft is None and confirmed_sha256 is None, "preview cannot be confirmed")
        kind = "PREVIEW_ONLY"
    else:
        require(item["provenance"] == "reviewer-" + session.meta["reviewer"] and
                item["policy"] == "manual-pick", "manual provenance / policy")
        # A caller must supply the reviewer's separate confirmation of these exact
        # bytes. A self-declared flag, reviewer letter or draft alone is insufficient.
        require(draft is not None and confirmed_sha256 == sha(raw), "confirmation required")
        doc = decode_json(session.validate(decode_json(draft)))
        require(any(pack(m) == pack(mark) for m in doc["landmarks"][bone]),
                "point absent from reviewer draft")
        kind = "HUMAN_ATTESTED"

    return dict(kind=kind, candidate="UNKNOWN", registration=None, binding=False,
                force=False, release=False)


def read_local(path):
    with path.open("rb") as stream:
        return stream.read(LIMIT + 1)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    p.add_argument("--soleus-html", required=True, type=Path)
    p.add_argument("--reviewer", required=True, choices=("A", "B"))
    p.add_argument("--component", required=True, help="independently selected search component")
    p.add_argument("--point", required=True, type=Path)
    p.add_argument("--draft", type=Path, help="manual only: original SOL-independent/1 draft")
    p.add_argument("--confirmed-sha256", help="manual only: externally attested point file digest")
    a = p.parse_args(argv)
    review = Independent(read_source(a.soleus_html), a.reviewer)
    result = inspect_point(review, a.component, read_local(a.point),
                           draft=read_local(a.draft) if a.draft else None,
                           confirmed_sha256=a.confirmed_sha256)
    print(pack(result).decode(), end="")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, OverflowError, RecursionError) as error:
        reason = "FREE_POINT" if str(error) == "FREE_POINT" else "INVALID_INPUT"
        sys.exit("SOL " + reason + " refused. No binding. UNKNOWN.")
