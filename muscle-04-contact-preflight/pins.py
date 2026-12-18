"""Offline inventory. Compare only like-for-like SHA-256 roles, never load OUT into C."""
import argparse
from hashlib import sha1
from io import BytesIO
import json
from pathlib import Path
import re
from zipfile import BadZipFile, ZipFile

from preflight import (AXES, DEFORM, LAYOUT, MEMBERS, ORDER, Blocked, Reference,
                       Sources, check_clock, check_keys, decode, key_or_hold, model_bytes,
                       require, sha)


# fabc8abd140aec7fc0086b4e71e38db05b26c540, #7844575284, #7844717286
C_ZIP = "7a68a329ecfe36fa97ba96e456d1bc366f0dd8c5a5954c5b49dfd9d4b687bc59"
AB_ZIP = "2a8ee833a9828f3ef9de6ed84ac560fc574e819322b21364d6f8f299942a8255"
MODEL = "ff5db41ccfd022e4c54a59953323a4eb36ebdb6942e94c1b7e00050473403ace"
KEYS = "58ba6a94a38e158ccd52b55cb9133e5cf49f4066fd13fc0410a6e83db40eb856"
MOTION = "98938fe52a460230e6f09ada831caff6b106e35df592afd58e2ec048948f7e5b"
BLOB = "32fddda70e3eb37564056fca8379eb5fd3e0b125"
CLOCK = "7fd870a38e36336b924d445d7b22dfb083bb0b120ca570035d5df48714baab6e"
THREE = "1e71e71b8384bdd161d29b0ccb2663b81535612d55df393ed01a344a8aa9218b"
GEOMETRY = "4f36468a58d3ed16d2e0c7380004e451246f2567dab2626f5dd03c835e999758"
DISPLAY = "b451b2fb9c7f630942b08f752484d0c79f47abc5d7884739348af6066114d40f"
ASSUMPTIONS = "fdbc8f179feacacc303bb3b32d38dc6267ec902aa31b7cae24d75f1ee0df0cbf"

# Input identities *as reported* in #7847821468. No access to transfer bytes implied.
REPORTED = Sources(
    index="5538a60e61781151c9947a947b038c22dc56c6bb8be08a804464d1f65eb8f2fe",
    model="1f108781fa07cd358af2c0d0aa64043ce198c498639f23cbd2cb88f88b1c6d9f",
    motion="98938fe52a460230e6f09ada831caff6b106e35df592afd58e2ec048948f7e5b",
    deform="9ac1737abbfe61d61761401602a8eee951612321e65a803b3acb2093d94bb4f5")


def pinned_clock(clock):
    check_clock(clock)
    require(len(clock) == 309 and clock[0][0] == 0 and clock[-1][0] == 4.5
            and [(i, t, h) for i, (t, h) in enumerate(clock) if h is not None]
            == [(154, 2, 2.5)], "c-clock")
    # Same compact encoding as muscle-03/build.py, independent of file SHA.
    require(sha(json.dumps(clock, separators=(",", ":")).encode()) == CLOCK, "c-timeline")


def pinned_motion(raw):
    require(sha(raw) == MOTION, "motion-sha256")
    require(sha1(b"blob %d\0" % len(raw) + raw).hexdigest() == BLOB, "motion-blob")
    doc = decode(raw)
    require(doc["schema"]["frame"] == AXES and doc["schema"]["matrices"] == LAYOUT
            and doc["schema"]["time"].startswith("seconds"), "motion-frame")
    frames = doc["frames"]
    clock = tuple((f["t"], f.get("hold_until")) for f in frames)
    pinned_clock(clock)
    return clock


def exercise_clock(clock):
    """Check sample selection in both directions, without evaluating any pose."""
    midpoints = [((t if h is None else h) + next_t) / 2
                 for (t, h), (next_t, _) in zip(clock, clock[1:])]
    for step in (1, -1):
        for i, (t, hold) in list(enumerate(clock))[::step]:
            require(key_or_hold(clock, t) == i, "key-selection")
            if hold is not None:
                require(key_or_hold(clock, (t + hold) / 2) == key_or_hold(clock, hold) == i,
                        "hold-selection")
        for t in midpoints[::step]:
            try:
                key_or_hold(clock, t)
            except Blocked as error:
                require(str(error) == "off-key", "midpoint-selection")
            else:
                raise Blocked("midpoint-accepted")


