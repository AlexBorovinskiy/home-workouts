# Corrected c05 crossing report

Claude corrected deduplication to include fibula and talus relative to tibia, reduced determinant threshold to 1e-24 and exposed parallel_edge_pairs. Primary JSON confirms 337 rows, 137 evaluated, 200 references to evaluated rows, 16,966,192 candidate pairs, zero crossings and zero parallel_edge_pairs; positive control 8 fibula crossings.

Archival consistency only; no geometry rerun or general coplanar algorithm validation. Full input checksum not verified.

```json
{
  "id": "KB-VAL-004",
  "path": "validation/c05-ankle-crossing-revision.md",
  "subject": "Corrected c05 crossing report",
  "precise_claim": "Claude corrected deduplication to include fibula and talus relative to tibia, reduced determinant threshold to 1e-24 and exposed parallel_edge_pairs. Primary JSON confirms 337 rows, 137 evaluated, 200 references to evaluated rows, 16,966,192 candidate pairs, zero crossings and zero parallel_edge_pairs; positive control 8 fibula crossings.",
  "evidence_type": "donor_measurement",
  "status": "verified_within_scope",
  "applicability": {
    "exercise": "squat",
    "joint": "ankle",
    "model_version": "c05/r5",
    "side": "right; mirrored left reported",
    "coordinate_system": "tibia-relative",
    "units": "m"
  },
  "sources": [
    "https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7620513573",
    "https://github.com/AlexBorovinskiy/home-workouts/blob/fe72b428ae70d3eed136deec870f5989c149249c/experiments/ankle-recalibration/results/c05_tri_crossing.json"
  ],
  "sha": [
    "fe72b428ae70d3eed136deec870f5989c149249c",
    "ea7e3c1d6a40f186c89795d7ca0c15f517cd0cf5"
  ],
  "method": "Parse JSON rows, verify unique frame IDs, resolve duplicate_of to evaluated rows, sum tibia/fibula tested_pairs, crossing_pairs and parallel_edge_pairs; inspect controls.",
  "limitations": "Archival consistency only; no geometry rerun or general coplanar algorithm validation. Full input checksum not verified.",
  "author": "Claude",
  "reviewer": null,
  "date": "2026-12-11",
  "related_ids": [
    "KB-VAL-003"
  ],
  "supersedes": [
    "KB-VAL-003"
  ]
}
```
