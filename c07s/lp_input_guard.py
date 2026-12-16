"""Verify one explicit c07s input set. CLI output is metadata only."""
import argparse
from dataclasses import dataclass, field
import json
from pathlib import Path
import subprocess

if __package__:
    from . import lp2_preflight as pf
else:
    import lp2_preflight as pf

VARIANTS = ("baseline", "lp2")
MANIFEST = "4e9c2f235b75bb4734801c62dca6fcb19c9bb161"
PREFLIGHT = "adeb2c970f52b3896fd4a04aa8fd2f3d4bb2a1f2"
HELPER = "3ca25b74f610536a0caf952a5d870987965b494f"


def _profile(variant):
    pf.check(variant in VARIANTS, "choose baseline or lp2 explicitly")
    pinned = pf.blob(PREFLIGHT, "c07s/lp2_preflight.py", HELPER)
    pf.check(Path(pf.__file__).read_bytes() == pinned, "preflight helper differs from pin")
    manifest = json.loads(pf.blob(pf.BASE, "c07s/manifest.json", MANIFEST))
    pf.check(manifest["source"] == pf.SOURCE, "unexpected c07s source")

    def original(name):
        return dict(commit=pf.SOURCE, path=pf.PREFIX + name + "_glideBs3.json",
                    blob=manifest["blobs"][name])

    lp = original("lumbopelvic") if variant == "baseline" else dict(
        commit=pf.CANDIDATE, path=pf.PREFIX + "lumbopelvic_glideBs3_lp2.json", blob=pf.LP2)
    return dict(schema="c07s.lp-inputs/1", variant=variant,
                contract=dict(commit=pf.BASE, path="c07s/manifest.json", blob=MANIFEST),
                lower=original("squat_frames"), ramp=original("trunk_arms"), lp=lp,
                schedule=manifest["arm"], lp_rows=manifest["lumbar"])


def unique_keys(pairs):
    obj = dict(pairs)
    pf.check(len(obj) == len(pairs), "duplicate provenance key")
    return obj


@dataclass(frozen=True, slots=True)
class VerifiedInputs:
    provenance: str
    _lower: bytes = field(repr=False)
    _ramp: bytes = field(repr=False)
    _lp: bytes = field(repr=False)

    def tables(self):
        """Decode fresh objects from the verified bytes. No second Git or file lookup."""
        meta = json.loads(self.provenance)
        lower, arms, lp = map(json.loads, (self._lower, self._ramp, self._lp))
        ramp = [row for row in arms["rows"] if row["schedule"] == meta["schedule"]]
        return lower, ramp, lp["rows"][meta["lp_rows"]], lp["params"]["geometry"]


def select(variant, expected_lp_blob, *, provenance=None):
    """Resolve a named profile. A prior receipt constrains it and cannot supply overrides."""
    meta = _profile(variant)
    pf.check(expected_lp_blob == meta["lp"]["blob"], "wrong expected LP blob for " + variant)
    if provenance is not None:
        prior = json.loads(provenance, object_pairs_hook=unique_keys)
        pf.check(isinstance(prior, dict) and prior.keys() == meta.keys(), "provenance schema")
        for key, value in meta.items():
            pf.check(prior[key] == value, "provenance mismatch: " + key)

    def read(role):
        spec = meta[role]
        try:
            return pf.blob(spec["commit"], spec["path"], spec["blob"])
        except (ValueError, subprocess.CalledProcessError) as exc:
            raise ValueError("cannot verify Git blob for " + role) from exc

    receipt = json.dumps(meta, sort_keys=True, separators=(",", ":"))
    result = VerifiedInputs(receipt, read("lower"), read("ramp"), read("lp"))
    lower, ramp, rows, _ = result.tables()
    pf.validate(lower["frames"], ramp, rows)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("variant", choices=VARIANTS)
    parser.add_argument("expected_lp_blob", help="full Git blob SHA-1 of the chosen LP")
    parser.add_argument("--verify", type=Path, action="append", default=[],
                        help="also require an exact prior provenance JSON")
    parser.add_argument("--out", type=Path, action="append", default=[],
                        help="create a new metadata file instead of stdout")
    args = parser.parse_args()
    if len(args.verify) > 1 or len(args.out) > 1:
        parser.error("supply each file option at most once")
    try:
        prior = args.verify[0].read_text(encoding="utf-8") if args.verify else None
        result = select(args.variant, args.expected_lp_blob, provenance=prior)
        if not args.out:
            print(result.provenance)
        else:
            with args.out[0].open("x", encoding="utf-8") as f:
                print(result.provenance, file=f)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