def pinned_c(raw):
    """Use only the immutable C delivery to establish a player reference.

    The ZIP is hashed before it is opened. No member is extracted or executed.
    """
    require(sha(raw) == C_ZIP, "c-zip")
    with ZipFile(BytesIO(raw)) as z:
        meta = decode(z.read("manifest.json"))
        members = meta["membersSHA256"]
        require(len(z.namelist()) == len(members) + 1
                and set(z.namelist()) == set(members) | {"manifest.json"}
                and all(sha(z.read(k)) == v for k, v in members.items()), "c-members")
        html = z.read("index.html")
    require(sha(html) == meta["htmlSha256"] and meta["ab"]["archiveSha256"] == AB_ZIP,
            "c-identity")
    three, model, shape, keys, display, _ = re.findall(rb"<script[^>]*>(.*?)</script>", html, re.S)
    require(model == model_bytes(html) and sha(model) == meta["modelJsonSha256"] == MODEL
            and sha(three) == meta["rendererSha256"] == THREE and sha(display) == DISPLAY
            and sha(shape) == meta["shapeSha256"] == GEOMETRY, "c-scripts")
    d = meta["display"]
    require(sha(keys) == d["keysSha256"] == KEYS and d["keySchema"] == DEFORM
            and d["rawFrames"]["sha256"] == MOTION and d["rawFrames"]["blob"] == BLOB,
            "c-display")
    doc = decode(model)
    layer = doc["layer"]
    require((meta["side"], meta["axes"], meta["layout"]) == ("R", AXES, LAYOUT)
            and doc["clock"] == "seconds" and layer["units"] == "m" and layer["side"] == "R"
            and doc["blob"] == BLOB and tuple(layer["shared"]["achilles"]["members"]) == MEMBERS,
            "c-frame")
    clock = tuple((f["t"], f["holdUntil"]) for f in doc["frames"])
    pinned_clock(clock)
    require(meta["clock"]["keysSha256"] == CLOCK, "c-manifest-clock")
    # package.py used A/B index.html as IN, not the resulting C HTML.
    sources = Sources(meta["ab"]["htmlSha256"], MODEL, MOTION, KEYS)
    guides = tuple(len(layer["profiles"][name]) for name in ORDER)
    return Reference(sources, clock, guides, ASSUMPTIONS)


def check_c(c_zip, evidence=None, *, motion, **inputs):
    """Private entry point with immutable C and motion pins, no override switches."""
    ref = pinned_c(c_zip)
    require(pinned_motion(motion) == ref.clock, "c-motion")
    return check_keys(ref, evidence, motion=motion, **inputs)


def reported_status(ref=None):
    expected = dict(index=ref.sources.index if ref else None, model=MODEL, motion=MOTION, deform=KEYS)
    result = {}
    for role, value in expected.items():
        result[role] = "UNKNOWN" if value is None else (
            "MATCH" if value == getattr(REPORTED, role) else "MISMATCH")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--c-zip", type=Path, help="optional exact private C archive")
    parser.add_argument("--motion", type=Path, help="optional original raw motion blob bytes")
    args = parser.parse_args()
    try:
        if args.motion:
            exercise_clock(pinned_motion(args.motion.read_bytes()))
            print("Raw motion verified, 309 keys, hold #154 [2, 2.5] s, end 4.5 s")
            print("Both directions, 618 key visits, 616 moving midpoints blocked")
        ref = pinned_c(args.c_zip.read_bytes()) if args.c_zip else None
        print("C verified from ZIP" if ref else "Using published C pins only")
        print("Compared with reported IN identities from #7847821468")
        for role, status in reported_status(ref).items():
            print(role, status)
        print("BLOCK — reported transfer has no verified C binding")
    except (Blocked, OSError, BadZipFile) as error:
        print("BLOCK", str(error) if isinstance(error, Blocked) else "input-unavailable")
    return 2  # Inventory can disprove, never approve compatibility.


if __name__ == "__main__":
    raise SystemExit(main())
