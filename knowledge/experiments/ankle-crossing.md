# Four fixed ankle poses

At k=26° eight talus–fibula triangle pairs intersect (FCL and VTK); at 34.50° talus–tibia clearance 0.003837 mm. Positive refined sampled minima missed crossing. c05 NO MATCH.

```json
{
  "date": "2026-12-11",
  "reviewer": "ANATOMY 2.0",
  "applicability": {
    "exercise": "experimental squat",
    "joint": "ankle",
    "side": "right",
    "coordinate_system": "right tibia frame; source +X anterior +Y superior +Z lateral",
    "units": "source m; output mm; k degrees"
  },
  "method": "See three commands in analysis/fixed_pose_roi.py docstring; primary report read, not rerun.",
  "related_ids": [],
  "supersedes": [],
  "id": "RELEASE-04-CROSSING",
  "path": "experiments/ankle-crossing.md",
  "subject": "Four fixed ankle poses",
  "precise_claim": "At k=26° eight talus–fibula triangle pairs intersect (FCL and VTK); at 34.50° talus–tibia clearance 0.003837 mm. Positive refined sampled minima missed crossing. c05 NO MATCH.",
  "evidence_type": "donor_measurement",
  "status": "verified_within_scope",
  "sources": [
    "https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7617542802",
    "https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7618456617",
    "https://github.com/AlexBorovinskiy/home-workouts/blob/dc17c84724bdbbced02a54368dce45168ce16aaa/experiments/ankle-recalibration/results/fixed_pose_roi.md"
  ],
  "sha": [
    "7432e475d4dba53a7f2bb3c6023918ee7d1251c6",
    "dc17c84724bdbbced02a54368dce45168ce16aaa"
  ],
  "author": "Nord / Codex",
  "limitations": "Spatial ROI not anatomical facet; segmentation uncertainty, depth and volume unresolved; not clinical validation."
}
```
