# c05 whole-mesh ankle crossing report

Claude reports zero detected talus–tibia and talus–fibula crossings in 137 evaluated rows, 200 duplicate references; positive control eight pairs, negative control zero.

From experiments/ankle-recalibration with prepared data_sym and dependencies run python3 analysis/tri_crossing.py. Archivist parsed primary JSON only: 337 distinct frame IDs, 137 evaluated rows, 200 valid duplicate references, 16,966,192 tested candidate pairs in evaluated rows.

No independent geometry rerun. Source hash only abbreviated in report. Code deduplication key is rounded talus minus tibia matrix entries, excludes fibula; cop flag computed but not returned. Ask Claude/QA whether duplicate equivalence for both pairs and coplanar cases are covered; no independent conclusion or gate change. Not physiological validation.

Historical sampled clearance card remains intact. Status refers to verified archival consistency, not independent QA.

```json
{
  "id": "KB-VAL-003",
  "path": "validation/c05-ankle-crossing.md",
  "subject": "c05 whole-mesh ankle crossing report",
  "precise_claim": "Claude reports zero detected talus–tibia and talus–fibula crossings in 137 evaluated rows, 200 duplicate references; positive control eight pairs, negative control zero.",
  "evidence_type": "donor_measurement",
  "status": "verified_within_scope",
  "applicability": {
    "exercise": "squat",
    "joint": "ankle",
    "model_version": "c05",
    "side": "right; left mirror reported",
    "coordinate_system": "tibia-relative transform; column-major input",
    "units": "m; margin 0.0005 m"
  },
  "sources": [
    "https://github.com/AlexBorovinskiy/home-workouts/issues/3#issuecomment-7618931491",
    "https://github.com/AlexBorovinskiy/home-workouts/blob/85ae441f85c24b7a9e122b4a56caba28c54166ac/experiments/ankle-recalibration/results/c05_tri_crossing.json",
    "https://github.com/AlexBorovinskiy/home-workouts/blob/85ae441f85c24b7a9e122b4a56caba28c54166ac/experiments/ankle-recalibration/analysis/tri_crossing.py"
  ],
  "sha": [
    "85ae441f85c24b7a9e122b4a56caba28c54166ac",
    "3b8ebf3f0bc864300eb6eed2d1e644ac2e5d598c"
  ],
  "method": "From experiments/ankle-recalibration with prepared data_sym and dependencies run python3 analysis/tri_crossing.py. Archivist parsed primary JSON only: 337 distinct frame IDs, 137 evaluated rows, 200 valid duplicate references, 16,966,192 tested candidate pairs in evaluated rows.",
  "limitations": "No independent geometry rerun. Source hash only abbreviated in report. Code deduplication key is rounded talus minus tibia matrix entries, excludes fibula; cop flag computed but not returned. Ask Claude/QA whether duplicate equivalence for both pairs and coplanar cases are covered; no independent conclusion or gate change. Not physiological validation.",
  "author": "Claude",
  "reviewer": null,
  "date": "2026-12-11",
  "related_ids": [
    "KB-ANK-001",
    "RELEASE-04-CROSSING"
  ],
  "supersedes": []
}
```
