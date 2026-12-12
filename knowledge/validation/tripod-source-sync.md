# 333 mm source synchronization

QA reports 309 synchronized rows, negative control detected one time and depth mismatch; hold encoded at 2 s through 2.5 s, final 4.5 s. Archivist independently parsed pinned arrays and checked: {"legs":309,"upper":309,"timeMismatch":0,"depthMismatch":0,"nonIncreasing":0,"maxDrop":332.99209622889106,"hold":[[2,2.5]],"end":4.5}.

Filter upper rows by arms_forward_ramp; compare t and pelvis_drop_mm/drop_mm at 1e-10 s and 1e-8 mm, check increasing time and max drop. QA negative control, matrix closure and arm residual not rerun by Archivist. No mesh, grounding, ZIP or clinical acceptance.

```json
{
  "id": "KB-VAL-008",
  "path": "validation/tripod-source-sync.md",
  "subject": "333 mm source synchronization",
  "precise_claim": "QA reports 309 synchronized rows, negative control detected one time and depth mismatch; hold encoded at 2 s through 2.5 s, final 4.5 s. Archivist independently parsed pinned arrays and checked: {\"legs\":309,\"upper\":309,\"timeMismatch\":0,\"depthMismatch\":0,\"nonIncreasing\":0,\"maxDrop\":332.99209622889106,\"hold\":[[2,2.5]],\"end\":4.5}.",
  "evidence_type": "synthetic",
  "status": "verified_within_scope",
  "applicability": {
    "exercise": "squat",
    "joint": "whole-body source timing",
    "model_version": "c05 and/or 333 mm source trial (not integrated c06)",
    "side": "as reported",
    "coordinate_system": "world XZ for knee metrics",
    "units": "mm, deg, s"
  },
  "sources": [
    "https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7639770246",
    "https://github.com/AlexBorovinskiy/home-workouts/blob/30e58d4082af49b1647e159bde86184be10ba068/experiments/ankle-recalibration/results/squat_frames_tripod_sup.json",
    "https://github.com/AlexBorovinskiy/home-workouts/blob/30e58d4082af49b1647e159bde86184be10ba068/experiments/ankle-recalibration/results/trunk_arms_tripod_sup.json"
  ],
  "sha": [
    "30e58d4082af49b1647e159bde86184be10ba068",
    "32fddda70e3eb37564056fca8379eb5fd3e0b125",
    "362f5cd375460952475f4a1225886c747b26dcfc"
  ],
  "method": "Filter upper rows by arms_forward_ramp; compare t and pelvis_drop_mm/drop_mm at 1e-10 s and 1e-8 mm, check increasing time and max drop. QA negative control, matrix closure and arm residual not rerun by Archivist. No mesh, grounding, ZIP or clinical acceptance.",
  "limitations": "Filter upper rows by arms_forward_ramp; compare t and pelvis_drop_mm/drop_mm at 1e-10 s and 1e-8 mm, check increasing time and max drop. QA negative control, matrix closure and arm residual not rerun by Archivist. No mesh, grounding, ZIP or clinical acceptance.",
  "author": "QA",
  "reviewer": null,
  "date": "2026-12-12",
  "related_ids": [
    "KB-BIO-004"
  ],
  "supersedes": []
}
```
