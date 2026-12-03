"""Record immutable geometry inputs and prepare the small review files."""

import argparse
import hashlib
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--source", required=True)
    parser.add_argument("--geometry-run", required=True)
    parser.add_argument("--presentation-source", required=True)
    parser.add_argument("--presentation-run", required=True)
    parser.add_argument("--fhs-archive", type=Path)
    args = parser.parse_args()
    folder = args.directory
    payload = (folder / "soft-contact-stance.json").read_bytes()
    report = json.loads(payload)
    report_sha = hashlib.sha256(payload).hexdigest()
    source = {
        "repository": "AlexBorovinskiy/home-workouts",
        "sourceCommit": args.source,
        "workflowRun": args.geometry_run,
        "presentationSourceCommit": args.presentation_source,
        "presentationWorkflowRun": args.presentation_run,
        "reportSha256": report_sha,
        "controls": report["controls"],
    }
    if args.fhs_archive:
        with args.fhs_archive.open("rb") as stream:
            source["fhsArchiveSha256"] = hashlib.file_digest(stream, "sha256").hexdigest()
    fit = report["fit"]
    motion = fit.get("motion", {})
    trials = fit["trials"]
    chosen = fit["comparison"]
    summary = {
        "status": fit["status"],
        "registeredPatches": len(report["regions"]),
        "replayedPoses": [row["id"] for row in report["replay"]],
        "trials": {
            name: {
                "checked": sum(trial["calibrationModel"] == name for trial in trials),
                "passed": sum(trial["calibrationModel"] == name and trial["passed"] for trial in trials),
            }
            for name in sorted({trial["calibrationModel"] for trial in trials})
        },
        "selected": fit["selected"],
        "morphology": chosen.get("morphology", "nominal"),
        "motionComparisons": fit.get("motionComparisons", []),
        "comparison": {k: chosen["diagnostics"][k] for k in ("id", "support", "jointGates", "gates")},
        "motion": {k: motion[k] for k in ("status", "peakKneeDeg", "depthMm", "returnedToStanding", "returnMethod") if k in motion},
        "renderedViews": len(report["views"]),
    }
    if "reserveStudy" in fit:
        summary["reserveStudy"] = fit["reserveStudy"]
    regions = {
        "sourceCommit": args.source,
        "reportSha256": report_sha,
        "rigReference": report["rigReference"],
        "calibration": report["calibration"],
        "registration": report["registration"],
        "regions": report["regions"],
        "posedRegionMatrices": {
            pose["id"]: {"floorYM": pose["floorY"], "regionContactMatrices": pose["regionContactMatrices"]}
            for pose in [*report["replay"], chosen]
        },
    }
    for name, result in [("source", source), ("summary", summary), ("plantar-regions", regions)]:
        (folder / f"{name}.json").write_text(json.dumps(result, indent=2) + "\n")
    for view in report["views"]:
        image = (folder / view["file"]).read_bytes()
        if not image.startswith(b"\xff\xd8") or not image.endswith(b"\xff\xd9"):
            raise SystemExit(f"Invalid CT capture: {view['file']}")


if __name__ == "__main__":
    main()
